#!/usr/bin/env python3
"""Run the scripted passes of one doc and write one proof file for each.

usage: run-passes.py --doc DOC.md --check check.py [--similarity sentence-similarity.py] [--pre-fix-doc FILE] [--changed-from BASE_DOC] [--out DIR] [--only check|similarity]

The proof files go to <doc folder>/.passes/ unless --out says otherwise. Each one records the SHA-256 of the exact doc
text it checked, the tool's version and hash, its counts and the time. --pre-fix-doc is the text before the edit's
fixes: the check proof then also counts, for each check id, the findings that text had and the lines it flagged, which
the review log uses. push-gate.py reads the proofs. Nothing here edits the doc.
"""
import argparse, collections, datetime, hashlib, json, os, re, shutil, subprocess, sys, tempfile

def sha(b): return hashlib.sha256(b).hexdigest()
def doc_sha(path): return sha(open(path, "rb").read().decode("utf-8").replace("\r\n", "\n").encode("utf-8"))
def tool_info(path):
    raw = open(path, "rb").read()
    mark = re.search(r"^#\s*(pr\d+)", raw.decode("utf-8", "replace"), re.M)
    return {"tool": os.path.basename(path), "tool_sha256": sha(raw), "tool_version": mark.group(1) if mark else None}
def now(): return datetime.datetime.now().astimezone().isoformat(timespec="seconds")
def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout, r.stderr

KIND_TO_ID = {"steps too long": "steps-too-long", "step too long": "step-too-long", "sentence too long": "sentence-too-long", "acronym not spelled out": "acronym-not-spelled-out",
 "heading not sentence case": "heading-not-sentence-case", "link text is an anchor name": "link-text-is-anchor", "sentence with several exceptions": "several-exceptions",
 "hedge word": "hedge-word", "may used": "avoid-may", "redundant link": "redundant-link", "bare this": "bare-this", "nested parentheses": "nested-parentheses",
 "spelled-out duration": "spelled-out-duration", "heading collision": "heading-collision", "missing enforcer": "missing-enforcer", "unknown enforcer": "unknown-enforcer",
 "judgment is mechanical": "judgment-is-mechanical", "group test": "group-test", "nesting too deep": "nesting-too-deep", "nesting skips a level": "nesting-skips-a-level",
 "leftover Constraints": "leftover-constraints", "findall goal": "findall-goal", "diagram should be open": "diagram-should-be-open", "diagram should be collapsed": "diagram-should-be-collapsed",
 "diagram has no key": "diagram-has-no-key", "variable used once": "variable-used-once", "step variable not in head": "step-variable-not-in-head", "head variable not in steps": "head-variable-not-in-steps", "glossary term linked twice": "glossary-linked-twice", "unlinked first use": "unlinked-first-use", "undefined jargon": "undefined-jargon", "undefined backtick": "undefined-backtick", "rule structure": "rule-structure", "principle number": "principle-number", "diagram node has no role": "diagram-node-has-no-role", "diagram drift": "diagram-drift", "bad suppression": "bad-suppression"}

def kind_id(k): return KIND_TO_ID.get(k) or re.sub(r"[^a-z0-9]+", "-", k.lower()).strip("-")

