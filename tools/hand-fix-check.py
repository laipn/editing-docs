#!/usr/bin/env python3
"""Gate check for hand fixes of a run's output, from the hand fix recipe of edit-skill (SKILL.md#recipe-hand-fix).

usage:
  hand-fix-check.py check --log decisions.jsonl [--log ...] [--proofs DIR] [--out report.json]
  hand-fix-check.py proof --proofs DIR --id ID --issue TEXT --rule ANCHOR --rerun TEXT --input TEXT --result "reproduced"|"not reproduced"
  hand-fix-check.py selftest [--out selftest.json]

A hand fix is a line of decisions.jsonl with "stopgap": true. check exits 1 and prints one BLOCKED line for each of:
  - a hand fix with no "root_cause_rule", "kind" or "id";
  - a "doc_fix" that is not proposed, approved or verified;
  - a "verified" doc fix whose "rerun_result" is not "reproduced", or that has no proof file hand-fix-<id>.json in the proofs
    folder with the keys issue, rule_changed, rerun, input and result, and a result of "reproduced".
It also counts the hand fixes by kind, which the script-it trigger reads (3 or more of one kind). It reads, never edits.
selftest plants two bad log lines and one good one in a temp folder, and reports how many bad lines were blocked.
"""
import argparse, collections, datetime, json, os, sys, tempfile

STATUS = ("proposed", "approved", "verified")
KEYS = ("issue", "rule_changed", "rerun", "input", "result")

def load(path):
    out = []
    for n, l in enumerate(open(path, encoding="utf-8"), 1):
        l = l.strip()
        if not l: continue
        try: d = json.loads(l)
        except Exception: out.append((n, None)); continue
        out.append((n, d))
    return out

def check(logs, proofs):
    bad = []; kinds = collections.Counter(); total = 0
    for path in logs:
        for n, d in load(path):
            where = "%s line %d" % (os.path.basename(path), n)
            if d is None: bad.append("%s is not JSON" % where); continue
            if d.get("stopgap") is not True: continue
            total += 1; kinds[d.get("kind") or "(none)"] += 1
            for k in ("id", "kind", "root_cause_rule"):
                if not str(d.get(k) or "").strip(): bad.append("%s: hand fix has no %s" % (where, k))
            if d.get("doc_fix") not in STATUS: bad.append("%s: doc_fix is '%s', not one of %s" % (where, d.get("doc_fix"), "/".join(STATUS)))
            if d.get("doc_fix") == "verified":
                if d.get("rerun_result") != "reproduced": bad.append("%s: verified doc fix without rerun_result 'reproduced'" % where)
                pf = os.path.join(proofs or ".", "hand-fix-%s.json" % d.get("id"))
                if not os.path.exists(pf): bad.append("%s: verified doc fix with no proof file %s" % (where, os.path.basename(pf)))
                else:
                    try: p = json.load(open(pf, encoding="utf-8"))
                    except Exception: p = {}
                    miss = [k for k in KEYS if not p.get(k)]
                    if miss: bad.append("%s: proof file lacks %s" % (where, ", ".join(miss)))
                    elif p.get("result") != "reproduced": bad.append("%s: proof file result is '%s', so the doc change is not done" % (where, p.get("result")))
    return bad, total, kinds

def selftest():
    tmp = tempfile.mkdtemp(); log = os.path.join(tmp, "decisions.jsonl")
    good = {"id": "g1", "stopgap": True, "kind": "clip-swap", "issue": "swapped an opener", "root_cause_rule": "recipe-example-a", "doc_fix": "proposed", "rerun_result": ""}
    plant1 = {"id": "p1", "stopgap": True, "kind": "text-edit", "issue": "edited an output file by hand", "doc_fix": "proposed"}  # no root-cause rule
    plant2 = {"id": "p2", "stopgap": True, "kind": "clip-swap", "issue": "swapped a clip", "root_cause_rule": "recipe-example-b", "doc_fix": "verified", "rerun_result": "reproduced"}  # no proof file
    res = {}
    for name, rows in (("good", [good]), ("plant-no-root-cause-rule", [plant1]), ("plant-verified-without-proof", [plant2])):
        open(log, "w", encoding="utf-8").write("\n".join(json.dumps(r) for r in rows) + "\n")
        bad, _, _ = check([log], tmp); res[name] = len(bad)
    caught = sum(1 for k in res if k.startswith("plant") and res[k] > 0)
    return {"planted": 2, "caught": caught, "missed": 2 - caught, "false_positives": 1 if res["good"] else 0, "ran_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["check", "proof", "selftest"])
    ap.add_argument("--log", action="append", default=[]); ap.add_argument("--proofs"); ap.add_argument("--out")
    for k in ("id", "issue", "rule", "rerun", "input", "result"): ap.add_argument("--" + k)
    a = ap.parse_args()
    if a.cmd == "selftest":
        r = selftest(); print(json.dumps(r))
        if a.out: json.dump(r, open(a.out, "w"), indent=1)
        return 0 if r["missed"] == 0 and r["false_positives"] == 0 else 1
    if a.cmd == "proof":
        if not all([a.proofs, a.id, a.issue, a.rule, a.rerun, a.input, a.result]): print("proof needs --proofs --id --issue --rule --rerun --input --result"); return 2
        os.makedirs(a.proofs, exist_ok=True); p = os.path.join(a.proofs, "hand-fix-%s.json" % a.id)
        json.dump({"id": a.id, "issue": a.issue, "rule_changed": a.rule, "rerun": a.rerun, "input": a.input, "result": a.result,
                   "ran_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}, open(p, "w"), indent=1); print("wrote", p); return 0
    bad, total, kinds = check(a.log, a.proofs)
    for b in bad: print("BLOCKED:", b)
    rep = {"hand_fixes": total, "by_kind": dict(kinds), "blocked": len(bad), "repeated_kinds": {k: v for k, v in kinds.items() if v >= 3}}
    print(json.dumps(rep))
    if a.out: json.dump(rep, open(a.out, "w"), indent=1)
    return 1 if bad else 0
if __name__ == "__main__": sys.exit(main())
