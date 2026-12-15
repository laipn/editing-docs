#!/usr/bin/env python3
"""Find candidate redundant sentence pairs and merge clusters in a Markdown doc.

The script finds candidates; a human or agent decides. It never edits a doc.

Pipeline
1. Split each markdown doc into sentences (bullets, paragraphs, table cells).
   Ignore fenced code blocks, headings, and the table of contents. Front matter text is read too,
   without its keys, so a body copy of the description is compared; a list of names is left out.
   Markdown links become their text; link targets are remembered.
2. Score every sentence pair (within and across files) two ways:
   lexical  = TF-IDF cosine over stemmed content words (unigrams + bigrams)
   semantic = cosine of sentence embeddings (sentence-transformers, CPU)
3. Shortlist pairs above a threshold on either score, capped at --max-pairs.
4. Cluster sentences that say similar things in different sections
   (groups of 3+ are merge candidates).
5. Expand pointers. Every link used as the object of "see", "follow", "apply", "per", "under" and the like is
   replaced by its target's text (capped at the 90th percentile of block length in the docs). The expanded
   sentence is scored against the target and against every other sentence. A pointer is listed as adding nothing
   when the sentence says nothing besides the pointer, or when an always-on rule (an invariant, convention or
   editing pass) points to another always-on rule. A pointer is listed as repeating when its expansion matches a
   sentence outside the pointer's own block and the target's block.
6. Compare passages. Units come from the doc's own structure: every bullet or paragraph, every bullet with its
   sub-bullets, and every section. Seeds are the shortlisted sentence pairs. Each seed grows along its diagonal, one
   sentence each side at a time, while the similarity of the two spans stays above what random spans of the same
   lengths reach (the 99.5th percentile of sampled random spans), up to a length cap taken from the docs (the 95th
   percentile of bullet and bullet-group length). Unit pairs are tested against the same random baseline. Only maximal spans
   are reported.
7. Write JSON and a readable markdown list.

Rule-doc adaptations: the Diagram and Changelog blocks inside <details> are skipped, recipes are read, links to
the doc's own anchors (an <a id> or a heading) resolve to their target text, and the "always on" headings default to
the doc's review passes. The meaning score is required: a run without it writes its output, says so, and exits with
status 2, because a lexical-only run misses repeats that are worded differently.

Usage (from the folder of the doc, with the semantic dependencies):
    python tools/sentence-similarity.py DOC.md
Install the dependencies with: pip install sentence-transformers scikit-learn numpy
"""
import argparse
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from passlib import fence_mask
import hashlib
import json
import os
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ANCHOR_RE = re.compile(r'<a id="([^"]+)"></a>')
LINK_RE = re.compile(r'\[([^\]]*)\]\(([^)\s]+)\)')
HEADING_RE = re.compile(r'^(#{1,6})\s+(.*)$')
BULLET_RE = re.compile(r'^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?')
LABEL_RE = re.compile(r'^\s*(?:<a id="[^"]+"></a>)*\*\*([^*]+?):?\*\*:?\s*')
ABBREVIATIONS = ("e.g.", "i.e.", "etc.", "vs.", "cf.", "approx.")
STOPWORDS = set("""a an and are as at be been but by can do does for from has have how if in into is it its
of on or so than that the their them then there these they this those to up was were what when where which
while who will with would you your not no only also any each every all both either other such same own
more most than too very just""".split())
EDIT_STOP = {"skill", "doc", "agent", "human"}  # common in this repo; kept but down-weighted by IDF


def slugify(text):
    s = re.sub(r"<[^>]+>", "", text)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s).replace("`", "").strip().lower()
    s = re.sub(r"[^\w\s\-]", "", s)
    return re.sub(r"\s+", "-", s).strip("-")


def strip_markdown(text):
    """Return (plain text, link targets)."""
    targets = []

    def link(m):
        targets.append(m.group(2))
        return m.group(1)

    text = ANCHOR_RE.sub("", text)
    text = re.sub(r"<[^>]+>", "", text)
    codes = []

    def keep_code(m):
        codes.append(m.group(1))
        return f"\u0000{len(codes) - 1}\u0000"

    text = re.sub(r"`([^`]*)`", keep_code, text)
    text = LINK_RE.sub(link, text)
    text = re.sub(r"\*{1,3}([^*]+?)\*{1,3}", r"\1", text)
    text = re.sub(r"\u0000(\d+)\u0000", lambda m: codes[int(m.group(1))], text)
    return re.sub(r"\s+", " ", text).strip(), targets


POINTER_CONTEXT = re.compile(
    r"(?:\b(?:see|follow(?:s|ing)?|per|apply|applies|applying|under|via|uses?)\b[^.\[\]()]{0,50}"
    r"|\((?:see|and|or)\s)$", re.I)
POINTER_MARK = re.compile("\u27e6([^|\u27e7]*)\u27e8([^\u27e7]*)\u27e7")


def mark_pointers(body):
    """Wrap links used as the object of a pointer verb ("see X", "follow X") in markers that survive stripping."""
    out, pos = [], 0
    for m in LINK_RE.finditer(body):
        target = m.group(2)
        before = LINK_RE.sub(r"\1", body[:m.start()])[-70:]
        frag = target.split("#", 1)[1] if "#" in target else ""
        if frag and not target.startswith("http") and POINTER_CONTEXT.search(before):
            out.append(body[pos:m.start()])
            out.append("\u27e6" + m.group(1) + "\u27e8" + target + "\u27e7")
            pos = m.end()
    out.append(body[pos:])
    return "".join(out)


def unmark_pointers(sent):
    pointers, out, pos, length = [], [], 0, 0
    for m in POINTER_MARK.finditer(sent):
        chunk = sent[pos:m.start()]
        out.append(chunk)
        length += len(chunk)
        pointers.append({"text": m.group(1), "target": m.group(2), "start": length, "end": length + len(m.group(1))})
        out.append(m.group(1))
        length += len(m.group(1))
        pos = m.end()
    out.append(sent[pos:])
    return "".join(out), pointers


def split_sentences(text):
    protected = text
    for ab in ABBREVIATIONS:
        protected = protected.replace(ab, ab.replace(".", "\u0001"))
    parts = re.split(r'(?<=[.!?])["\')\]]*\s+(?=["\'(\[A-Z0-9`~*<-])', protected)
    return [p.replace("\u0001", ".").strip() for p in parts if p.strip()]


