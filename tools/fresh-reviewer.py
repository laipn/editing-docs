#!/usr/bin/env python3
"""Fresh-reviewer spot check for a full review.

usage: fresh-reviewer.py --doc DOC.md --base BASE.md [--notes DIR] [--seed N] [--out PATH] [--model grok-4.7]

A new reviewer, a model call with no context from the edit, redoes 1 or 2 judgment passes, picked at random, on 3 to 5
random sections of the real doc (a touched section weighs 4 times an untouched one). It is given the pass's rule text
and the section, never the original pass's notes. A separate comparison call then checks each finding against the
notes: a miss is a real problem found in a section the original pass marked "checked, nothing found". A finding in a
section the pass marked "changed", a quote that is not in the section and a plain difference of opinion are not misses.
The comparison logs its reasoning for every finding. Needs XAI_API_KEY in the environment. Never prints it.
"""
import argparse, datetime, glob, json, os, random, re, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from passlib import lf, sha_text, sections, touched, slug

API = "https://api.x.ai/v1/chat/completions"
PRICE_IN, PRICE_OUT = 2.00, 6.00  # dollars per million tokens, see the cloud model recipe in the doc
USE = {"in": 0, "out": 0, "calls": 0}

def call(model, system, user):
    body = json.dumps({"model": model, "temperature": 0, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}).encode()
    for attempt in range(3):
        try:
            req = urllib.request.Request(API, data=body, headers={"Content-Type": "application/json", "Authorization": "Bearer " + os.environ["XAI_API_KEY"], "User-Agent": "stream-build-fresh-reviewer/1"})
            d = json.load(urllib.request.urlopen(req, timeout=300))
            u = d.get("usage", {}); USE["in"] += u.get("prompt_tokens", 0); USE["out"] += u.get("completion_tokens", 0); USE["calls"] += 1
            return d["choices"][0]["message"]["content"]
        except Exception as e:
            if attempt == 2: raise
            time.sleep(5)

def jparse(s):
    m = re.search(r"\{.*\}", s, re.S)
    try: return json.loads(m.group(0)) if m else {}
    except Exception: return {}

def rule_text(doc, name):
    m = re.search(r'^- (?:<a id="[^"]+"></a>)+\*\*' + re.escape(name) + r':?\*\*(.*)$', doc, re.M)
    if not m: return None
    t = re.sub(r"\s*Enforced by: .*$", "", m.group(1)).strip()
    return name + ": " + t

REVIEW_SYS = ("You review one section of a technical document against one editing rule. You know nothing about earlier edits "
              "and you have not seen anyone's notes. Report only concrete violations of the rule: quote the exact words from the "
              "section and say which part of the rule they break. Do not report taste, missing content or anything outside the rule. "
              "Answer with JSON only: {\"findings\": [{\"quote\": \"...\", \"problem\": \"...\"}]}, and an empty list when there is none.")
