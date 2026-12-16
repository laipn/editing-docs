#!/usr/bin/env python3
"""Scripted finders behind the judgment passes. They list candidates with line numbers and never edit the doc.

usage: pass-assist.py --doc DOC.md --out findings.json [--passes "Reader check,..."] [--check check.py]
                      [--sim sim.json]

The output maps each pass name to a list of {"line": n, "why": text}.
"""
import argparse, collections, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from passlib import lf, sections, section_of_line, fence_mask

STOP = set("a an the of to in on at for and or but is are was were be been it this that these those with as by from into than then so not no do does did can will should must only each every any all its their his her there when where which who what how if when after before about over under also more most such one two".split())
FILLER = re.compile(r"\b(it is important to|it is worth|please note|keep in mind that|needless to say|as mentioned|in other words|put differently|it should be noted)\b", re.I)
PRON = re.compile(r"\b(it|this|that|they|them|those)\b", re.I)

def prose_lines(text):
    """(line number, text, indent) of prose bullets and paragraphs outside code, tables, diagrams, changelogs."""
    out = []; det = 0; skip = 0
    L0 = text.split("\n"); fm = fence_mask(L0)
    for i, l in enumerate(L0):
        s = l.strip()
        if fm[i]: continue
        if s.startswith("<details"):
            det += 1; skip += 1 if re.search(r"Changelog|Diagram", l) else 0
            if "<summary>" not in l: pass
            continue
        if s.startswith("</details>"): det = max(0, det - 1); skip = max(0, skip - 1) if skip else 0; continue
        if s.startswith("<summary>"):
            if re.search(r"Changelog|Diagram", s): skip = max(skip, 1)
            continue
        if skip or not s or s.startswith(("#", "|", "<a id", "Policies:", "Notes:", "Recipe:")): continue
        t = re.sub(r"^(\s*)([-*]|\d+\.)\s+", "", l).strip()
        t = re.sub(r"<a id=\"[^\"]*\"></a>", "", t)
        if len(t.split()) >= 6: out.append((i + 1, t, len(l) - len(l.lstrip())))
    return out

def sentences(t):
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+(?=[A-Z\"])", t) if len(x.split()) >= 5]

def content(s): return {w for w in re.findall(r"[a-z][a-z\-]{2,}", s.lower()) if w not in STOP}
def numbers(s): return sorted(re.findall(r"\d+(?:\.\d+)?", s))

def f_check(text, a, mode):
    # Ask the domain checker for subject-first / prose-limit findings too when it supports
    # PLANTED_DEFECT_STRICT (stream-build gates those until BUILD prose is cleaned).
    env = os.environ.copy(); env["PLANTED_DEFECT_STRICT"] = "1"
    rc = subprocess.run([sys.executable, a.check, a.doc], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env).stdout
    res = []; L = text.split("\n")
    for l in rc.splitlines():
        m = re.match(r"finding: ([^:]+): line (\d+)", l)
        if not m: continue
        if mode == "check": res.append({"line": int(m.group(2)), "why": l[:120]}); continue
        if not re.search(r"undefined|unlinked", m.group(1)): continue
        t = re.search(r'"([^"]+)"|' + chr(96) + r"([^" + chr(96) + r"]+)" + chr(96), l.split(": line", 1)[1])
        term = (t.group(1) or t.group(2)) if t else None
        if not term: continue
        for i, x in enumerate(L):
            if term.lower() in x.lower(): res.append({"line": i + 1, "why": "finding: " + l[:90]}); break
    if mode == "glossary": res += coined_terms(text)
    return res