def parse_doc(path, label):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    sentences = []
    blocks = []  # one dict per paragraph, bullet or table row: file, line, indent, bullet, label, anchors, section path
    pending_anchors = []
    heading_stack = []
    sections = []  # dicts: heading, slug, anchors, level, line
    fence_flags = fence_mask(lines)
    det_stack = []  # <details> summaries, so Diagram and Changelog blocks can be skipped
    in_front = bool(lines and lines[0].strip() == "---")
    skip_toc_level = None
    current = {"heading": "(top)", "slug": "top", "anchors": set(), "level": 0, "line": 0,
               "file": label, "first_block": None, "path": []}
    sections.append(current)
    prev_line = ""
    for n, raw in enumerate(lines, 1):
        line = raw.rstrip()
        if in_front:
            if n > 1 and line.strip() == "---":
                in_front = False
                prev_line = line
                continue
            # Front matter text is compared too, so a body copy of the description is found.
            # A key such as "description:" is dropped, and a list of names such as triggers is left out.
            fm = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line.strip())
            if not fm or fm.group(1) == "triggers" or not fm.group(2) or fm.group(2).startswith("["):
                prev_line = line
                continue
            line = fm.group(2)
        if fence_flags[n - 1]:
            continue
        st_ = line.strip()
        if st_.startswith("<details"):
            det_stack.append(None)
        sm_ = re.search(r"<summary>(.*?)</summary>", st_)
        if sm_ and det_stack and det_stack[-1] is None:
            det_stack[-1] = sm_.group(1).strip()
        closes_ = st_.count("</details>")
        for _ in range(closes_):
            if det_stack:
                det_stack.pop()
        if st_.startswith("<details") or st_.startswith("</details>") or "<summary>" in st_:
            prev_line = line
            continue
        if any(x in ("Diagram", "Changelog") for x in det_stack):
            prev_line = line
            continue
        m = HEADING_RE.match(line)
        if m:
            level = len(m.group(1))
            plain, _ = strip_markdown(m.group(2))
            anchors = set(ANCHOR_RE.findall(m.group(2)))
            anchors.update(ANCHOR_RE.findall(prev_line) if ANCHOR_RE.fullmatch(prev_line.strip() or "x") or prev_line.strip().startswith("<a id") else [])
            current = {"heading": plain, "slug": slugify(m.group(2)), "anchors": anchors, "level": level, "line": n,
                       "file": label, "first_block": None}
            while heading_stack and heading_stack[-1]["level"] >= level:
                heading_stack.pop()
            heading_stack.append(current)
            current["path"] = [h["heading"] for h in heading_stack]
            sections.append(current)
            if "table of contents" in plain.lower():
                skip_toc_level = level
            elif skip_toc_level is not None and level <= skip_toc_level:
                skip_toc_level = None
            prev_line = line
            continue
        if skip_toc_level is not None:
            prev_line = line
            continue
        stripped = line.strip()
        if not stripped or ANCHOR_RE.fullmatch(stripped) or re.fullmatch(r"(?:<a id=\"[^\"]+\"></a>)+", stripped):
            if stripped:
                current["anchors"].update(ANCHOR_RE.findall(stripped))
                pending_anchors.extend(ANCHOR_RE.findall(stripped))
            prev_line = line
            continue
        if re.fullmatch(r"\|?[\s:|-]+\|?", stripped) and "-" in stripped:
            prev_line = line
            continue
        current["anchors"].update(ANCHOR_RE.findall(line))
        block = {"file": label, "line": n, "indent": len(line) - len(line.lstrip()),
                 "bullet": bool(BULLET_RE.match(line)), "anchors": pending_anchors + ANCHOR_RE.findall(line),
                 "section": current, "path": current.get("path", []), "sents": [], "label": ""}
        pending_anchors = []
        blocks.append(block)
        if current.get("first_block") is None and current["level"] > 0:
            current["first_block"] = block
        cells = [stripped]
        if stripped.startswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|") if c.strip()]
        for cell in cells:
            body = BULLET_RE.sub("", cell, count=1) if cells == [stripped] else cell
            body = body.lstrip("> ").strip()
            lm = LABEL_RE.match(body)
            lab = lm.group(1).strip() if lm else ""
            body = mark_pointers(body)
            plain, targets = strip_markdown(body)
            plain = re.sub(r"^\[[ xX]\]\s*", "", plain)
            if lab and plain.lower().startswith(lab.lower()):
                plain = plain[len(lab):].lstrip(": ").strip()
            block["label"] = lab or block["label"]
            for idx, sent in enumerate(split_sentences(plain)):
                sent, pointers = unmark_pointers(sent)
                rec = {
                    "file": label, "line": n, "idx": idx, "section": current["heading"],
                    "slug": current["slug"], "label": lab, "text": sent,
                    "targets": targets if idx == 0 else [t for t in targets if t],
                    "pointers": pointers, "indent": block["indent"], "bullet": block["bullet"],
                    "_section_ref": current,
                }
                sentences.append(rec)
                block["sents"].append(rec)
        prev_line = line
    for s in sentences:
        ref = s.pop("_section_ref")
        s["section_anchors"] = sorted(ref["anchors"] | {ref["slug"]})
        s["path"] = ref.get("path", [])
    return sentences, blocks, sections


def scoring_text(text):
    """Text used for scoring: parentheticals ("see X", "e.g. ...") dropped so asides do not hide a repeat."""
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r"\s*\([^()]*\)", "", text)
    return re.sub(r"\s+", " ", text).strip() or text


def stem(w):
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def tokens(text):
    words = re.findall(r"[a-z0-9][a-z0-9'-]*", text.lower())
    return [stem(w) for w in words if w not in STOPWORDS]


def tfidf_rows(docs):
    """L2-normalised TF-IDF rows over unigram+bigram features (dense numpy, one row per doc)."""
    import numpy as np
    feats = []
    for d in docs:
        t = tokens(d)
        feats.append(Counter(t + [a + "_" + b for a, b in zip(t, t[1:])]))
    df = Counter()
    for f in feats:
        df.update(f.keys())
    n = len(docs)
    vocab = {w: i for i, w in enumerate(df)}
    idf = {w: math.log((1 + n) / (1 + c)) + 1 for w, c in df.items()}
    mat = np.zeros((n, len(vocab)), dtype=np.float32)
    for i, f in enumerate(feats):
        for w, c in f.items():
            mat[i, vocab[w]] = (1 + math.log(c)) * idf[w]
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms[norms == 0] = 1
    return mat / norms


