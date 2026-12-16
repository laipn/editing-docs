#!/usr/bin/env python3
"""The push gate of edit-skill for one doc. A commit job runs it before the commit and the push.

usage: push-gate.py --doc DOC.md --message-file MSG [--repo DIR --doc-in-repo path/to/DOC.md]
                    [--base BASE.md] [--proofs DIR] [--tool-path FILE ...] [--append-log path/to/review-log.jsonl]

It refuses (exit 1, one "REFUSED:" line for each reason) unless, for the doc text being committed:
  1. every scripted pass of the doc's push gate recipe has a proof file whose SHA-256 is that text's, written by
     run-passes.py, with the tool's hash equal to the tool file given with --tool-path;
  2. the check proof shows no findings, and no baseline of accepted findings exists (the recipe and the proof folder name none);
  3. every judgment pass named in the commit message has a notes file for this text that covers every section in
     its scope (the touched sections, or every section on a full review);
  4. on a full review, the planted-defect proof (with a clean hand fix gate selftest) is for this text and shows no miss;
     with --decisions FILE, no hand fix in that log lacks a root-cause rule, or is verified without a rerun proof (hand-fix-check.py);
  5. the commit message has one "Edit checks:" line that names only edit checks: a pass of the recipe, or an edit check
     the doc or edit-skill defines (an anchored bold entry with an "Enforced by:" sentence), spelled as the
     doc spells it, and names every pass the commit's tier requires. Any other text there fails the gate. A named edit
     check outside the recipe needs a notes file only when its enforcer has a judgment part.
The tier is a full review when the doc has no earlier "Full review:" commit, when the recipe's cadence names a
percentage of changed lines and the lines added plus deleted since that commit, as a share of the doc's lines at that commit,
are more than that percentage, when the recipe's cadence names a number of days and that many days have passed since that commit,
or when the recipe's number of commits that changed the doc (10, by default, unless the cadence names a percentage)
have landed since that commit. A cadence that names no number of days applies no day trigger, and one that names a percentage
and no number of commits applies no commit trigger. A full review commit's message starts with "Full review:".
With --append-log it then appends one line for each check to the review log, from the proofs and notes. It never edits
the doc.
"""
import argparse, datetime, hashlib, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from passlib import lf, sha_text, slug, sections, touched, edit_check_entries

def recipe(doc):
    m = re.search(r'<a id="recipe-push-gate"></a>(.*?)(?=\n- <a id="|\n</details>)', doc, re.S)
    if not m: return None
    r = {}
    for line in m.group(1).split("\n"):
        mm = re.match(r"\s+- ([A-Za-z ]+): (.*?)\.?\s*$", line)
        if mm: r[mm.group(1).strip().lower().replace(" checks", " passes")] = mm.group(2).strip()  # "Scripted checks" and "Scripted passes" name the same key
    return r
def edit_checks(text):
    """The edit checks a doc defines, as {lower name: (name, entry text)}, from the shared parser in passlib.
    A domain doc's own edit checks count too."""
    return {e["name"].lower(): (e["name"], e["body"]) for e in edit_check_entries(text)}
