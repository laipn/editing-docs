#!/usr/bin/env python3
"""Planted-defect check for a full review.

  seed-defects.py plant --doc DOC.md --work DIR [--seed N]
      copies the doc to DIR/scratch.md, plants 2 or 3 known defects for each pass, picked at random from the pass's
      catalog (the doc's defect catalog recipe), and writes the answer key to DIR/.key/answers.json.
  seed-defects.py grade --doc DOC.md --work DIR --findings findings.json [--out .passes/defect-test.json]
      compares what each pass found on the scratch copy with the key. A miss fails the review, except for the soft
      passes, which are reported only. Misses are written to DIR/missed-checks.md for the missed check.

The scratch copy never goes back into the real doc, and the passes never read the key.
"""
import argparse, datetime, json, os, random, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import editcheck
from passlib import lf, sha_text, sections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import importlib.util
_s = importlib.util.spec_from_file_location("pass_assist", os.path.join(os.path.dirname(os.path.abspath(__file__)), "pass-assist.py"))
PA = importlib.util.module_from_spec(_s); _s.loader.exec_module(PA)

CATALOG = {  # pass -> defect types
 "Scripted check": ["long-sentence", "may-word", "hedge-word", "redundant-link", "bare-this", "nested-parentheses", "spelled-duration", "long-paragraph", "chained-sentence", "far-subject", "missing-enforcer", "unknown-enforcer", "judgment-mechanical", "trigger-unlisted", "trigger-unknown-check"],
 "Similarity check": ["reworded-duplicate"],
 "Consistency check": ["conflicting-number"],
 "Reader check": ["missing-input"],
 "Pronoun check": ["bare-pronoun"],
 "Subject-first check": ["nested-parentheses"],
 "Direct prose check": ["hedge-word", "filler-opener"],
 # merged passes (edit-skill, 2026-12-15)
 "Redundancy check": ["reworded-duplicate", "restating-sentence", "filler-opener"],
 "Headings check": ["duplicate-heading", "near-duplicate-heading", "renamed-heading"],
 "Define every term": ["undefined-term", "undefined-label"],
 "Merge-first check": ["reworded-duplicate"],
 "Anchor renames check": ["alias-anchor"],
}
MERGED = {"Single-home pass": "Redundancy check", "Sentence necessity pass": "Redundancy check", "Heading fit pass": "Headings check", "Heading collision pass": "Headings check", "Glossary pass": "Define every term"}
SY = ['quill','vex','zorb','mar','pel','drun','kyl','fen','tov','bral']
SOFT = []
# Keep synonym replacements short so a reworded plant stays above the Similarity lex bar (0.60).
SYN = {"always": "still", "never": "not", "make": "build", "makes": "builds", "keep": "hold", "keeps": "holds", "only": "just", "each": "every", "when": "once", "until": "till", "stretch": "span", "add": "append", "write": "record", "use": "apply", "before": "prior", "after": "later", "whole": "full", "start": "begin", "end": "finish", "show": "display", "pick": "choose", "picks": "chooses", "drop": "omit", "so": "thus", "with": "via", "because": "since", "need": "require", "needs": "requires"}
# Finders that read Similarity output: a hit on the source (partner) line counts too.
PARTNER_HIT_PASSES = {"Similarity check", "Redundancy check", "Merge-first check", "Single-home pass"}
REWORD_MIN_LEX = 0.85  # stay well above Similarity's lex threshold (0.60) so plants still shortlist on a large doc

def _lex_overlap(a, b):
    ta = set(re.findall(r"[a-z0-9]+", a.lower()))
    tb = set(re.findall(r"[a-z0-9]+", b.lower()))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / float(len(ta | tb))

def reword(s):
    """Paraphrase s enough to differ, but keep lexical overlap high for Similarity's shortlist.

    On a large doc Similarity keeps only the top --max-pairs by score. Plants must stay near
    the source (one or two short synonym swaps) so they still rank when embeddings are off.
    """
    def swap_n(src, n):
        out = []; left = n
        for tok in src.split(" "):
            core = re.sub(r"^\W+|\W+$", "", tok)
            if left > 0 and core.lower() in SYN and not tok.startswith(("[", chr(96))):
                out.append(tok.replace(core, SYN[core.lower()])); left -= 1
            else:
                out.append(tok)
        return " ".join(out)
    candidates = []
    for n in (1, 2):
        r = swap_n(s, n)
        if r != s:
            candidates.append(r)
    # Fall back only when no synonym swap stays above the bar.
    tail = s.rstrip(".") + ", as noted."
    if not candidates:
        candidates.append(tail)
    # Prefer the smallest edit that still clears the bar (one synonym over a long tail).
    def edit_cost(cand):
        a, b = s.split(" "), cand.split(" ")
        return abs(len(a) - len(b)) + sum(x != y for x, y in zip(a, b))
    scored = [(edit_cost(c), -_lex_overlap(s, c), c) for c in candidates if c != s and _lex_overlap(s, c) >= REWORD_MIN_LEX]
    if scored:
        scored.sort()
        return scored[0][2]
    if _lex_overlap(s, tail) >= REWORD_MIN_LEX and tail != s:
        return tail
    return tail