def tfidf_matrix(docs):
    """Dense cosine matrix over unigram+bigram TF-IDF (pure python/numpy)."""
    mat = tfidf_rows(docs)
    return mat @ mat.T


CACHE = {"dir": None, "hits": 0, "misses": 0}


def default_cache_dir():
    """--cache-dir, else the EDIT_SKILL_SIMILARITY_CACHE environment variable, else ~/.cache/edit-skill/similarity."""
    return os.environ.get("EDIT_SKILL_SIMILARITY_CACHE") or os.path.join(os.path.expanduser("~"), ".cache", "edit-skill", "similarity")


def cache_key(model_name, text):
    return hashlib.sha256((model_name + text).encode("utf-8")).hexdigest()


def cache_path(root, key):
    return os.path.join(root, key[:2], key + ".npy")


def embed_vectors(docs, model_name):
    """Embed the texts, reusing each text's cached vector (keyed by sha256(model name + text)) and embedding only the misses."""
    import numpy as np
    from sentence_transformers import SentenceTransformer
    docs = list(docs)
    if not docs:
        return np.asarray(SentenceTransformer(model_name, device="cpu").encode(docs, batch_size=64, normalize_embeddings=True, show_progress_bar=False))
    root = CACHE["dir"]
    found = {}
    todo = []
    if root:
        for t in dict.fromkeys(docs):
            p = cache_path(root, cache_key(model_name, t))
            try:
                found[t] = np.load(p, allow_pickle=False)
            except Exception:
                todo.append(t)
    else:
        todo = list(dict.fromkeys(docs))
    CACHE["hits"] += len(docs) - sum(1 for t in docs if t in set(todo))
    CACHE["misses"] += sum(1 for t in docs if t in set(todo))
    if todo:
        model = SentenceTransformer(model_name, device="cpu")
        fresh = np.asarray(model.encode(todo, batch_size=64, normalize_embeddings=True, show_progress_bar=False))
        for t, v in zip(todo, fresh):
            found[t] = v
            if root:
                p = cache_path(root, cache_key(model_name, t))
                try:
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    tmp = p + ".%d.tmp" % os.getpid()
                    with open(tmp, "wb") as f:
                        np.save(f, np.asarray(v))
                    os.replace(tmp, p)
                except Exception as exc:
                    print("cache write skipped (%s)" % exc, file=sys.stderr)
    return np.stack([found[t] for t in docs])


def take_run_lock(lock_dir):
    """One similarity run at a time on this computer: hold an exclusive lock on a file in the cache folder until the process ends."""
    try:
        os.makedirs(lock_dir, exist_ok=True)
        f = open(os.path.join(lock_dir, "similarity.lock"), "a+")
    except Exception as exc:
        print("lock skipped (%s)" % exc, file=sys.stderr)
        return None
    try:
        import fcntl
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("waiting: another similarity run holds the lock; this run starts when it ends", file=sys.stderr, flush=True)
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
    except ImportError:
        import msvcrt
        import time
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            print("waiting: another similarity run holds the lock; this run starts when it ends", file=sys.stderr, flush=True)
            while True:
                try:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
                    break
                except OSError:
                    time.sleep(1)
    return f


def term_overlap(a, b, min_terms=0):
    sa, sb = set(tokens(a)), set(tokens(b))
    if not sa or not sb or min(len(sa), len(sb)) < min_terms:
        return 0.0
    return len(sa & sb) / min(len(sa), len(sb))


def links_section(src, dst):
    """True when sentence src links to an anchor inside dst's section (the 'see X' relation)."""
    anchors = set(dst["section_anchors"])
    for t in src["targets"]:
        frag = t.split("#", 1)[1] if "#" in t else ""
        if not frag or frag not in anchors:
            continue
        path = t.split("#", 1)[0]
        same_file = (path == "" and src["file"] == dst["file"]) or (path != "" and dst["file"].split("/")[0] in path)
        if same_file:
            return True
    return False


POINTER_VOCAB = {"see", "follow", "follows", "following", "apply", "applies", "applying", "per", "under", "via", "use", "uses",
                 "rule", "rules", "pass", "check", "section", "convention", "invariant", "doc", "skill", "step"}


def percentile(values, q):
    values = sorted(values)
    if not values:
        return 0
    k = (len(values) - 1) * q / 100.0
    lo, hi = int(math.floor(k)), int(math.ceil(k))
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


class Spans:
    """Contiguous-span similarity from prefix sums, with a random-span baseline that sets every threshold."""

    def __init__(self, sentences, E, M, null_pct, samples, seed=0):
        import numpy as np
        self.np = np
        self.n = len(sentences)
        self.E, self.M = E, M
        self.use_e = E is not None
        self.PE = np.vstack([np.zeros((1, E.shape[1]), dtype=np.float64), np.cumsum(E, axis=0, dtype=np.float64)]) if self.use_e else None
        self.PM = np.vstack([np.zeros((1, M.shape[1]), dtype=np.float64), np.cumsum(M, axis=0, dtype=np.float64)])
        self.file_of = [s["file"] for s in sentences]
        self.sec_of = [(s["file"], s["slug"]) for s in sentences]
        self.null_pct, self.samples = null_pct, samples
        self.rng = np.random.default_rng(seed)
        self.cache = {}

    @staticmethod
    def bucket(k):
        return k if k <= 3 else int(round(2 ** (round(2 * math.log2(k)) / 2)))

    def vec(self, P, a, b):
        v = P[b + 1] - P[a]
        nv = self.np.linalg.norm(v)
        return v / nv if nv else v

    def sim(self, a0, a1, b0, b1):
        lex = float(self.vec(self.PM, a0, a1) @ self.vec(self.PM, b0, b1))
        if not self.use_e:
            return lex
        sem = float(self.vec(self.PE, a0, a1) @ self.vec(self.PE, b0, b1))
        return 0.6 * sem + 0.4 * lex

    def valid_span(self, a, k):
        return a >= 0 and a + k <= self.n and self.file_of[a] == self.file_of[a + k - 1]

    def null(self, ka, kb):
        key = tuple(sorted((self.bucket(ka), self.bucket(kb))))
        if key not in self.cache:
            ka, kb = key
            vals, tries = [], 0
            while len(vals) < self.samples and tries < self.samples * 40:
                tries += 1
                a = int(self.rng.integers(0, max(1, self.n - ka + 1)))
                b = int(self.rng.integers(0, max(1, self.n - kb + 1)))
                if not (self.valid_span(a, ka) and self.valid_span(b, kb)) or not (a + ka <= b or b + kb <= a):
                    continue
                vals.append(self.sim(a, a + ka - 1, b, b + kb - 1))
            self.cache[key] = percentile(vals, self.null_pct) if vals else 1.0
        return self.cache[key]

    def disjoint(self, a0, a1, b0, b1):
        return self.file_of[a0] != self.file_of[b0] or a1 < b0 or b1 < a0

    def can(self, a, b, d):
        """Whether a span end at gid a can step to a+d and b to b+d inside its section."""
        return 0 <= a + d < self.n and 0 <= b + d < self.n and self.sec_of[a] == self.sec_of[a + d] and self.sec_of[b] == self.sec_of[b + d]

    def extend(self, i, j, cap):
        a0 = a1 = i
        b0 = b1 = j
        while max(a1 - a0, b1 - b0) + 1 < cap:
            best = None
            for d in (1, -1):
                if d == 1:
                    na0, na1, nb0, nb1 = a0, a1 + 1, b0, b1 + 1
                    ok = self.can(a1, b1, 1)
                else:
                    na0, na1, nb0, nb1 = a0 - 1, a1, b0 - 1, b1
                    ok = self.can(a0, b0, -1)
                if not ok or not self.disjoint(na0, na1, nb0, nb1):
                    continue
                k = na1 - na0 + 1
                sim = self.sim(na0, na1, nb0, nb1)
                margin = sim - self.null(k, k)
                if margin >= 0 and (best is None or margin > best[0]):
                    best = (margin, na0, na1, nb0, nb1)
            if best is None:
                break
            _, a0, a1, b0, b1 = best
        return a0, a1, b0, b1