def by_check(out, doc_lines):
    c = collections.Counter(); hashes = collections.defaultdict(list)
    for l in out.splitlines():
        m = re.match(r"finding: ([^:]+?): line (\d+)", l) or re.match(r"finding: ([^:]+?):()", l)
        if not m: continue
        cid = kind_id(m.group(1).strip()); c[cid] += 1
        if m.group(2) and doc_lines and int(m.group(2)) <= len(doc_lines):
            hashes[cid].append(hashlib.sha1(doc_lines[int(m.group(2)) - 1].strip().encode("utf-8")).hexdigest()[:12])
    return dict(c), {k: v[:40] for k, v in hashes.items()}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True); ap.add_argument("--check", required=True)
    ap.add_argument("--similarity"); ap.add_argument("--out"); ap.add_argument("--pre-fix-doc")
    ap.add_argument("--changed-from", help="the doc before the edit: on a normal edit, the Similarity check then lists only the matches that include a sentence on a changed line; leave it out on a full review")
    ap.add_argument("--only", choices=["check", "similarity"])
    a = ap.parse_args()
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.doc)), ".passes")
    os.makedirs(out, exist_ok=True)
    dsha = doc_sha(a.doc); results = {}
    if a.only in (None, "check"):
        rc, so, se = run([sys.executable, a.check, a.doc])
        done = [int(m.group(1)) for l in so.splitlines() for m in [re.match(r"^(\d+) findings not suppressed$", l)] if m]
        fnd = [l for l in so.splitlines() if l.startswith("finding:")]
        supp = collections.Counter(re.match(r"suppressed: (\S+) in", l).group(1) for l in so.splitlines() if l.startswith("suppressed: ") and re.match(r"suppressed: (\S+) in", l))
        p = {"pass": "Scripted check", "doc_sha256": dsha, **tool_info(a.check), "exit_code": rc,
             "findings": len(fnd), "findings_line": done[-1] if done else None,
             "diagram_findings": len([w for w in fnd if w.startswith("finding: diagram")]),
             "suppressions": dict(supp), "ran_at": now()}
        if not done or done[-1] != len(fnd): p["failed"] = True
        if a.pre_fix_doc:
            pre = open(a.pre_fix_doc, "rb").read().decode("utf-8").replace("\r\n", "\n")
            tmp = os.path.join(tempfile.mkdtemp(), "pre.md"); open(tmp, "w", encoding="utf-8", newline="\n").write(pre)
            tdir = os.path.join(os.path.dirname(tmp), "tools"); os.makedirs(tdir, exist_ok=True)
            src_tools = os.path.join(os.path.dirname(os.path.abspath(a.doc)), "tools")
            if os.path.isdir(src_tools):
                for f in os.listdir(src_tools):
                    if f.endswith(".py"): open(os.path.join(tdir, f), "wb").write(open(os.path.join(src_tools, f), "rb").read())
            _, so2, _ = run([sys.executable, a.check, tmp])
            bc, hs = by_check(so2, pre.split("\n"))
            p["pre_fix_by_check"] = bc; p["pre_fix_line_hashes"] = hs
        json.dump(p, open(os.path.join(out, "scripted-check.json"), "w"), indent=1)
        results["check"] = p
    if a.similarity and a.only in (None, "similarity"):
        tmp = tempfile.mkdtemp()
        jp, mp = os.path.join(tmp, "sim.json"), os.path.join(tmp, "sim.md")
        cmd = [sys.executable, a.similarity, a.doc, "--json", jp, "--md", mp]
        if a.changed_from:
            cmd += ["--changed-from", a.changed_from]
        rc, so, se = run(cmd)
        p = {"pass": "Similarity check", "doc_sha256": dsha, **tool_info(a.similarity), "exit_code": rc, "ran_at": now()}
        if rc == 0 and os.path.exists(jp):
            d = json.load(open(jp, encoding="utf-8")); st = d.get("stats", {})
            p.update({"clusters": len(d.get("clusters", [])), "pairs": len(d.get("pairs", [])),
                      "pointers_adding_nothing": st.get("pointers_adding_nothing"),
                      "changed_from": st.get("changed_from"), "changed_lines": st.get("changed_lines"),
                      "meaning_score": bool(st.get("semantic")) and "semantic" in str(st.get("combined_score"))})
            shutil.move(jp, os.path.join(out, "similarity.json")); shutil.move(mp, os.path.join(out, "similarity.md"))
        else: p.update({"failed": True, "meaning_score": False, "clusters": None})
        json.dump(p, open(os.path.join(out, "similarity-check.json"), "w"), indent=1)
        results["similarity"] = p
    for k, v in results.items(): print(k, json.dumps({x: v[x] for x in v if x not in ("tool_sha256", "pre_fix_line_hashes")}))
    return 0

if __name__ == "__main__": sys.exit(main())
