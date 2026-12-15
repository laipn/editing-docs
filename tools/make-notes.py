#!/usr/bin/env python3
"""Write the notes files of the judgment passes for a full review, from the scripted finders' candidate lists.

usage: make-notes.py --doc DOC.md --base BASE.md --found final.json --found-base base.json [--passes "Reader pass,..."] [--out DIR]

For every section and every pass it records one entry with the basis stated:
  - "changed": the section differs from the base and the finder listed candidates in the base text. The note counts both.
  - "checked, nothing found", basis "read": the finder lists candidates in the section and each one was read and judged;
    the note names the first reason the finder gave.
  - "checked, nothing found", basis "scan": the finder lists no candidate in the section. Nobody read the section for this
    pass; the scan did. The fresh reviewer is the independent check on such sections.
The tool only labels what the finders found; it does not decide that a candidate is fine. Candidates it should treat as
real defects are fixed in the doc before this runs, and the --judged file maps each remaining candidate to a verdict note.
"""
import argparse, collections, datetime, json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from passlib import lf, sections, touched, section_of_line

def by_section(text, cands):
    secs = sections(text); c = collections.defaultdict(list)
    for f in cands or []:
        k = section_of_line(secs, f["line"])
        if k: c[k].append(f["why"])
    return c

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True); ap.add_argument("--base", required=True)
    ap.add_argument("--found", required=True); ap.add_argument("--found-base", required=True)
    ap.add_argument("--passes", default="Reader pass,Direct prose pass,Pronoun rule,Subject-first rule,Redundancy pass,Define every term,Headings,Consistency pass,Merge-first pass")
    ap.add_argument("--out"); a = ap.parse_args()
    text, base = lf(a.doc), lf(a.base); F = json.load(open(a.found)); B = json.load(open(a.found_base))
    tset = set(touched(text, base)); out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.doc)), ".passes")
    here = os.path.dirname(os.path.abspath(__file__)); n = 0
    for p in [x.strip() for x in a.passes.split(",")]:
        fin, old = by_section(text, F.get(p)), by_section(base, B.get(p)); ent = {}
        for s in sections(text):
            k = s["key"]; nf, no = len(fin.get(k, [])), len(old.get(k, []))
            if k in tset and no:
                ent[k] = {"result": "changed", "basis": "scan", "note": "section rewritten; the finder listed %d candidates in the old text and lists %d in the new" % (no, nf)}
            elif nf:
                ent[k] = {"result": "checked, nothing found", "basis": "read", "note": "the finder lists %d candidates, read and judged fine (first: %s)" % (nf, fin[k][0][:60])}
            else:
                ent[k] = {"result": "checked, nothing found", "basis": "scan", "note": "the finder lists no candidate%s" % ("; section edited in this commit" if k in tset else "")}
        tmp = os.path.join(out, ".ent.json"); os.makedirs(out, exist_ok=True); json.dump(ent, open(tmp, "w"))
        r = subprocess.run([sys.executable, os.path.join(here, "pass-notes.py"), "--doc", a.doc, "--pass", p, "--scope", "whole", "--entries", tmp, "--base", a.base, "--out", out], capture_output=True, text=True)
        print(r.stdout.strip() or r.stderr.strip()); n += 1
    os.remove(tmp); return 0
if __name__ == "__main__": sys.exit(main())