def coined_terms(text):
    """Define every term, for a checker that does not report undefined terms itself: a coined hyphenated term used two or
    more times, and a coined capitalized name of two or more words inside a sentence, unless the doc's Glossary defines it."""
    L = text.split("\n"); res = []
    gl = "\n".join(l for l in L if re.match(r"^- <a id=\"glossary-", l)).lower()
    prose = [(n, t) for n, t, _ in prose_lines(text)]
    body = "\n".join(t for _, t in prose)
    seen = set()
    for n, t in prose:
        clean = re.sub(chr(96) + r"[^" + chr(96) + r"]*" + chr(96), " ", t)
        clean = re.sub(r"\]\([^)]*\)", "]", clean)
        for hy in re.findall(r"(?<![\w-])([a-z]{3,}(?:-[a-z]{3,})+)(?![\w-])", clean):
            if hy in seen or hy in gl: continue
            if len(re.findall(r"(?<![\w-])" + re.escape(hy) + r"(?![\w-])", body)) < 2: continue
            seen.add(hy); res.append({"line": n, "why": 'undefined jargon "' + hy + '"'})
        for m in re.finditer(r"(?<=[a-z,] )([A-Z][a-z]+(?: [A-Z][a-z]+)+)\b", clean):
            term = m.group(1)
            if term.lower() in seen or term.lower() in gl: continue
            seen.add(term.lower()); res.append({"line": n, "why": 'undefined name "' + term + '"'})
    return res

def f_necessity(pl, secs):
    res = []; by = collections.defaultdict(list)
    for n, t, _ in pl:
        for s in sentences(t):
            if FILLER.search(s): res.append({"line": n, "why": "filler opener"})
            by[section_of_line(secs, n)].append((n, s))
    for k, items in by.items():
        for i in range(len(items)):
            ci = content(items[i][1])
            if len(ci) < 5: continue
            for j in range(i + 1, len(items)):
                cj = content(items[j][1])
                if len(cj) >= 5 and len(ci & cj) / len(ci | cj) >= 0.7 and items[i][1] != items[j][1]:
                    res.append({"line": items[j][0], "why": "restates the sentence at line %d" % items[i][0]})
    return res

def f_cross_dupe(pl, secs, threshold=0.7):
    """Cross-section near-duplicates by content-word overlap.

    Cheap stand-in for the retired Similarity shortlist: flags candidates only.
    Same-section restates stay with f_necessity.
    """
    items = []
    for n, t, _ in pl:
        sec = section_of_line(secs, n)
        for s in sentences(t):
            c = content(s)
            if len(c) >= 5:
                items.append((n, s, c, sec))
    res = []
    for i in range(len(items)):
        ni, _si, ci, seci = items[i]
        for j in range(i + 1, len(items)):
            nj, _sj, cj, secj = items[j]
            if seci == secj:
                continue
            if len(ci & cj) / len(ci | cj) >= threshold:
                res.append({"line": nj, "why": "near-duplicate of line %d in another section" % ni})
                res.append({"line": ni, "why": "near-duplicate of line %d in another section" % nj})
    return res

def pa_numbers_equal(a, b): return numbers(a) == numbers(b)

def f_consistency(pl):
    done_lines = set()
    idx = collections.defaultdict(list); items = []
    for n, t, _ in pl:
        for s in sentences(t):
            if re.search(r"\d", s) and len(content(s)) >= 6: items.append((n, s, content(s)))
    for i, (_, _, c) in enumerate(items):
        for w in c: idx[w].append(i)
    res = []; seen = set()
    for i, (n, s, c) in enumerate(items):
        cand = collections.Counter(j for w in c if len(idx[w]) < 40 for j in idx[w] if j > i)
        for j, cnt in cand.items():
            if cnt < 5: continue
            n2, s2, c2 = items[j]
            if n2 == n: continue
            if len(c & c2) / len(c | c2) >= 0.6 and numbers(s) != numbers(s2) and (i, j) not in seen:
                seen.add((i, j)); done_lines.add(tuple(sorted((n, n2)))); res += [{"line": n, "why": "numbers differ from line %d" % n2}, {"line": n2, "why": "numbers differ from line %d" % n}]
    # A short sentence copied with one number changed can share fewer than 5 content words, so the overlap test above skips it.
    # Two sentences on different lines that read the same once every number is replaced collide too, when the shared text has 5 or more words.
    skel = lambda x: re.sub(r"\s+", " ", re.sub(r"\d+(?:\.\d+)?", "#", x.lower())).strip()
    same = collections.defaultdict(list)
    for n, t, _ in pl:
        for s_ in sentences(t):
            if re.search(r"\d", s_): same[skel(s_)].append((n, s_))
    for k, v in same.items():
        if len(k.split()) < 5: continue
        for x in range(len(v)):
            for y in range(x + 1, len(v)):
                (n, s1), (n2, s2) = v[x], v[y]
                if n == n2 or pa_numbers_equal(s1, s2): continue
                pair = tuple(sorted((n, n2)))
                if pair in done_lines: continue
                done_lines.add(pair)
                res += [{"line": n, "why": "numbers differ from line %d" % n2}, {"line": n2, "why": "numbers differ from line %d" % n}]
    return res

