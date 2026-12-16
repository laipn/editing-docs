#!/usr/bin/env python3
"""Run the whole planted-defect check for one doc: plant, run each pass's finder on the scratch copy, grade.

usage: run-defect-test.py --doc DOC.md --check check.py --work DIR [--seed N] [--out .passes/defect-test.json] [--check-all]
It writes DIR/scratch.md, the hidden answer key in DIR/.key, DIR/findings.json and the proof file. The similarity run on the
scratch copy takes a few minutes. The real doc is only read.
"""
import argparse, os, subprocess, sys
H = os.path.dirname(os.path.abspath(__file__))
def run(*a):
    r = subprocess.run([sys.executable, *a], capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL); return r
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--doc", required=True); ap.add_argument("--check", required=True); ap.add_argument("--work", required=True)
    ap.add_argument("--seed", default="1"); ap.add_argument("--out"); ap.add_argument("--check-all", action="store_true")
    ap.add_argument("--for-check", action="append", default=[], metavar="CHECK",
                    help="a new or changed check: plant only its defect kinds, and rerun the similarity check only when it reads the similarity output")
    a = ap.parse_args(); os.makedirs(a.work, exist_ok=True)
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.doc)), ".passes", "defect-test.json")
    r = run(os.path.join(H, "seed-defects.py"), "plant", "--doc", a.doc, "--work", a.work, "--seed", a.seed, *(["--check-all"] if a.check_all else []), *[x for c in a.for_check for x in ("--for-check", c)])
    print(r.stdout.strip()[-400:], r.stderr.strip()[-400:])
    scratch = os.path.join(a.work, "scratch.md"); tools = os.path.join(os.path.dirname(os.path.abspath(a.doc)), "tools")
    os.makedirs(os.path.join(a.work, "tools"), exist_ok=True)
    for f in os.listdir(tools):
        if f.endswith(".py"): open(os.path.join(a.work, "tools", f), "wb").write(open(os.path.join(tools, f), "rb").read())
    sim = os.path.join(a.work, "sim.json"); sm = os.path.join(a.work, "sim.md")
    import importlib.util
    spec = importlib.util.spec_from_file_location("seed_defects", os.path.join(H, "seed-defects.py"))
    SD = importlib.util.module_from_spec(spec); spec.loader.exec_module(SD)
    chosen = SD.only_checks(a)
    need_sim = chosen is None or bool(chosen & SD.NEEDS_SIMILARITY)
    if need_sim:
        # Raise the pair cap: a large domain doc has many exact duplicates that fill the
        # default 120 shortlist and crowd out planted reworded-duplicates (especially when
        # embeddings are unavailable and only lexical scores rank pairs).
        r = run(os.path.join(H, "sentence-similarity.py"), scratch, "--json", sim, "--md", sm, "--max-pairs", "800")
        print("similarity exit", r.returncode, (r.stderr or "")[-400:])
    else:
        print("similarity skipped: none of", ", ".join(sorted(chosen)), "reads the similarity output")
    sim_arg = ["--sim", sim] if os.path.exists(sim) else []
    r = run(os.path.join(H, "pass-assist.py"), "--doc", scratch, "--out", os.path.join(a.work, "findings.json"), "--check", a.check, *sim_arg, *(["--passes", ",".join(sorted(chosen))] if chosen is not None else []))
    print(r.stdout.strip()[-600:], r.stderr.strip()[-600:])
    r = run(os.path.join(H, "seed-defects.py"), "grade", "--doc", a.doc, "--work", a.work, "--findings", os.path.join(a.work, "findings.json"), "--out", out)
    print(r.stdout.strip()[-3000:], r.stderr.strip()[-600:]); rc = r.returncode
    import json
    h = run(os.path.join(H, "hand-fix-check.py"), "selftest"); print("hand fix selftest:", h.stdout.strip()[-300:])
    try:
        d = json.load(open(out, encoding="utf-8")); d["hand_fix_selftest"] = json.loads(h.stdout.strip().splitlines()[-1])
        if d["hand_fix_selftest"]["missed"]: d["ok"] = False; d["hard_misses"] = (d.get("hard_misses") or 0) + d["hand_fix_selftest"]["missed"]
        d["for_checks"] = sorted(chosen) if chosen is not None else None; d["similarity_ran"] = need_sim
        json.dump(d, open(out, "w"), indent=1)
    except Exception as e: print("could not add the selftest to the proof:", e); rc = rc or 1
    return rc
if __name__ == "__main__": sys.exit(main())