def build_units(blocks, sentences_by_block):
    """Structural units as (kind, first gid, last gid): blocks, bullet groups, sections (with and without subsections)."""
    units = []
    ordered = [b for b in blocks if b["sents"]]
    for k, b in enumerate(ordered):
        g0, g1 = b["sents"][0]["gid"], b["sents"][-1]["gid"]
        if g1 > g0:
            units.append(("block", g0, g1))
        end = k
        if b["bullet"] or (k + 1 < len(ordered) and ordered[k + 1]["bullet"]):
            for m in range(k + 1, len(ordered)):
                o = ordered[m]
                if o["file"] != b["file"] or o["section"] is not b["section"]:
                    break
                if b["bullet"] and o["indent"] <= b["indent"]:
                    break
                if not b["bullet"] and not o["bullet"]:
                    break
                end = m
        if end > k:
            units.append(("group", g0, ordered[end]["sents"][-1]["gid"]))
    return units


def section_units(sections_all, sentences):
    units = []
    by_file = defaultdict(list)
    for s in sentences:
        by_file[s["file"]].append(s)
    for sec in sections_all:
        if sec["level"] == 0:
            continue
        sents = by_file[sec["file"]]
        # sentences whose section is this one or a descendant (path contains this heading at this level)
        mine = [x["gid"] for x in sents if len(x["path"]) >= sec["level"] and x["path"][sec["level"] - 1] == sec["heading"]
                and sec["line"] <= x["line"]]
        direct = [x["gid"] for x in sents if x["slug"] == sec["slug"] and x["line"] >= sec["line"]]
        # restrict "mine" to the contiguous run starting at the heading
        if mine:
            nxt = [h["line"] for h in sections_all if h["file"] == sec["file"] and h["line"] > sec["line"] and h["level"] <= sec["level"]]
            lim = min(nxt) if nxt else 10 ** 9
            mine = [g for g in mine if sentences[g]["line"] < lim]
        if len(mine) >= 2:
            units.append(("section", mine[0], mine[-1]))
        if len(direct) >= 2 and direct != mine:
            units.append(("section-text", direct[0], direct[-1]))
    return units


def resolve_target(src_file, target, anchors, files):
    path, frag = (target.split("#", 1) + [""])[:2]
    if path:
        norm = re.sub(r"^(?:\.\./|\./)+", "", path)
        cands = [f for f in files if f.endswith(norm)]
        if not cands:
            return None
        f = cands[0]
    else:
        f = src_file
    return anchors.get((f, frag))


def block_text(block, blocks_by_file, cap_words):
    """Text of a block plus its sub-bullets, capped at cap_words words."""
    lst = blocks_by_file[block["file"]]
    k = lst.index(block)
    parts = []

    def add(b):
        body = " ".join(x["text"] for x in b["sents"])
        parts.append((b["label"] + ": " if b["label"] and not parts else "") + body)

    add(block)
    for o in lst[k + 1:]:
        if not o["sents"]:
            continue
        if o["section"] is not block["section"] or o["indent"] <= block["indent"] and (o["bullet"] or block["bullet"]):
            break
        if not block["bullet"] and not o["bullet"]:
            break
        add(o)
    words = " ".join(parts).split()
    return " ".join(words[:cap_words]), len(words) > cap_words