def candidates(text, secs):
    pl = PA.prose_lines(text); res = []
    for n, t, ind in pl:
        if len(t.split()) >= 12 and not re.match(r"^\d+\.", text.split("\n")[n - 1].strip()) or len(t.split()) >= 12:
            res.append((n, t, ind))
    return res

def plant(a):
    rng = random.Random(a.seed)
    text = lf(a.doc); L = text.split("\n"); secs = sections(text)
    cand = candidates(text, secs)
    sec_of = lambda n: next((s["key"] for s in reversed(secs) if s["start"] <= n <= s["end"]), None)
    used = set(); plants = []; inserts = {}; edits = {}
    copied_titles = set(); renamed = set()
    def rule_body(i):
        j = i + 1
        while j < len(L) and not re.match(r'^- ', L[j]) and not L[j].startswith(("#", "<details")): j += 1
        return " ".join(L[i:j])
    skipped = []
    class Skipped(Exception): pass
    def skip(name, ty, why):
        skipped.append((name, ty, why)); print("skipped %s / %s: %s" % (name, ty, why)); raise Skipped()
    def site(exclude_sec=None, need_digit=False):
        if not cand: return None
        for _ in range(500):
            n, t, ind = rng.choice(cand)
            if n in used or n + 1 in used or n - 1 in used: continue
            if exclude_sec and sec_of(n) == exclude_sec: continue
            if need_digit and not re.search(r"\d", t): continue
            return n, t, ind
        # a short doc runs out of lines with unused neighbours: allow a line whose neighbour holds a plant
        for n, t, ind in cand:
            if n in used: continue
            if exclude_sec and sec_of(n) == exclude_sec: continue
            if need_digit and not re.search(r"\d", t): continue
            return n, t, ind
        # every line holds a plant already: place the defect beside an earlier one rather than skip it
        for n, t, ind in cand:
            if exclude_sec and sec_of(n) == exclude_sec: continue
            if need_digit and not re.search(r"\d", t): continue
            return n, t, ind
        return None
    def sentence_from(t):
        ss = [x for x in PA.sentences(t) if 10 <= len(x.split()) <= 40 and chr(96) not in x]
        return rng.choice(ss) if ss else None
    wordsA = "the clip".split()
    LONG = " Each of the steps in this section runs in the order that the editor has chosen for it and in the way that the build has been set up to run it, and it keeps going through every file that the earlier steps have written and every file that the later steps are still going to read, so that nothing is lost between one step and the step that follows it in the build."
    chosen = only_checks(a)
    for name, types in CATALOG.items():
        if chosen is not None and name not in chosen:
            continue
        plan = list(types) if (a.check_all and name == "Scripted check") else [rng.choice(types) for _ in range(rng.choice([2, 3]))]
        queue = list(plan); want = len(plan); done0 = len(plants); tries = 0
        while queue:
            ty = queue.pop(0); skipped_before = len(skipped)
            try:
                got = site(need_digit=(ty == "conflicting-number"))
                if got is None and ty == "conflicting-number": got = site()
                if got is None: skip(name, ty, "the doc has no prose line or bullet where a defect can be placed")
                n, t, ind = got
                pre = " " * ind + "- "; txt = None; extra = {}
                if ty == "long-sentence":
                    st = [x for x in range(len(L)) if re.match(r"^\d+\. ", L[x]) and (x + 1) not in used and 600 < x and "allow sentence-too-long" not in next((q["body"] for q in secs if q["start"] <= x + 1 <= q["end"]), "") and chr(96) * 3 + "prolog" in next((q["body"] for q in secs if q["start"] <= x + 1 <= q["end"]), "")]
                    if st:
                        x = rng.choice(st)
                        edits[x + 1] = L[x] + LONG
                        used.add(x + 1); plants.append({"pass": name, "type": ty, "orig_line": x + 1, "span": 1}); continue
                    # no BUILD-style Prolog step: lengthen a sentence of an ordinary numbered step instead
                    st2 = []
                    for q in secs:
                        if q["level"] < 3: continue
                        body = q["body"].split("\n")
                        if not any(re.match(r"\s*\d+\. ", l) for l in body): continue
                        for k in range(q["start"], q["end"]):
                            if re.match(r"\s*\d+\. ", L[k]) and (k + 1) not in used: st2.append(k)
                    if not st2: skip(name, ty, "the doc has no numbered step whose sentences the length limits check counts")
                    x = rng.choice(st2)
                    edits[x + 1] = L[x] + LONG
                    used.add(x + 1); plants.append({"pass": name, "type": ty, "orig_line": x + 1, "span": 1}); continue
                elif ty == "alias-anchor":
                    tgt = [i for i, l in enumerate(L) if re.match(r'^- <a id="[^"]+"></a>\*\*', l) and (i + 1) not in used]
                    if not tgt: tgt = [i for i, l in enumerate(L) if re.match(r'^\s*- (?:<a id="[^"]+"></a>)+', l) and (i + 1) not in used]
                    if not tgt: tgt = [i for i, l in enumerate(L) if re.match(r'^\s*<a id="[^"]+"></a>', l) and (i + 1) not in used]
                    if not tgt: skip(name, ty, "the doc has no anchored item that can carry a second anchor")
                    i = rng.choice(tgt); l2 = re.sub(r'^(\s*(?:- )?<a id="([^"]+)"></a>)', lambda m: m.group(1) + '<a id="%s-old"></a>' % m.group(2), L[i], count=1)
                    edits[i + 1] = l2; used.add(i + 1); plants.append({"pass": name, "type": ty, "orig_line": i + 1, "span": 1}); continue
                elif ty in ("long-paragraph", "chained-sentence", "far-subject"):
                    # place only where the prose checks read: outside Recipe, Diagram and Changelog blocks, tables and code
                    ok = set()
                    for kind, st0, ix in editcheck.prose_blocks(L):
                        ok.update(i + 1 for i in ix)
                    cs = [c for c in cand if c[0] in ok and c[0] not in used]
                    if not cs: skip(name, ty, "the doc has no prose line outside its recipe blocks where a defect can be placed")
                    n, t, ind = rng.choice(cs)
                if ty == "long-paragraph": txt = "The editor opens the draft and checks the first clip. The editor then reads the captions on the draft. After that the editor saves the draft and closes it. The editor writes a note about the draft in the log. Finally the editor moves on to the next draft in the list."
                elif ty == "chained-sentence": txt = "The editor opens the draft, the editor checks the captions, the editor saves the draft, and the editor closes the draft."
                elif ty == "far-subject": txt = "The editor who opens the draft after the long export of the last build saves the captions."
                elif ty == "may-word": txt = "The editor may run this step again whenever the result looks wrong."
                elif ty == "hedge-word": txt = "This part is basically a bit loose and roughly right most of the time."
                elif ty == "filler-opener": txt = "It is important to keep in mind that this part of the doc matters for the whole build."
                elif ty == "redundant-link": txt = "See [Draft](#draft) and then [Draft](#draft) again for the rest of the build."
                elif ty == "bare-this": txt = "This is the reason the next step runs."
                elif ty == "spelled-duration": txt = "The step waits 12 seconds before it runs again."
                elif ty in ("trigger-unlisted", "trigger-unknown-check"):
                    rows = [i for i, l in enumerate(L) if re.match(r"^\| [a-z\-]+ \| .*\| .*\[[^\]]+\]\(#[^)]+\) \|$", l)]
                    if not rows: skip(name, ty, "the doc has no trigger table row with a linked check")
                    if ty == "trigger-unknown-check":
                        tgt = [i for i in rows if (i + 1) not in used]
                        if not tgt: skip(name, ty, "every trigger table row is already used")
                        i = rng.choice(tgt); l2 = re.sub(r" \|$", ", [No such check](#no-such-check) |", L[i])
                    else:
                        # take one check out of every row that names it, so it is in no row of the table
                        links = {}
                        for i in rows:
                            for lk in re.findall(r"(?:, )?\[[^\]]+\]\(#[^)]+\)", L[i]):
                                links.setdefault(re.search(r"\(#([^)]+)\)", lk).group(1), []).append(i)
                        cands = [a for a, ix in links.items() if all((i + 1) not in used for i in ix) and any(L[i].count("](#") > 1 for i in ix)]
                        if not cands: skip(name, ty, "no linked check can be taken out of every row that names it")
                        anc = rng.choice(sorted(cands))
                        i = next((q for q, l in enumerate(L) if l.startswith('- <a id="%s"></a>' % anc)), links[anc][0])  # the finding names the check's own line
                        for k in links[anc]:
                            l3 = L[k]
                            m = re.search(r", \[[^\]]+\]\(#" + re.escape(anc) + r"\)", l3)
                            if m: l3 = l3[:m.start()] + l3[m.end():]
                            else: l3 = re.sub(r"\[[^\]]+\]\(#" + re.escape(anc) + r"\), ", "", l3, count=1)
                            edits[k + 1] = l3; used.add(k + 1)
                        plants.append({"pass": name, "type": ty, "orig_line": i + 1, "span": 1}); continue
                    if l2 == L[i]: skip(name, ty, "the edit left the line unchanged")
                    edits[i + 1] = l2; used.add(i + 1); plants.append({"pass": name, "type": ty, "orig_line": i + 1, "span": 1}); continue
                elif ty in ("missing-enforcer", "unknown-enforcer", "judgment-mechanical"):
                    tgt = [i for i, l in enumerate(L) if re.match(r'^- (?:<a id="[^"]+"></a>)+\*\*(' + {"missing-enforcer": 'Avoid "may"|Link text', "unknown-enforcer": 'Sentence case|Spell out acronyms', "judgment-mechanical": 'Sentence length'}[ty] + ')', l) and (i + 1) not in used]
                    if not tgt:
                        rule = [i for i, l in enumerate(L) if re.match(r'^- (?:<a id="[^"]+"></a>)+\*\*', l) and "Enforced by: " in l and (i + 1) not in used]
                        if ty == "unknown-enforcer": rule = [i for i in rule if re.search(r"Enforced by: (?:[^.;]*; )*check\.py [a-z\-]+", L[i])]
                        if ty == "judgment-mechanical": rule = [i for i in rule if re.search(r"\b(at most|no more than|more than|over|under)\s+(about\s+)?\d+\s+(words|sentences|characters|lines|items)\b", re.sub(r"Enforced by: .*?(Runs when:|$)", "", rule_body(i)))]
                        tgt = rule
                    if not tgt: skip(name, ty, "the doc has no check bullet with an Enforced by line that this defect can change")
                    i = rng.choice(tgt); l = L[i]
                    if ty == "missing-enforcer": l2 = re.sub(r" Enforced by: .*$", "", l)
                    elif ty == "unknown-enforcer": l2 = re.sub(r"(Enforced by: check\.py )[a-z\-]+", r"\1no-such-check", l)
                    else: l2 = re.sub(r"Enforced by: .*$", "Enforced by: judgment (Reader check).", l)
                    if l2 == l: skip(name, ty, "the edit left the line unchanged")
                    edits[i + 1] = l2; used.add(i + 1); plants.append({"pass": name, "type": ty, "orig_line": i + 1, "span": 1}); continue
                elif ty == "reworded-duplicate":
                    s0 = None; txt = None; m = None
                    for _ in range(200):
                        m, mt, _i = rng.choice(cand); s0 = sentence_from(mt)
                        if not (s0 and sec_of(m) != sec_of(n) and m not in used and not re.search(r"\d", s0)):
                            s0 = None; continue
                        cand_txt = reword(s0)
                        if cand_txt != s0 and _lex_overlap(s0, cand_txt) >= REWORD_MIN_LEX:
                            txt = cand_txt; break
                        s0 = None
                    if not txt: skip(name, ty, "the doc has no sentence in another section that can be copied and reworded above the Similarity bar")
                    extra = {"partner": m}; used.add(m)
                elif ty == "restating-sentence":
                    s0 = sentence_from(t) or None
                    if not s0: skip(name, ty, "the chosen line has no sentence that can be restated")
                    w = s0.rstrip(".").split(" "); txt = "Put differently, " + " ".join(w[len(w)//2:] + ["and"] + w[:len(w)//2]).lower() + "."
                    extra = {"partner": n}
                elif ty == "conflicting-number":
                    ss = [x for x in PA.sentences(t) if re.search(r"\d", x) and chr(96) not in x]
                    if not ss: skip(name, ty, "the doc has no sentence with a number that can be changed")
                    s0 = ss[0]; txt = re.sub(r"\d+", lambda m: str(int(float(m.group(0))) + 7), s0, count=1); extra = {"partner": n}
                    if txt == s0: skip(name, ty, "the number did not change")
                    m = None
                elif ty == "undefined-term": hy = "%s-%s" % (rng.choice(SY), rng.choice(SY)); txt = "The %s %ser handles the %sing stage before the build moves on. Then the %s keeps its result for the next run." % (hy, rng.choice(SY), rng.choice(SY), hy)
                elif ty == "undefined-label": txt = "The %s %s holds every result until the %s pass has read it." % (rng.choice(SY).title()+rng.choice(SY), rng.choice(["Ledger","Vault","Ring"]), rng.choice(SY).title()+rng.choice(SY))
                elif ty == "missing-input": txt = "Then compare each result with " + chr(96) + rng.choice(SY).title() + rng.choice(SY) + rng.choice(["Table","Grid","Ledger"]) + chr(96) + " from the previous run."
                elif ty == "bare-pronoun": txt = rng.choice(["It does this when that happens.", "This means they stay as it is."])
                elif ty == "nested-parentheses": txt = "The editor picks the clip (the one that fits (or the one before it) when the first is out) and moves on."
                elif ty in ("duplicate-heading", "near-duplicate-heading"):
                    hs = [s for s in secs if s["level"] >= 4 and not re.search(r"[<\[]", s["title"])]
                    if not hs: hs = [s for s in secs if s["level"] >= 3 and not re.search(r"[<\[]", s["title"])]
                    if not hs: hs = [s for s in secs if not re.search(r"[<\[]", s["title"]) and s["title"] != "Glossary"]
                    if not hs: skip(name, ty, "the doc has no heading that can be copied")
                    hs = [s for s in hs if s["start"] not in renamed] or hs
                    h = rng.choice(hs); copied_titles.add(h["title"]); title = h["title"] if ty == "duplicate-heading" else (h["title"][:-1] if h["title"].endswith("s") else h["title"] + "s")
                    txt = "\n" + "#" * h["level"] + " " + title + "\n\nThe editor reads this part after the build ends."; pre = ""; extra = {"heading": True}
                elif ty == "renamed-heading":
                    hs = [s for s in secs if s["level"] >= 4 and not re.search(r"[<\[]", s["title"]) and s["start"] not in used and len(s["body"]) > 600]
                    if not hs: hs = [s for s in secs if not re.search(r"[<\[]", s["title"]) and s["start"] not in used and len(s["body"]) > 200 and s["title"] != "Glossary"]
                    if not hs: skip(name, ty, "the doc has no heading with enough text under it to rename")
                    hs = [s for s in hs if s["title"] not in copied_titles]
                    if not hs: skip(name, ty, "every heading that could be renamed was copied by a duplicate-heading plant")
                    h = rng.choice(hs); renamed.add(h["start"]); edits[h["start"]] = "#" * h["level"] + " Miscellaneous notes"; used.add(h["start"])
                    plants.append({"pass": name, "type": ty, "orig_line": h["start"], "span": 1, "key_section": h["key"]}); continue
                if txt is None: skip(name, ty, "no plant was written")
                used.add(n); inserts[n] = inserts.get(n, []) + [pre + txt if not extra.get("heading") else txt]
                plants.append({"pass": name, "type": ty, "site": n, "span": len(inserts[n][-1].split("\n")), "partner_orig": extra.get("partner"), "text": txt[:80]})
            except Skipped:
                pass
            if len(skipped) > skipped_before and len(plants) - done0 < want and tries < 12:
                tries += 1
                alts = [t for t in types if t != ty] or [ty]
                queue.append(rng.choice(alts))

    # apply insertions bottom-up and compute final lines
    out = list(L)
    for i, ln in edits.items(): out[i - 1] = ln
    for s in sorted(inserts, reverse=True): out[s:s] = sum([x.split("\n") for x in inserts[s]], [])
    ins_sorted = sorted((s, sum(len(x.split("\n")) for x in v)) for s, v in inserts.items())
    shift = lambda o: sum(c for s, c in ins_sorted if s < o)
    for p in plants:
        if "site" in p:
            p["line"] = p["site"] + 1 + shift(p["site"]) + (1 if p["span"] > 1 else 0)
            if p["span"] > 1: p["span"] = 1
            if p.get("partner_orig"): p["partner_line"] = p["partner_orig"] + shift(p["partner_orig"])
        else: p["line"] = p["orig_line"] + shift(p["orig_line"])
    os.makedirs(os.path.join(a.work, ".key"), exist_ok=True)
    open(os.path.join(a.work, "scratch.md"), "w", encoding="utf-8", newline="\n").write("\n".join(out))
    chosen = only_checks(a)
    json.dump({"seed": a.seed, "plants": plants, "for_checks": sorted(chosen) if chosen is not None else None}, open(os.path.join(a.work, ".key", "answers.json"), "w"), indent=1)
    print("planted", len(plants), "defects in", os.path.join(a.work, "scratch.md"), ("for " + ", ".join(sorted(chosen))) if chosen is not None else "for every check")

NEEDS_SIMILARITY = {"Similarity check", "Redundancy check", "Merge-first check"}  # finders that read the similarity output


def only_checks(a):
    """The checks named by --for-check, or None when every check is planted (a full review)."""
    names = [x.strip() for x in (getattr(a, "for_check", None) or []) for x in x.split(",") if x.strip()]
    if not names:
        return None
    known = {k.lower(): k for k in CATALOG}
    out = set()
    for n in names:
        if n.lower() not in known:
            sys.exit("unknown check %r; known checks: %s" % (n, ", ".join(CATALOG)))
        out.add(known[n.lower()])
    return out


def _finding_hit(plant, lines, name):
    """True when a finder reported the plant line (±1) or, for Similarity-backed passes, the partner line (±1)."""
    span = max(1, plant.get("span") or 1)
    plant_line = plant["line"]
    for x in lines:
        if plant_line <= x < plant_line + span:
            return True
        if abs(x - plant_line) <= 1:
            return True
    partner = plant.get("partner_line")
    if partner is not None and name in PARTNER_HIT_PASSES:
        for x in lines:
            if abs(x - partner) <= 1:
                return True
    return False

def grade(a):
    key = json.load(open(os.path.join(a.work, ".key", "answers.json"))); F = json.load(open(a.findings))
    per = {}; per_type = {}; misses = []; plants = key["plants"]
    for p in plants:
        name = p["pass"]; d = per.setdefault(name, {"planted": 0, "caught": 0, "soft": name in SOFT, "misses": []})
        d["planted"] += 1; fl = F.get(name); pt = per_type.setdefault(p["type"], {"pass": name, "planted": 0, "caught": 0}); pt["planted"] += 1
        lines = set(f["line"] for f in (fl or []))
        hit = _finding_hit(p, lines, name)
        if hit: d["caught"] += 1; pt["caught"] += 1
        else:
            m = {"pass": name, "type": p["type"], "line": p["line"], "text": p.get("text", ""), "soft": name in SOFT}
            d["misses"].append(m); misses.append(m)
    hard = [m for m in misses if not m["soft"]]
    res = {"doc_sha256": sha_text(lf(a.doc)), "seed": key["seed"], "plants": len(plants), "per_pass": per, "per_type": per_type,
           "hard_misses": len(hard), "soft_misses": len(misses) - len(hard), "ok": not hard,
           "ran_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.doc)), ".passes", "defect-test.json")
    os.makedirs(os.path.dirname(out), exist_ok=True); json.dump(res, open(out, "w"), indent=1)
    with open(os.path.join(a.work, "missed-checks.md"), "w", encoding="utf-8") as f:
        for m in misses: f.write("- %s missed a planted %s at scratch line %d (%s). Root cause: to record under the missed check.\n" % (m["pass"], m["type"], m["line"], "soft" if m["soft"] else "hard"))
    for n, d in per.items(): print("%-26s planted %d caught %d%s" % (n, d["planted"], d["caught"], " (soft)" if d["soft"] else ""))
    print("OK" if res["ok"] else "FAILED: %d hard misses" % len(hard)); return 0 if res["ok"] else 1

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["plant", "grade"])
    ap.add_argument("--doc", required=True); ap.add_argument("--work", required=True); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--findings"); ap.add_argument("--out"); ap.add_argument("--check-all", action="store_true")
    ap.add_argument("--for-check", action="append", default=[], metavar="CHECK",
                    help="plant only the defect kinds of this new or changed check (repeatable, or comma-separated); leave it out on a full review")
    a = ap.parse_args(); os.makedirs(a.work, exist_ok=True)
    if a.cmd == "plant" and a.for_check:
        only_checks(a)
    return plant(a) if a.cmd == "plant" else grade(a)

if __name__ == "__main__": sys.exit(main() or 0)