VERDICT_SYS = ("You compare a section of a technical document before and after an edit, judged only by one editing rule. Say whether the AFTER text follows the rule better, the same or worse than the BEFORE text, and why in two sentences. Answer with JSON only: {\"verdict\": \"better\" or \"same\" or \"worse\", \"reasoning\": \"...\"}.")
COMPARE_SYS = ("You decide whether a reviewer's finding is a real violation of an editing rule. A finding is real only when its quote "
               "appears in the section and the quoted words concretely break a stated part of the rule, so that a careful editor would "
               "agree without arguing taste. A matter of opinion, a stylistic preference, or a reading the rule does not state is not real. "
               "Answer with JSON only: {\"real\": true or false, \"reasoning\": \"two or three sentences\"}.")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True); ap.add_argument("--base", required=True); ap.add_argument("--notes")
    ap.add_argument("--seed", type=int, default=None); ap.add_argument("--out"); ap.add_argument("--model", default="grok-4.7")
    a = ap.parse_args()
    text = lf(a.doc); doc_dir = os.path.dirname(os.path.abspath(a.doc))
    ndir = a.notes or os.path.join(doc_dir, ".passes"); out = a.out or os.path.join(ndir, "fresh-review.json")
    seed = a.seed if a.seed is not None else int.from_bytes(os.urandom(4), "big"); rng = random.Random(seed)
    secs = {s["key"]: s for s in sections(text)}; tch = set(touched(text, lf(a.base))); a.base_sections = {s["key"]: s["body"] for s in sections(lf(a.base))}
    notes = {}
    for f in glob.glob(os.path.join(ndir, "*.notes.json")):
        d = json.load(open(f, encoding="utf-8"))
        if d.get("doc_sha256") == sha_text(text) and d["pass"] != "Missed check rule": notes[d["pass"]] = d
    if not notes: print("REFUSED: no notes files for this text"); return 1
    passes = rng.sample(sorted(notes), k=min(len(notes), rng.choice([1, 2])))
    pool = [k for k, s in secs.items() if len(s["body"]) >= 300 and s["level"] >= 3]
    want = rng.choice([3, 4, 5]); picks = []
    while pool and len(picks) < want:
        w = [4 if k in tch else 1 for k in pool]; k = rng.choices(pool, weights=w)[0]; picks.append(k); pool.remove(k)
    results = []; misses = []
    for p in passes:
        rt = rule_text(text, p)
        if not rt: print("REFUSED: no rule text for", p); return 1
        for k in picks:
            body = secs[k]["body"][:14000]
            ans = jparse(call(a.model, REVIEW_SYS, "RULE\n" + rt + "\n\nSECTION\n" + body))
            entry = notes[p]["entries"].get(k, {}); res = {"pass": p, "section": k, "touched": k in tch, "original": entry.get("result"), "findings": []}
            for f in ans.get("findings", [])[:6]:
                q = (f.get("quote") or "").strip(); item = {"quote": q[:300], "problem": (f.get("problem") or "")[:400]}
                norm = lambda s: re.sub(r"\s+", " ", s)
                if not q or norm(q) not in norm(body): item["compared"] = {"real": False, "reasoning": "the quote is not in the section"}
                elif entry.get("result") != "checked, nothing found": item["compared"] = "not compared: the original pass marked this section as changed"
                else:
                    cmp = jparse(call(a.model, COMPARE_SYS, "RULE\n" + rt + "\n\nSECTION\n" + body + "\n\nORIGINAL NOTE\nchecked, nothing found: " + str(entry.get("note")) + "\n\nFINDING\nquote: " + q + "\nproblem: " + item["problem"]))
                    item["compared"] = {"real": bool(cmp.get("real")), "reasoning": str(cmp.get("reasoning"))[:600]}
                    if item["compared"]["real"]: misses.append({"pass": p, "section": k, "quote": q[:200], "problem": item["problem"][:300]})
                res["findings"].append(item)
            if entry.get("result") == "changed" and k in tch and a.base_sections.get(k):
                v = jparse(call(a.model, VERDICT_SYS, "RULE\n" + rt + "\n\nBEFORE\n" + a.base_sections[k][:7000] + "\n\nAFTER\n" + body[:7000]))
                ver = str(v.get("verdict", "")).lower()
                res["fix_verdict"] = {"verdict": ver if ver in ("better", "same", "worse") else "same", "reasoning": str(v.get("reasoning"))[:500]}
            results.append(res)
    doc = {"pass": "Fresh reviewer", "doc_sha256": sha_text(text), "seed": seed, "model": a.model, "passes": passes, "sections": picks,
           "results": results, "misses": misses, "verdicts": {v: sum(1 for r in results if r.get("fix_verdict", {}).get("verdict") == v) for v in ("better", "same", "worse")}, "ok": not misses, "calls": USE["calls"], "tokens_in": USE["in"], "tokens_out": USE["out"],
           "est_cost_usd": round(USE["in"] / 1e6 * PRICE_IN + USE["out"] / 1e6 * PRICE_OUT, 4),
           "ran_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
    os.makedirs(os.path.dirname(out), exist_ok=True); json.dump(doc, open(out, "w"), indent=1)
    print("passes", passes, "sections", picks, "findings", sum(len(r["findings"]) for r in results), "misses", len(misses), "calls", USE["calls"], "cost $%.4f" % doc["est_cost_usd"])
    return 0 if not misses else 1

if __name__ == "__main__": sys.exit(main())