def analyse_pointers(sentences_all, blocks, sections, files, args, embed, cap_words, thresholds):
    import numpy as np
    anchors = {}
    for b in blocks:
        for a in b["anchors"]:
            anchors[(b["file"], a)] = {"kind": "block", "block": b, "section": b["section"]}
    for sec in sections:
        for a in set(sec["anchors"]) | {sec["slug"]}:
            anchors.setdefault((sec["file"], a), {"kind": "section", "block": sec.get("first_block"), "section": sec})
    blocks_by_file = defaultdict(list)
    for b in blocks:
        blocks_by_file[b["file"]].append(b)
    always = [x.strip() for x in args.always_on.split(",") if x.strip()]
    items = []
    for s in sentences_all:
        for p in s["pointers"]:
            tgt = resolve_target(s["file"], p["target"], anchors, files)
            if not tgt or tgt["block"] is None:
                continue
            tb = tgt["block"]
            own_block = next((b for b in blocks_by_file[s["file"]] if s in b["sents"]), None)
            if tb is own_block:
                continue
            if tgt["kind"] == "section" and tgt["section"]["heading"] in s["path"]:
                continue  # link to the sentence's own section or an ancestor
            ttext, cut = block_text(tb, blocks_by_file, cap_words)
            rest = (s["text"][:p["start"]] + " " + s["text"][p["end"]:])
            rest_terms = [t for t in tokens(rest) if t not in POINTER_VOCAB and stem(t) not in POINTER_VOCAB]
            ttoks = set(tokens(ttext))
            covered = sum(1 for t in rest_terms if t in ttoks) / len(rest_terms) if rest_terms else 1.0
            s_on = any(a in s["path"] for a in always)
            t_on = any(a in tb["path"] for a in always)
            flags = []
            if not rest_terms:
                flags.append("bare pointer")
            if s_on and t_on:
                flags.append("always-on rule points to always-on rule")
            if rest_terms and covered >= args.overlap_threshold:
                flags.append("rest of sentence restates the target")
            items.append({"s": s["gid"], "pointer": p["text"], "target": p["target"], "t_file": tb["file"], "t_line": tb["line"],
                          "t_section": tb["section"]["heading"], "t_text": ttext, "t_cut": cut, "kind": tgt["kind"],
                          "rest_terms": rest_terms, "covered": round(covered, 2), "flags": flags,
                          "t_sent_gids": sorted(x["gid"] for x in tb["sents"]), "own_block_gids": sorted(x["gid"] for x in own_block["sents"]) if own_block else []})
    if not items:
        return items, []
    # expanded variants
    exp_texts, tgt_texts = [], []
    for it in items:
        s = sentences_all[it["s"]]
        p = next(q for q in s["pointers"] if q["text"] == it["pointer"] and q["target"] == it["target"])
        marked = s["text"][:p["start"]] + "\u0002" + s["text"][p["end"]:]
        marked = re.sub(r"\(([^()]*\u0002[^()]*)\)", r", \1,", marked)
        base = scoring_text(marked).replace("\u0002", it["t_text"])
        it["expanded"] = base
        exp_texts.append(base)
        tgt_texts.append(it["t_text"])
    sent_texts = [scoring_text(s["text"]) for s in sentences_all]
    n = len(sent_texts)
    allt = sent_texts + exp_texts + tgt_texts
    L = tfidf_rows(allt)
    Ls, Le, Lt = L[:n], L[n:n + len(items)], L[n + len(items):]
    if embed is not None:
        ev = embed(exp_texts + tgt_texts)
        Ee, Et = ev[:len(items)], ev[len(items):]
    else:
        Ee = Et = None
    return items, (Ls, Le, Lt, Ee, Et)


def finish_pointers(items, mats, sentences_all, Eall, args):
    import numpy as np
    Ls, Le, Lt, Ee, Et = mats
    repeats = []
    for k, it in enumerate(items):
        lex_t = float(Le[k] @ Lt[k])
        sem_t = float(Ee[k] @ Et[k]) if Ee is not None else None
        it["expanded_vs_target"] = {"lexical": round(lex_t, 3), "semantic": None if sem_t is None else round(sem_t, 3)}
        skip = set(it["t_sent_gids"]) | set(it["own_block_gids"])
        lex_row = Ls @ Le[k]
        sem_row = Eall @ Ee[k] if Ee is not None else None
        for y in range(len(sentences_all)):
            if y in skip or len(sentences_all[y]["text"].split()) < args.min_words:
                continue
            l = float(lex_row[y])
            e = float(sem_row[y]) if sem_row is not None else 0.0
            if l >= args.lex_threshold or e >= args.sem_threshold:
                repeats.append({"pointer_item": k, "y": y, "lexical": round(l, 3), "semantic": round(e, 3),
                                "combined": round(0.6 * e + 0.4 * l if sem_row is not None else l, 3)})
    repeats.sort(key=lambda r: -r["combined"])
    return repeats