def f_alias(text):
    """Old-name alias anchors: an item with two or more anchors, or two anchor lines in a row."""
    L = text.split("\n"); res = []
    for i, l in enumerate(L):
        if re.search(r'</a><a id="', l): res.append({"line": i + 1, "why": "two or more anchors on one item"})
        elif re.fullmatch(r'<a id="[^"]+"></a>', l.strip()) and i + 1 < len(L) and re.fullmatch(r'<a id="[^"]+"></a>', L[i + 1].strip()):
            res.append({"line": i + 2, "why": "two anchor lines in a row"})
    return res

def f_reader(text):
    L = text.split("\n"); cnt = collections.Counter(); first = {}; fm = fence_mask(L)
    for i, l in enumerate(L):
        if fm[i]: continue
        for m in re.finditer(chr(96) + r"([A-Z][a-z]+(?:[A-Z][a-z]+)+)" + chr(96), l):
            cnt[m.group(1)] += 1; first.setdefault(m.group(1), i + 1)
    return [{"line": first[w], "why": "input %s is named once and nowhere else" % w} for w, c in cnt.items() if c == 1]

def f_heading_collision(text, secs):
    norm = lambda t: re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", "", re.sub(r"s\b", "", t.lower()))).strip()
    d = collections.defaultdict(list)
    for s in secs: d[norm(re.sub(r"<[^>]+>|\[|\]|\([^)]*\)", "", s["title"]))].append(s["start"])
    res = [{"line": n, "why": "heading shares its wording with another"} for v in d.values() if len(v) > 1 for n in v]
    # A near-duplicate also drops the last letter of a heading that already ends in "s", such as "Edit proces" beside "Edit process",
    # which the plural rule above turns into two different forms. Two headings collide when one form is the other plus a final "s".
    keys = sorted(d)
    flagged = {r["line"] for r in res}
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if a and (a + "s" == b or b + "s" == a):
                for n in d[a] + d[b]:
                    if n not in flagged: res.append({"line": n, "why": "heading differs from another only by a final s"}); flagged.add(n)
    return sorted(res, key=lambda r: r["line"])

def f_heading_fit(secs):
    res = []
    for s in secs:
        toks = [w for w in re.findall(r"[a-z]{4,}", s["title"].lower()) if w not in STOP]
        raw = "\n".join(s["body"].split("\n")[1:12])
        body = raw.lower()
        if not toks or len(body) <= 200: continue
        hit = [w for w in toks if w[:5] in body]
        if not hit: res.append({"line": s["start"], "why": "no word of the heading appears in the section's opening"}); continue
        # A heading of two or more content words that shares only a minority of them with its opening fits only
        # when a shared word is used as an ordinary word: lowercase, first in its sentence, or a name in code,
        # a code span or a diagram. A match that is only a capitalized label mid-sentence does not show a fit.
        if len(toks) >= 2 and len(hit) * 2 <= len(toks) and not _ordinary_hit(raw, hit):
            res.append({"line": s["start"], "why": "only a capitalized label in the section's opening matches the heading"})
    return res

def _ordinary_hit(raw, hit):
    F = chr(96) * 3
    spans = [(x.start(), x.end()) for x in re.finditer(r"(?ms)^[ \t]*" + F + r".*?(?:^[ \t]*" + F + r"|\Z)", raw)]
    spans += [(x.start(), x.end()) for x in re.finditer(chr(96) + "[^" + chr(96) + "]*" + chr(96), raw)]
    for m in re.finditer(r"[A-Za-z][a-z\-]*", raw):
        w = m.group(0).lower()
        if not any(w.startswith(h[:5]) for h in hit): continue
        if m.group(0)[0].islower() or any(a <= m.start() < b for a, b in spans): return True
        pre = raw[:m.start()].rstrip()
        if pre == "" or pre[-1] in ".!?:\n|(" or pre.endswith("-") or (pre[-1] in "*_>" and (len(pre) < 2 or pre[-2] in "\n ")): return True
    return False