def is_judgment(body): return bool(re.search(r"Enforced by:.*?judgment \(", body))
def names(s): return [x.strip() for x in re.split(r",\s*", s) if x.strip()]
def git(repo, *args):
    r = subprocess.run(["git", "--no-pager", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout.strip()
def sha(b): return hashlib.sha256(b).hexdigest()

def changed_lines(old, new):
    """Lines added plus lines deleted between two versions of a doc, counted as git diff --numstat counts them,
    and the line count of the old version. Returns (changed, old line count)."""
    import difflib
    a = old.replace("\r\n", "\n").splitlines(); b = new.replace("\r\n", "\n").splitlines()
    ch = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "equal": ch += (i2 - i1) + (j2 - j1)
    return ch, len(a)

TYPE_TO_ID = {"long-sentence": "sentence-too-long", "long-paragraph": "paragraph-too-long", "chained-sentence": "sentence-chains-too-much", "far-subject": "subject-far-from-verb", "may-word": "avoid-may", "hedge-word": "hedge-word", "redundant-link": "redundant-link", "bare-this": "bare-this",
              "nested-parentheses": "nested-parentheses", "spelled-duration": "spelled-out-duration", "missing-enforcer": "missing-enforcer",
              "unknown-enforcer": "unknown-enforcer", "judgment-mechanical": "judgment-is-mechanical", "duplicate-heading": "heading-collision", "near-duplicate-heading": "heading-collision",
              "trigger-unlisted": "trigger-table-mismatch", "trigger-unknown-check": "trigger-table-mismatch"}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True); ap.add_argument("--message-file", required=True)
    ap.add_argument("--repo"); ap.add_argument("--doc-in-repo"); ap.add_argument("--base")
    ap.add_argument("--decisions", action="append", default=[]); ap.add_argument("--proofs"); ap.add_argument("--tool-path", action="append", default=[]); ap.add_argument("--append-log")
    a = ap.parse_args(); bad = []
    text = lf(a.doc); dsha = sha_text(text); rc = recipe(text)
    need_keys = ("scripted passes", "judgment passes", "required on every edit", "required on a full review", "full review cadence", "notes not needed", "proofs on a full review")
    if rc and "full review cadence" not in rc and "full review share" in rc: rc["full review cadence"] = ""  # an older recipe still names the share; the default cadence applies
    if not rc or not all(k in rc for k in need_keys):
        print("REFUSED: the doc's push gate recipe (recipe-push-gate) is missing or incomplete"); return 1
    scripted, judgment = names(rc["scripted passes"]), names(rc["judgment passes"])
    known = {n.lower(): n for n in scripted + judgment}
    checks = edit_checks(text)
    skill = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "SKILL.md")
    stext = lf(skill) if os.path.exists(skill) else ""  # a doc bound to edit-skill names edit checks that live in edit-skill
    for k, v in edit_checks(stext).items(): checks.setdefault(k, v)
    for k, (n, _) in checks.items(): known.setdefault(k, n)  # every real edit check, read from the doc's own check entries, so the list can't drift from the recipe
    labels = {l.lower() for l in re.findall(r"\*\*([^*]+?):?\*\*", text + chr(10) + stext)}
    for n in scripted + judgment:
        if n.lower() not in labels: bad.append("recipe names '%s', which is not a pass or rule in the doc" % n)
    every, full = names(rc["required on every edit"]), names(rc["required on a full review"]); exempt = set(names(rc["notes not needed"]))
    for k in rc:
        if re.search(r"accepted|baseline|legacy", k): print("REFUSED: the recipe has a '%s' key; a baseline of accepted findings is not allowed" % k); return 1
    cadence = rc.get("full review cadence", "")
    m = re.search(r"([\d.]+)\s*day", cadence); days = float(m.group(1)) if m else None  # no day in the cadence line: no day trigger
    m = re.search(r"([\d.]+)\s*%", cadence); share = float(m.group(1)) if m else None  # "N% changed lines"
    if share is None and not cadence.strip() and "full review share" in rc:  # an older recipe names the share instead
        m = re.search(r"[\d.]+", rc["full review share"]); share = float(m.group(0)) if m else None
    m = re.search(r"(\d+)\s*commit", cadence)
    commits = int(m.group(1)) if m else (None if share is not None else 10)  # a percentage with no commit count: no commit trigger
    # base text and tier
    base_text = lf(a.base) if a.base else None; tier, why = "full review", "the doc has no earlier Full review commit"
    if a.repo:
        code, head = git(a.repo, "show", "HEAD:" + a.doc_in_repo)
        if code == 0 and base_text is None: base_text = head.replace("\r\n", "\n")
        code, last = git(a.repo, "log", "-1", "--format=%H", "--grep=^Full review:", "--", a.doc_in_repo)
        if code == 0 and last:
            _, old = git(a.repo, "show", "%s:%s" % (last, a.doc_in_repo))
            churn, total = changed_lines(old, text); pct = 100.0 * churn / max(1, total)
            _, n = git(a.repo, "rev-list", "--count", last + "..HEAD", "--", a.doc_in_repo)
            _, when = git(a.repo, "show", "-s", "--format=%ct", last)
            n = int(n.strip() or 0); age = (datetime.datetime.now().timestamp() - int(when.strip())) / 86400.0
            due = (share is not None and pct > share) or (commits is not None and n >= commits) or (days is not None and age >= days)
            tier, why = ("full review" if due else "edit"), "%.1f%% of the lines changed since %s (%d added or deleted of %d lines)%s" % (
                pct, last[:7], churn, total, "" if share is not None else "; %d commits changed the doc, %.1f days ago" % (n, age))
    if base_text is None: base_text = ""
    need = full if tier == "full review" else every
    msg = open(a.message_file, encoding="utf-8").read().replace("\r\n", "\n")
    if tier == "full review" and not msg.startswith("Full review:"): bad.append("a full review commit message must start with 'Full review:' (%s)" % why)
    lines = [l for l in msg.split("\n") if l.startswith(("Edit checks:", "Edit passes:"))]; named = []  # "Edit passes:" is the older label
    if len(lines) != 1: bad.append("the message needs exactly one 'Edit checks:' line, found %d" % len(lines))
    else:
        for tok in [t.strip().rstrip(".") for t in re.split(r"[,;]", lines[0].split(":", 1)[1]) if t.strip()]:
            if tok.lower() in known: named.append(known[tok.lower()])
            else: bad.append("'%s' is not a pass name in the recipe" % tok[:60])
    for n in need:
        if n not in named: bad.append("the %s tier needs '%s' in the Edit checks line" % (tier, n))
    pdir = a.proofs or os.path.join(os.path.dirname(os.path.abspath(a.doc)), ".passes")
    tools = {os.path.basename(p): sha(open(p, "rb").read()) for p in a.tool_path}
    P = {}
    def load(f):
        p = os.path.join(pdir, f)
        if not os.path.exists(p): bad.append("no proof file %s" % f); return None
        d = json.load(open(p, encoding="utf-8"))
        if d.get("doc_sha256") != dsha: bad.append("%s is for other text (its hash %s, the doc's %s)" % (f, str(d.get("doc_sha256"))[:8], dsha[:8])); return None
        try: datetime.datetime.fromisoformat(d.get("ran_at", ""))
        except Exception: bad.append("%s has no valid run time" % f)
        return d
    for n in scripted:
        p = load(slug(n) + ".json"); P[n] = p
        if not p: continue
        if p.get("failed") or p.get("exit_code") not in (0, None): bad.append("the run behind '%s' failed" % n)
        if not p.get("tool_sha256"): bad.append("the proof for '%s' has no tool hash" % n)
        elif p.get("tool") in tools and tools[p["tool"]] != p["tool_sha256"]: bad.append("the proof for '%s' was made by another version of %s" % (n, p["tool"]))
        elif tools and p.get("tool") not in tools: bad.append("no --tool-path given for %s, so its hash can't be checked" % p.get("tool"))
        if p.get("pass") != n: bad.append("the proof file for '%s' is for '%s'" % (n, p.get("pass")))
        if n == "Scripted check":
            if p.get("findings") != 0: bad.append("check.py gave %s findings, not 0" % p.get("findings"))
            if p.get("findings_line") != 0: bad.append("check.py did not end with '0 findings not suppressed'")
            if any(f for f in (os.listdir(pdir) if os.path.isdir(pdir) else []) if re.search(r"baseline|accepted", f, re.I)): bad.append("a baseline file is in the proof folder; a baseline is not accepted")
    # notes files
    secs = [s["key"] for s in sections(text)]; scope = secs if tier == "full review" else touched(text, base_text)
    N = {}
    for n in named:
        if n in scripted or n in exempt: continue
        if n not in judgment and not is_judgment(checks.get(n.lower(), (n, ""))[1]): continue  # a check with no judgment part writes no notes file
        d = load(slug(n) + ".notes.json"); N[n] = d
        if not d: continue
        miss = [k for k in scope if k not in d.get("entries", {})]
        if miss: bad.append("the notes of '%s' leave %d sections in scope without an entry, first: %s" % (n, len(miss), miss[:3]))
        for k, e in d.get("entries", {}).items():
            if e.get("result") not in ("changed", "checked, nothing found") or len(str(e.get("note", ""))) < 10: bad.append("the notes of '%s' have a bad entry for %s" % (n, k)); break
    HF = None
    if a.decisions:
        hr = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "hand-fix-check.py"), "check", *sum([["--log", x] for x in a.decisions], []), "--proofs", pdir], capture_output=True, text=True, encoding="utf-8", errors="replace")
        for l in hr.stdout.splitlines():
            if l.startswith("BLOCKED:"): bad.append("hand fix log: " + l[8:].strip())
            elif l.startswith("{"):
                try: HF = json.loads(l)
                except Exception: pass
    DT = FR = None
    if tier == "full review":
        DT = load("defect-test.json")
        if DT:
            if not DT.get("ok") or DT.get("hard_misses"): bad.append("the planted-defect check has %s misses" % DT.get("hard_misses"))
            hs = DT.get("hand_fix_selftest")
            if not hs or hs.get("missed") or hs.get("false_positives"): bad.append("the planted-defect check has no clean hand fix gate selftest (got %s)" % hs)
            for n in full:
                if DT["per_pass"].get(n, {}).get("planted", 0) < 2: bad.append("the planted-defect check planted fewer than 2 defects for '%s'" % n)
    if bad:
        for b in bad: print("REFUSED:", b)
        print("tier: %s (%s)" % (tier, why)); return 1
    print("GATE OK: tier %s (%s); passes named: %s" % (tier, why, ", ".join(named)))
    if a.append_log: append_log(a, text, base_text, tier, P, N, DT, FR, dsha, HF)
    return 0