def dedupe_spans(spans):
    """Keep maximal spans: drop a span when another covers both of its sides."""
    spans = sorted(spans, key=lambda s: -(s["a1"] - s["a0"] + s["b1"] - s["b0"] + 2))
    kept = []
    for sp in spans:
        dup = False
        for k in kept:
            if sp["a0"] >= k["a0"] and sp["a1"] <= k["a1"] and sp["b0"] >= k["b0"] and sp["b1"] <= k["b1"]:
                dup = True
            elif sp["a0"] >= k["b0"] and sp["a1"] <= k["b1"] and sp["b0"] >= k["a0"] and sp["b1"] <= k["a1"]:
                dup = True
            if dup:
                break
        if not dup:
            kept.append(sp)
    return kept


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("docs", nargs="+", help="markdown docs to compare (paths from the repository root)")
    ap.add_argument("--json", default="sentence-similarity.json", help="JSON output path")
    ap.add_argument("--md", default="sentence-similarity.md", help="markdown output path")
    ap.add_argument("--lex-threshold", type=float, default=0.60, help="shortlist when TF-IDF cosine >= this")
    ap.add_argument("--sem-threshold", type=float, default=0.84, help="shortlist when embedding cosine >= this")
    ap.add_argument("--max-pairs", type=int, default=120, help="keep at most this many pairs, best combined score first")
    ap.add_argument("--overlap-threshold", type=float, default=0.85, help="shortlist when key-term overlap (shared / smaller set) >= this")
    ap.add_argument("--min-terms", type=int, default=6, help="key-term overlap needs at least this many content terms in the smaller sentence")
    ap.add_argument("--very-high", type=float, default=0.90, help="adjacent same-line pairs are kept only at this score")
    ap.add_argument("--min-words", type=int, default=6, help="ignore sentences shorter than this many words")
    ap.add_argument("--cluster-threshold", type=float, default=0.62, help="average-linkage embedding cosine for clusters")
    ap.add_argument("--span-percentile", type=float, default=99.5, help="a span pair is listed when it beats this percentile of random spans of the same lengths")
    ap.add_argument("--span-samples", type=int, default=600, help="random span pairs sampled per length class for the baseline")
    ap.add_argument("--span-cap-percentile", type=float, default=95, help="longest span = this percentile of bullet and bullet-group length in the docs (sentences)")
    ap.add_argument("--support-percentile", type=float, default=99.9, help="a sentence has a counterpart when its best match in the other span beats this percentile of all sentence-pair scores")
    ap.add_argument("--min-support", type=float, default=0.5, help="share of each span's sentences that need a counterpart in the other span (a majority)")
    ap.add_argument("--max-spans", type=int, default=60, help="keep at most this many span pairs")
    ap.add_argument("--max-pointers", type=int, default=60, help="keep at most this many pointer repeats")
    ap.add_argument("--always-on", default="Review passes,Readability checks,Doc conventions",
                    help="comma-separated headings whose rules apply to every edit; a pointer between two of them adds nothing")
    ap.add_argument("--model", default="sentence-transformers/all-MiniLM-L6-v2")
    ap.add_argument("--no-semantic", action="store_true", help="lexical scores only")
    ap.add_argument("--changed-from", metavar="BASE_DOC",
                    help="the doc's text before the edit: list only the matches that include a sentence on a line the edit changed or added (a normal edit); leave it out on a full review, which compares every match")
    ap.add_argument("--cache-dir", default=None,
                    help="folder of cached sentence vectors (default: $EDIT_SKILL_SIMILARITY_CACHE or ~/.cache/edit-skill/similarity)")
    ap.add_argument("--no-cache", action="store_true", help="embed every text and neither read nor write the cache")
    ap.add_argument("--no-lock", action="store_true", help="do not wait for other similarity runs on this computer")
    args = ap.parse_args()
    cache_dir = os.path.abspath(args.cache_dir or default_cache_dir())
    CACHE["dir"] = None if args.no_cache else cache_dir
    LOCK = None if args.no_lock else take_run_lock(cache_dir)

    import numpy as np
    changed_lines = None
    if args.changed_from:
        import difflib
        if len(args.docs) != 1:
            print("FAILED: --changed-from works with one doc", file=sys.stderr)
            sys.exit(2)
        old = Path(args.changed_from).read_text(encoding="utf-8").splitlines()
        new = Path(args.docs[0]).read_text(encoding="utf-8").splitlines()
        changed_lines = set()
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
            if tag == "equal":
                continue
            changed_lines.update(range(j1 + 1, j2 + 1))
            if tag == "delete":
                # a deletion touches the line that now follows it, and the line before it
                changed_lines.update({j1, j1 + 1})
    first_label = args.docs[0]

    def touches(s):
        return s["file"] == first_label and s["line"] in changed_lines

    sentences_all, blocks, sections = [], [], []
    for d in args.docs:
        ss, bb, sc = parse_doc(d, d)
        sentences_all.extend(ss)
        blocks.extend(bb)
        sections.extend(sc)
    for g, s in enumerate(sentences_all):
        s["gid"] = g
    texts_all = [scoring_text(s["text"]) for s in sentences_all]
    Eall = None
    if not args.no_semantic:
        try:
            Eall = embed_vectors(texts_all, args.model)
        except Exception as exc:  # the meaning score is required, so any failure to load it fails the run
            print("FAILED: the meaning score could not be computed (%s)" % exc, file=sys.stderr)
    use_sem = Eall is not None
    run_failed = not use_sem

    sentences = [s for s in sentences_all if len(s["text"].split()) >= args.min_words]
    for i, s in enumerate(sentences):
        s["id"] = i
    texts = [scoring_text(s["text"]) for s in sentences]
    n = len(texts)
    lex = tfidf_matrix(texts)
    sem = None
    if use_sem:
        Ef = Eall[[s["gid"] for s in sentences]]
        sem = Ef @ Ef.T
    score = 0.6 * sem + 0.4 * lex if use_sem else lex

    pairs = []
    # key-term overlap for every pair at once: shared terms over the smaller term set, from a binary term matrix
    term_sets = [set(tokens(t)) for t in texts]
    vocab_ = {}
    for ts_ in term_sets:
        for w_ in ts_:
            vocab_.setdefault(w_, len(vocab_))
    B_ = np.zeros((n, max(1, len(vocab_))), dtype=np.float32)
    for r_, ts_ in enumerate(term_sets):
        for w_ in ts_:
            B_[r_, vocab_[w_]] = 1.0
    sizes_ = B_.sum(axis=1)
    smaller_ = np.minimum(sizes_[:, None], sizes_[None, :])
    OV = np.divide(B_ @ B_.T, smaller_, out=np.zeros((n, n), dtype=np.float32), where=smaller_ > 0)
    OV[smaller_ < args.min_terms] = 0.0
    hit = (lex >= args.lex_threshold) | (OV >= args.overlap_threshold)
    if use_sem:
        hit |= sem >= args.sem_threshold
    hit = np.triu(hit, k=1)
    iu, ju = np.nonzero(hit)
    for i, j in zip(iu.tolist(), ju.tolist()):
        l = float(lex[i, j])
        e = float(sem[i, j]) if use_sem else 0.0
        passed_l = l >= args.lex_threshold
        passed_e = use_sem and e >= args.sem_threshold
        ov = float(OV[i, j])
        passed_o = ov >= args.overlap_threshold
        if not (passed_l or passed_e or passed_o):
            continue
        a, b = sentences[i], sentences[j]
        same_line = a["file"] == b["file"] and a["line"] == b["line"]
        if same_line and abs(a["idx"] - b["idx"]) == 1 and max(l, e) < args.very_high:
            continue
        pairs.append({
            "a": i, "b": j, "lexical": round(l, 3), "semantic": round(e, 3),
            "combined": round(float(score[i, j]), 3), "term_overlap": round(term_overlap(texts[i], texts[j]), 3),
            "passed": [k for k, ok in (("lexical", passed_l), ("semantic", passed_e), ("overlap", passed_o)) if ok],
            "same_section": a["file"] == b["file"] and a["slug"] == b["slug"],
            "cross_file": a["file"] != b["file"],
            "see_link": links_section(a, b) or links_section(b, a),
        })
    if changed_lines is not None:
        pairs = [p for p in pairs if touches(sentences[p["a"]]) or touches(sentences[p["b"]])]
    candidates = len(pairs)
    pairs.sort(key=lambda p: -p["combined"])
    seeds = [(sentences[p["a"]]["gid"], sentences[p["b"]]["gid"]) for p in pairs]
    pairs = pairs[: args.max_pairs]
    for rank, p in enumerate(pairs, 1):
        p["rank"] = rank

    clusters = []
    if use_sem and n >= 3:
        from sklearn.cluster import AgglomerativeClustering
        dist = np.clip(1 - (0.6 * sem + 0.4 * lex), 0, 2)
        labels = AgglomerativeClustering(n_clusters=None, metric="precomputed", linkage="average",
                                         distance_threshold=1 - args.cluster_threshold).fit_predict(dist)
        groups = defaultdict(list)
        for idx, lab in enumerate(labels):
            groups[lab].append(idx)
        for members in groups.values():
            if len(members) < 3:
                continue
            bl = {(sentences[m]["file"], sentences[m]["line"]) for m in members}
            sc = {(sentences[m]["file"], sentences[m]["slug"]) for m in members}
            if len(bl) < 3 or len(sc) < 2:
                continue
            sub = [float(score[a, b]) for k, a in enumerate(members) for b in members[k + 1:]]
            clusters.append({"members": sorted(members), "size": len(members), "sections": len(sc),
                             "mean_score": round(sum(sub) / len(sub), 3)})
        if changed_lines is not None:
            clusters = [c for c in clusters if any(touches(sentences[m]) for m in c["members"])]
        clusters.sort(key=lambda c: (-c["mean_score"] * math.log(1 + c["size"])))
        for r, c in enumerate(clusters, 1):
            c["rank"] = r

    # ---- reference expansion
    block_words = [sum(len(x["text"].split()) for x in b["sents"]) for b in blocks if b["sents"]]
    cap_words = int(round(percentile(block_words, 90)))
    embed = (lambda texts_: embed_vectors(texts_, args.model)) if use_sem else None
    items, mats = analyse_pointers(sentences_all, blocks, sections, args.docs, args, embed, cap_words, None)
    pointer_repeats = []
    if items:
        pointer_repeats = finish_pointers(items, mats, sentences_all, Eall if use_sem else np.zeros((len(sentences_all), 1)), args)
        if not use_sem:
            pass
    if changed_lines is not None:
        pointer_repeats = [r for r in pointer_repeats if touches(sentences_all[items[r["pointer_item"]]["s"]]) or touches(sentences_all[r["y"]])]
    adds_nothing = [k for k, it in enumerate(items) if it["flags"]]
    if changed_lines is not None:
        adds_nothing = [k for k in adds_nothing if touches(sentences_all[items[k]["s"]]) or any(touches(sentences_all[g]) for g in items[k]["t_sent_gids"])]
    for k in range(len(items)):
        items[k]["id"] = k
    pointer_repeats = pointer_repeats[: args.max_pointers]

    # ---- passage comparison
    M = tfidf_rows(texts_all)
    sp = Spans(sentences_all, Eall, M, args.span_percentile, args.span_samples)
    units = build_units(blocks, None)
    unit_sizes = [u[2] - u[1] + 1 for u in units]
    cap = max(2, int(math.ceil(percentile(unit_sizes, args.span_cap_percentile)))) if unit_sizes else 4
    units = [u for u in units + section_units(sections, sentences_all) if u[2] - u[1] + 1 <= cap]
    found = []
    for gi, gj in seeds:
        a0, a1, b0, b1 = sp.extend(gi, gj, cap)
        if a1 > a0:
            if a0 > b0:
                a0, a1, b0, b1 = b0, b1, a0, a1
            found.append({"a0": a0, "a1": a1, "b0": b0, "b1": b1, "via": "seed"})
    # unit pairs
    uvec = []
    for kind, g0, g1 in units:
        uvec.append((sp.vec(sp.PM, g0, g1), sp.vec(sp.PE, g0, g1) if use_sem else None))
    UM = np.vstack([v[0] for v in uvec])
    C = UM @ UM.T
    if use_sem:
        UE = np.vstack([v[1] for v in uvec])
        C = 0.4 * C + 0.6 * (UE @ UE.T)
    sizes = [u[2] - u[1] + 1 for u in units]
    for x in range(len(units)):
        for y in range(x + 1, len(units)):
            ka, kb = sizes[x], sizes[y]
            ux, uy = units[x], units[y]
            if sentences_all[ux[1]]["file"] == sentences_all[uy[1]]["file"] and not (ux[2] < uy[1] or uy[2] < ux[1]):
                continue  # overlapping or nested
            if C[x, y] < 0.45:
                continue
            if C[x, y] >= sp.null(ka, kb):
                found.append({"a0": min(ux[1], uy[1]) if False else ux[1], "a1": ux[2], "b0": uy[1], "b1": uy[2], "via": ux[0] + " ~ " + uy[0]})
    # sentence-level support: a passage repeat needs most sentences of both spans to have a counterpart in the
    # other span; a counterpart scores above the sentence-pair background (the span baseline percentile of all pairs)
    CS = (0.6 * (Eall @ Eall.T) + 0.4 * (M @ M.T)) if use_sem else (M @ M.T)
    tri = CS[np.triu_indices(len(sentences_all), k=1)]
    pair_floor = float(np.percentile(tri, args.support_percentile))
    for f in found:
        sa, sb = range(f["a0"], f["a1"] + 1), range(f["b0"], f["b1"] + 1)
        sub = CS[np.ix_(list(sa), list(sb))]
        f["support"] = float(min((sub.max(axis=1) >= pair_floor).mean(), (sub.max(axis=0) >= pair_floor).mean()))
    found = [f for f in found if f["support"] >= args.min_support]
    for f in found:
        f["sim"] = sp.sim(f["a0"], f["a1"], f["b0"], f["b1"])
        f["thr"] = sp.null(f["a1"] - f["a0"] + 1, f["b1"] - f["b0"] + 1)
        f["margin"] = f["sim"] - f["thr"]
    found = [f for f in found if f["margin"] >= 0 and (f["a1"] > f["a0"] or f["b1"] > f["b0"])]
    if changed_lines is not None:
        found = [f for f in found if any(touches(sentences_all[g]) for g in range(f["a0"], f["a1"] + 1)) or any(touches(sentences_all[g]) for g in range(f["b0"], f["b1"] + 1))]
    spans = dedupe_spans(found)
    spans.sort(key=lambda f: -(f["sim"] * math.sqrt(f["a1"] - f["a0"] + f["b1"] - f["b0"] + 2)))
    n_spans = len(spans)
    spans = spans[: args.max_spans]
    for r, f in enumerate(spans, 1):
        f.update({"rank": r, "sim": round(f["sim"], 3), "thr": round(f["thr"], 3), "margin": round(f["margin"], 3), "support": round(f["support"], 2),
                  "a_len": f["a1"] - f["a0"] + 1, "b_len": f["b1"] - f["b0"] + 1})

    stats = {"files": args.docs, "sentences": n, "sentences_all": len(sentences_all), "pairs_scored": n * (n - 1) // 2,
             "pairs_over_threshold": candidates, "pairs_shortlisted": len(pairs), "clusters": len(clusters),
             "pointers_resolved": len(items), "pointers_adding_nothing": len(adds_nothing), "pointer_repeats": len(pointer_repeats),
             "units": len(units), "span_cap_sentences": cap, "span_pairs_found": n_spans, "span_pairs_listed": len(spans),
             "pointer_target_cap_words": cap_words,
             "span_pair_floor": round(pair_floor, 3),
             "changed_from": args.changed_from, "changed_lines": len(changed_lines) if changed_lines is not None else None,
             "span_baselines": {f"{k[0]}x{k[1]}": round(v, 3) for k, v in sorted(sp.cache.items())},
             "semantic": use_sem, "model": args.model if use_sem else None,
             "thresholds": {"lexical": args.lex_threshold, "semantic": args.sem_threshold,
                            "overlap": args.overlap_threshold, "min_terms": args.min_terms,
                            "max_pairs": args.max_pairs, "very_high": args.very_high,
                            "min_words": args.min_words, "cluster": args.cluster_threshold,
                            "span_percentile": args.span_percentile, "span_samples": args.span_samples},
             "combined_score": "0.6*semantic + 0.4*lexical" if use_sem else "lexical"}
    # sentence ids in pairs/clusters index the filtered list; spans and pointers index sentences_all (gid)
    Path(args.json).write_text(json.dumps({"stats": stats, "sentences": sentences, "pairs": pairs, "clusters": clusters,
                                           "pointers": items, "pointer_repeats": pointer_repeats, "spans": spans,
                                           "all_sentences": [{k: v for k, v in s.items() if k in ("gid", "file", "line", "section", "text")} for s in sentences_all]},
                                          indent=1) + "\n", encoding="utf-8")

    def where(s):
        lab = f" [{s['label']}]" if s["label"] else ""
        return f"`{s['file']}:{s['line']}` § {s['section']}{lab}"

    def span_where(g0, g1):
        a, b = sentences_all[g0], sentences_all[g1]
        lines = f"{a['line']}" if a["line"] == b["line"] else f"{a['line']}-{b['line']}"
        return f"`{a['file']}:{lines}` § {a['section']}"

    def span_text(g0, g1):
        return " ".join(sentences_all[g]["text"] for g in range(g0, g1 + 1))

    out = ["# Sentence similarity candidates", "",
           f"Sentences: {n} (all {len(sentences_all)}). Pairs scored: {stats['pairs_scored']}. Over threshold: {candidates}. Shortlisted: {len(pairs)}. Clusters (3+): {len(clusters)}. "
           f"Pointers resolved: {len(items)} (adding nothing: {len(adds_nothing)}; expanding to a repeat: {len(pointer_repeats)}). Span pairs: {n_spans}.", "",
           f"Thresholds: lexical >= {args.lex_threshold}, semantic >= {args.sem_threshold}, key-term overlap >= {args.overlap_threshold} (any one), cap {args.max_pairs}; combined = {stats['combined_score']}.", "",
           *(["Scope: edit. Only the matches that include a sentence on one of the %d lines changed since %s are listed; a full review lists every match." % (len(changed_lines), args.changed_from), ""] if changed_lines is not None else []),
           "Candidates only; read each pair and decide real repeat, merge into one referenced home, or different rules.", "", "## Pairs", ""]
    for p in pairs:
        a, b = sentences[p["a"]], sentences[p["b"]]
        flags = [("cross-file" if p["cross_file"] else "same-section" if p["same_section"] else "same-file"),
                 *(["see-link"] if p["see_link"] else [])]
        out += [f"### {p['rank']}. combined {p['combined']} (lexical {p['lexical']}, semantic {p['semantic']}, overlap {p['term_overlap']}; {', '.join(flags)})", "",
                f"- A {where(a)}: {a['text']}", f"- B {where(b)}: {b['text']}", ""]
    out += ["## Clusters", ""]
    for c in clusters:
        out += [f"### Cluster {c['rank']}: {c['size']} sentences, {c['sections']} sections, mean {c['mean_score']}", ""]
        for m in c["members"]:
            s = sentences[m]
            out.append(f"- {where(s)}: {s['text']}")
        out.append("")
    out += ["## Pointers that add nothing", "",
            "A pointer is listed when the sentence says nothing besides the link, when an always-on rule points to another always-on rule, or when the rest of the sentence only restates the target.", ""]
    for k in adds_nothing:
        it = items[k]
        s = sentences_all[it["s"]]
        out += [f"### P{it['id'] + 1}. {'; '.join(it['flags'])}", "",
                f"- Sentence {where(s)}: {s['text']}",
                f"- Link: `{it['pointer']}` -> `{it['target']}`",
                f"- Target `{it['t_file']}:{it['t_line']}` § {it['t_section']}: {it['t_text']}{' ...' if it['t_cut'] else ''}",
                f"- Expanded vs target: lexical {it['expanded_vs_target']['lexical']}, semantic {it['expanded_vs_target']['semantic']}; rest-of-sentence terms covered by target {it['covered']}; rest terms: {', '.join(it['rest_terms']) or 'none'}", ""]
    out += ["## Pointers whose expansion repeats another sentence", ""]
    for r in pointer_repeats:
        it = items[r["pointer_item"]]
        s = sentences_all[it["s"]]
        y = sentences_all[r["y"]]
        out += [f"### combined {r['combined']} (lexical {r['lexical']}, semantic {r['semantic']}) for pointer P{it['id'] + 1}", "",
                f"- Pointer sentence {where(s)}: {s['text']}", f"- Target `{it['t_file']}:{it['t_line']}`: {it['t_text']}",
                f"- Repeated by {where(y)}: {y['text']}", ""]
    out += ["## Passage repeats", "",
            f"Span cap {cap} sentences (95th percentile of bullet and bullet-group length). Each span pair beats the {args.span_percentile}th percentile of random spans of the same lengths (the baseline in parentheses).", ""]
    for f in spans:
        out += [f"### S{f['rank']}. {f['a_len']} + {f['b_len']} sentences, similarity {f['sim']} (baseline {f['thr']}, margin {f['margin']}, counterpart share (weaker side) {f['support']}; {f['via']})", "",
                f"- A {span_where(f['a0'], f['a1'])}: {span_text(f['a0'], f['a1'])}", f"- B {span_where(f['b0'], f['b1'])}: {span_text(f['b0'], f['b1'])}", ""]
    Path(args.md).write_text("\n".join(out) + "\n", encoding="utf-8")
    print(json.dumps(stats, indent=1))
    if run_failed:
        print("FAILED: this run has no meaning score, so its output is incomplete and does not count", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