def f_pronoun(pl):
    res = []
    for n, t, _ in pl:
        for s in sentences(t):
            if len(s.split()) <= 14 and "[" not in s and chr(96) not in s and len(PRON.findall(s)) >= 2 and re.match(r"(It|This|That|They)\b", s):
                res.append({"line": n, "why": "bare pronouns: " + s[:60]})
    return res

def f_subject_first(pl):
    res = []
    for n, t, _ in pl:
        d = 0; mx = 0
        for ch in re.sub(r"\]\([^)]*\)", "]", t):
            if ch == "(": d += 1; mx = max(mx, d)
            elif ch == ")": d = max(0, d - 1)
        if mx >= 2: res.append({"line": n, "why": "parenthesis inside a parenthesis"})
    return res

def _skill_text():
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "SKILL.md")
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""

def f_direct(text, pl):
    src = text if 'recipe-hedge-words"></a>' in text else _skill_text()  # a doc without its own list uses edit-skill's
    hed = re.findall(chr(96) + r"([^" + chr(96) + r"]+)" + chr(96), (re.search(r"recipe-hedge-words\"></a>Hedge words:(.*)", src) or [None, ""])[1])
    rx = re.compile(r"(?<![\w-])(" + "|".join(re.escape(h) for h in hed) + r")(?![\w-])", re.I) if hed else None
    res = []
    for n, t, _ in pl:
        if rx and rx.search(re.sub(chr(96) + r"[^" + chr(96) + r"]*" + chr(96), "", t)): res.append({"line": n, "why": "hedge word"})
        if FILLER.search(t) or re.search(r"\b\d+ to \d+ (seconds|minutes)\b", t): res.append({"line": n, "why": "filler or spelled-out duration"})
    return res

def run(a, only=None):
    text = lf(a.doc); secs = sections(text); pl = prose_lines(text)
    P = {
     "Scripted check": lambda: f_check(text, a, "check"),
     "Glossary pass": lambda: f_check(text, a, "glossary"),
     "Single-home pass": lambda: f_cross_dupe(pl, secs),
     "Sentence necessity pass": lambda: f_necessity(pl, secs),
     "Consistency check": lambda: f_consistency(pl),
     "Reader check": lambda: f_reader(text),
     "Heading collision pass": lambda: f_heading_collision(text, secs),
     "Heading fit pass": lambda: f_heading_fit(secs),
     "Pronoun check": lambda: f_pronoun(pl),
     "Subject-first check": lambda: f_subject_first(pl),
     "Direct prose check": lambda: f_direct(text, pl),
     # merged passes (edit-skill, 2026-12-15): the finders of the passes each one replaced
     "Redundancy check": lambda: (f_cross_dupe(pl, secs) or []) + (f_necessity(pl, secs) or []),
     "Headings check": lambda: (f_heading_collision(text, secs) or []) + (f_heading_fit(secs) or []),
     "Define every term": lambda: f_check(text, a, "glossary"),
     "Merge-first check": lambda: f_cross_dupe(pl, secs),
     "Anchor renames check": lambda: f_alias(text),
    }
    ALIASES = {"Single-home pass": "Redundancy check", "Sentence necessity pass": "Redundancy check", "Heading fit pass": "Headings check", "Heading collision pass": "Headings check", "Glossary pass": "Define every term"}
    out = {}
    for name in (only or list(P)):
        r = P[name](); out[name] = r
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True); ap.add_argument("--out", required=True); ap.add_argument("--passes")
    ap.add_argument("--check"); ap.add_argument("--sim", help="ignored; kept for older callers")
    a = ap.parse_args()
    only = [x.strip() for x in a.passes.split(",")] if a.passes else None
    res = run(a, only)
    json.dump(res, open(a.out, "w"), indent=1)
    print({k: (len(v) if v is not None else "skipped") for k, v in res.items()})

if __name__ == "__main__": main()
