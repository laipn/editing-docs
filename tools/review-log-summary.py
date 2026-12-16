#!/usr/bin/env python3
"""List removal candidates from a doc's review log. It only lists them; nothing is removed.

usage: review-log-summary.py --log path/to/review-log.jsonl --doc path/to/DOC.md

Reads N and the thresholds from the doc's review log recipe (recipe-review-log). For each check it sums the last N full
reviews (backfill lines count as one earlier review) and lists it as a candidate when it caught nothing real in them and
has a real cost: a high suppression or false-positive share, fix verdicts mostly same or worse, or high model cost.
"""
import argparse, collections, json, re, sys

# Older review-log lines name the checks by their earlier names; count them under the current name.
LEGACY = {"Check pass": "Scripted check", "Similarity pass": "Redundancy check", "Similarity check": "Redundancy check", "Reader pass": "Reader check", "Direct prose pass": "Direct prose check",
          "Pronoun rule": "Pronoun check", "Subject-first rule": "Subject-first check", "Redundancy pass": "Redundancy check", "Single-home pass": "Redundancy check",
          "Sentence necessity pass": "Redundancy check", "Consistency pass": "Consistency check", "Headings": "Headings check", "Heading fit pass": "Headings check",
          "Heading collision pass": "Headings check", "Glossary pass": "Define every term", "Merge-first pass": "Merge-first check", "Missed check rule": "Missed check",
          "Planted-defect test": "Planted-defect check", "Enforcer rule": "Enforcer check"}
def legacy(cid):
    pre, _, name = cid.rpartition("judgment: ") if cid.startswith("judgment: ") else ("", "", cid)
    return pre + ("judgment: " if cid.startswith("judgment: ") else "") + LEGACY.get(name, name)

def num(doc, key, default):
    m = re.search(key + r": (\d+(?:\.\d+)?)", doc); return float(m.group(1)) if m else default

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--log", required=True); ap.add_argument("--doc", required=True)
    a = ap.parse_args(); doc = open(a.doc, encoding="utf-8").read()
    N = int(num(doc, "Full reviews looked at", 3)); fp_share = num(doc, "False-positive share", 0.30); sup_share = num(doc, "Suppression share", 0.30)
    bad_ver = num(doc, "Same or worse verdict share", 0.60); usd = num(doc, "Model cost per full review", 1.00)
    rows = [json.loads(l) for l in open(a.log, encoding="utf-8") if l.strip()]
    reviews = sorted({(r["date"], r["doc_sha256"]) for r in rows if r.get("kind") == "commit" and r.get("tier") == "full review"})[-N:]
    keep = set(reviews); per = collections.defaultdict(lambda: collections.Counter())
    for r in rows:
        if r.get("kind") == "removal": continue   # a removed rule is only recorded, it has no counts
        c = per[legacy(r["check"])]
        if r.get("kind") == "backfill": c["catches"] += r.get("clear_catches", 0); c["backfill_possible"] += r.get("possible_catches", 0); continue
        if (r["date"], r["doc_sha256"]) not in keep: continue
        c["reviews"] += 1; c["findings"] += r.get("findings", 0); c["fixed"] += r.get("fixed", 0); c["suppressed"] += r.get("suppressed", 0)
        c["false_positives"] += r.get("false_positives", 0) + r.get("reverted_previous_fixes", 0); c["planted"] += r.get("planted", 0); c["caught"] += r.get("caught", 0)
        c["catches"] += r.get("fixed", 0); c["usd_x1000"] += round(1000 * r.get("model_usd", 0))
        v = r.get("fix_verdicts", {}); c["better"] += v.get("better", 0); c["same"] += v.get("same", 0); c["worse"] += v.get("worse", 0)
    print("Removal candidates over the last %d full reviews (%d seen). The owner decides; nothing is removed here." % (N, len(reviews)))
    cand = 0
    for cid, c in sorted(per.items()):
        if c["catches"] > 0: continue
        reasons = []; f = max(1, c["findings"])
        if c["findings"] and c["suppressed"] / f >= sup_share: reasons.append("suppression share %.0f%%" % (100 * c["suppressed"] / f))
        if c["findings"] and c["false_positives"] / f >= fp_share: reasons.append("false-positive share %.0f%%" % (100 * c["false_positives"] / f))
        nv = c["better"] + c["same"] + c["worse"]
        if nv and (c["same"] + c["worse"]) / nv >= bad_ver: reasons.append("fix verdicts same or worse in %d of %d" % (c["same"] + c["worse"], nv))
        if c["reviews"] and c["usd_x1000"] / 1000 / c["reviews"] >= usd: reasons.append("model cost $%.2f a review" % (c["usd_x1000"] / 1000 / c["reviews"]))
        if reasons:
            cand += 1
            print("- %s: caught nothing real; %s (findings %d, fixed %d, suppressed %d, planted caught %d of %d)" % (cid, "; ".join(reasons), c["findings"], c["fixed"], c["suppressed"], c["caught"], c["planted"]))
    if not cand: print("none")
    return 0

if __name__ == "__main__": sys.exit(main())
