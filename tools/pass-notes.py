#!/usr/bin/env python3
"""Write the notes file of a judgment pass into .passes/.

usage: pass-notes.py --doc DOC.md --pass "Reader check" --scope touched|whole --entries entries.json [--base BASE.md] [--out DIR]

entries.json maps a section key to {"result": "changed" | "checked, nothing found", "note": "one line"}, and may add
"basis": "read" or "scan" (how the section was covered). The tool refuses to write when a section in scope has no
entry. The notes file records the SHA-256 of the doc text, and push-gate.py checks it.
"""
import argparse, datetime, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from passlib import lf, sha_text, slug, sections, touched

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True); ap.add_argument("--pass", dest="pname", required=True)
    ap.add_argument("--scope", choices=["touched", "whole"], required=True); ap.add_argument("--entries", required=True)
    ap.add_argument("--base"); ap.add_argument("--out")
    a = ap.parse_args()
    text = lf(a.doc)
    keys = [s["key"] for s in sections(text)] if a.scope == "whole" else touched(text, lf(a.base))
    ent = json.load(open(a.entries, encoding="utf-8"))
    miss = [k for k in keys if k not in ent]
    if miss: print("REFUSED: no entry for %d sections, first: %s" % (len(miss), miss[:5])); return 1
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.doc)), ".passes")
    os.makedirs(out, exist_ok=True)
    doc = {"pass": a.pname, "doc_sha256": sha_text(text), "scope": a.scope, "sections_in_scope": len(keys),
           "ran_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "entries": {k: ent[k] for k in keys}}
    json.dump(doc, open(os.path.join(out, slug(a.pname) + ".notes.json"), "w"), indent=1)
    print("wrote", slug(a.pname) + ".notes.json", len(keys), "sections"); return 0

if __name__ == "__main__": sys.exit(main())