def append_log(a, text, base_text, tier, P, N, DT, FR, dsha, HF):
    chk = P.get("Scripted check") or {}; supp_now = {}; supp_base = {}
    for t, d in ((text, supp_now), (base_text, supp_base)):
        for m in re.finditer(r"<!--\s*check:\s*allow\s+([a-z\-]+)\s*:", t): d[m.group(1)] = d.get(m.group(1), 0) + 1
    prev = []
    if os.path.exists(a.append_log):
        for l in open(a.append_log, encoding="utf-8"):
            try: prev.append(json.loads(l))
            except Exception: pass
    cur_hashes = {hashlib.sha1(l.strip().encode("utf-8")).hexdigest()[:12] for l in text.split("\n")}
    last_hashes = {}
    for d in prev:
        if d.get("kind") == "commit" and d.get("fixed_hashes"): last_hashes[d["check"]] = d["fixed_hashes"]; 
    date = datetime.datetime.now().astimezone().date().isoformat()
    ids = set(chk.get("pre_fix_by_check", {})) | set(supp_now) | set(chk.get("suppressions", {}))
    if DT: ids |= {TYPE_TO_ID[t] for t in DT.get("per_type", {}) if t in TYPE_TO_ID}
    out = []
    for cid in sorted(ids):
        found = chk.get("pre_fix_by_check", {}).get(cid, 0); new_supp = max(0, supp_now.get(cid, 0) - supp_base.get(cid, 0))
        fixed = max(0, found - new_supp); reverted = sum(1 for h in last_hashes.get(cid, []) if h in cur_hashes)
        pl = [v for t, v in (DT or {}).get("per_type", {}).items() if TYPE_TO_ID.get(t) == cid]
        line = {"schema": 1, "kind": "commit", "doc_sha256": dsha, "date": date, "tier": tier, "check": cid, "findings": found, "fixed": fixed, "suppressed": new_supp,
                "suppressions_in_doc": supp_now.get(cid, 0), "false_positives": new_supp, "reverted_previous_fixes": reverted,
                "planted": sum(v["planted"] for v in pl), "caught": sum(v["caught"] for v in pl), "missed": sum(v["planted"] - v["caught"] for v in pl),
                "fixed_hashes": chk.get("pre_fix_line_hashes", {}).get(cid, [])[:fixed]}
        out.append(line)
    if HF is not None:
        out.append({"schema": 1, "kind": "hand-fixes", "doc_sha256": dsha, "date": date, "tier": tier, "check": "hand-fix-check", "hand_fixes": HF.get("hand_fixes", 0),
                    "by_kind": HF.get("by_kind", {}), "repeated_kinds": HF.get("repeated_kinds", {}), "blocked": HF.get("blocked", 0)})
    for pn, d in N.items():
        ent = d["entries"].values(); ch = sum(1 for e in ent if e["result"] == "changed")
        pp = (DT or {}).get("per_pass", {}).get(pn, {}); fr = [r for r in (FR or {}).get("results", []) if r["pass"] == pn]
        ver = {v: sum(1 for r in fr if r.get("fix_verdict", {}).get("verdict") == v) for v in ("better", "same", "worse")}
        n_calls = max(1, (FR or {}).get("calls", 0)); share = len(fr) / max(1, len((FR or {}).get("results", []))) if FR else 0
        out.append({"schema": 1, "kind": "commit", "doc_sha256": dsha, "date": date, "tier": tier, "check": "judgment:" + pn, "findings": ch, "fixed": ch, "suppressed": 0,
                    "suppressions_in_doc": 0, "false_positives": 0, "reverted_previous_fixes": 0, "planted": pp.get("planted", 0), "caught": pp.get("caught", 0),
                    "missed": pp.get("planted", 0) - pp.get("caught", 0), "fix_verdicts": ver, "sections_covered": len(d["entries"]),
                    "model_tokens_in": round((FR or {}).get("tokens_in", 0) * share), "model_tokens_out": round((FR or {}).get("tokens_out", 0) * share),
                    "model_usd": round((FR or {}).get("est_cost_usd", 0) * share, 4)})
    with open(a.append_log, "a", encoding="utf-8", newline="\n") as f:
        for l in out: f.write(json.dumps(l, sort_keys=True) + "\n")
    print("review log: appended %d lines to %s" % (len(out), a.append_log))

if __name__ == "__main__": sys.exit(main())
