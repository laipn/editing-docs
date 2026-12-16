"""Tests for the check names push-gate.py accepts on the "Edit checks:" line."""
import importlib.util, json, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from passlib import sha_text, lf

spec = importlib.util.spec_from_file_location("push_gate", os.path.join(HERE, "push-gate.py"))
pg = importlib.util.module_from_spec(spec); spec.loader.exec_module(pg)

SKILL = lf(os.path.join(REPO, "SKILL.md"))
BASE = ["Scripted check", "Reader check", "Direct prose check", "Redundancy check", "Pronoun check", "Subject-first check", "Define every term", "Headings check", "Consistency check", "Merge-first check"]

def tool_sha(name):
    import hashlib
    return hashlib.sha256(open(os.path.join(HERE, name), "rb").read()).hexdigest()

class Names(unittest.TestCase):
    def test_every_edit_check_of_the_skill_is_found(self):
        found = {v[0] for v in pg.edit_checks(SKILL).values()}
        for n in ["Planted-defect check", 'Avoid "may"', "Enforcer check", "Push gate", "Full review", "Criteria changes count as changes",
                  "Length limits check", "Sentence case check", "Exceptions per sentence", "Suppressing a finding", "Missed check"]:
            self.assertIn(n, found)
        for n in ["Recipe", "Domain doc", "Binding line", "Proof files"]:
            self.assertNotIn(n, found)

    def test_judgment_part(self):
        c = pg.edit_checks(SKILL)
        self.assertTrue(pg.is_judgment(c["reader check"][1]))
        self.assertFalse(pg.is_judgment(c["planted-defect check"][1]))
        self.assertFalse(pg.is_judgment(c['avoid "may"'][1]))

class Gate(unittest.TestCase):
    """Runs the gate on the repository's SKILL.md in a fresh clone, with proof files written for that text."""
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp(prefix="push-gate-test-")
        cls.repo = os.path.join(cls.d, "repo")
        subprocess.run(["git", "clone", "-q", REPO, cls.repo], check=True, capture_output=True)
        subprocess.run(["git", "-C", cls.repo, "checkout", "-q", "HEAD"], check=True, capture_output=True)
        for f in ("push-gate.py", "passlib.py"): shutil.copy(os.path.join(HERE, f), os.path.join(cls.repo, "tools", f))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)

    def gate(self, named, doc_text=None, notes=()):
        repo = self.repo
        doc = os.path.join(repo, "SKILL.md")
        if doc_text is None: doc_text = lf(os.path.join(REPO, "SKILL.md"))
        open(doc, "w", encoding="utf-8", newline="\n").write(doc_text)
        h = sha_text(doc_text)
        pdir = os.path.join(repo, ".passes"); shutil.rmtree(pdir, ignore_errors=True); os.makedirs(pdir)
        now = "2026-12-15T00:00:00-08:00"
        json.dump({"pass": "Scripted check", "doc_sha256": h, "tool": "check.py", "tool_sha256": tool_sha("check.py"), "exit_code": 0,
                   "findings": 0, "findings_line": 0, "ran_at": now}, open(os.path.join(pdir, "scripted-check.json"), "w"))
        keys = [s["key"] for s in __import__("passlib").sections(doc_text)]
        for n in sorted(set(list(notes) + [x for x in named if x != "Sample check"])):
            json.dump({"pass": n, "doc_sha256": h, "scope": "touched", "ran_at": now,
                       "entries": {k: {"result": "checked, nothing found", "note": "test entry, nothing found"} for k in keys}},
                      open(os.path.join(pdir, pg.slug(n) + ".notes.json"), "w"))
        msg = os.path.join(self.d, "msg.txt")
        open(msg, "w", encoding="utf-8").write("Full review: test\n\nEdit checks: " + ", ".join(named) + "\n")
        json.dump({"doc_sha256": h, "ok": True, "hard_misses": 0, "hand_fix_selftest": {"planted": 2, "caught": 2, "missed": 0, "false_positives": 0},
                   "per_pass": {n: {"planted": 2, "caught": 2} for n in ["Scripted check", "Reader check", "Direct prose check", "Pronoun check", "Subject-first check",
                                                                        "Redundancy check", "Define every term", "Headings check", "Consistency check", "Merge-first check"]},
                   "ran_at": now}, open(os.path.join(pdir, "defect-test.json"), "w"))
        r = subprocess.run([sys.executable, os.path.join(repo, "tools", "push-gate.py"), "--doc", doc, "--message-file", msg, "--repo", repo,
                            "--doc-in-repo", "SKILL.md", "--base", os.path.join(REPO, "SKILL.md"), "--tool-path", os.path.join(HERE, "check.py")],
                           capture_output=True, text=True, encoding="utf-8")
        return r.returncode, r.stdout

    def test_base_line_passes(self):
        code, out = self.gate(BASE)
        self.assertEqual(code, 0, out)

    def test_every_real_edit_check_is_accepted(self):
        for n in sorted(v[0] for v in pg.edit_checks(SKILL).values()):
            code, out = self.gate(BASE + [n])
            self.assertNotIn("is not a pass name", out, n)
            self.assertEqual(code, 0, n + ": " + out)

    def test_planted_defect_check_is_accepted(self):
        code, out = self.gate(BASE + ["Planted-defect check"])
        self.assertEqual(code, 0, out)
        self.assertIn("Planted-defect check", out)

    def test_other_text_is_refused(self):
        for n in ["Recipe", "Trigger", "Planted defect", "ran the checks"]:
            code, out = self.gate(BASE + [n])
            self.assertEqual(code, 1, out)
            self.assertIn("is not a pass name", out)

    def test_new_judgment_check_outside_the_recipe_needs_notes(self):
        extra = '- <a id="sample-check"></a>**Sample check:** A sample. Enforced by: judgment (Sample check). Runs when: every-edit.\n'
        text = SKILL.replace("## Glossary\n", extra + "\n## Glossary\n", 1)
        self.assertNotEqual(text, SKILL)
        code, out = self.gate(BASE + ["Sample check"], doc_text=text)
        self.assertEqual(code, 1, out)
        self.assertIn("no proof file sample-check.notes.json", out)
        code, out = self.gate(BASE + ["Sample check"], doc_text=text, notes=["Sample check"])
        self.assertEqual(code, 0, out)

class Cadence(unittest.TestCase):
    """The tier the gate picks from the cadence line: a percentage of changed lines, or the older day and commit counts."""
    EVERY = ["Scripted check", "Reader check", "Direct prose check"]

    def build(self, cadence, edits, age_days=3.0, full_review=True):
        d = tempfile.mkdtemp(prefix="push-gate-cadence-"); self.addCleanup(shutil.rmtree, d, True)
        repo = os.path.join(d, "repo"); os.makedirs(os.path.join(repo, "tools"))
        for f in ("push-gate.py", "passlib.py"): shutil.copy(os.path.join(HERE, f), os.path.join(repo, "tools", f))
        text = SKILL.replace("  - Full review cadence: 20% changed lines.", "  - Full review cadence: " + cadence, 1)
        self.assertIn("Full review cadence: " + cadence, text)
        doc = os.path.join(repo, "SKILL.md")
        def g(*a, env=None):
            e = dict(os.environ, **(env or {}))
            subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True, env=e)
        g("init", "-q"); g("config", "user.email", "t@example.com"); g("config", "user.name", "t")
        open(doc, "w", encoding="utf-8", newline="\n").write(text)
        g("add", "SKILL.md")
        old = "2000-01-01T00:00:00"
        import datetime
        when = (datetime.datetime.now() - datetime.timedelta(days=age_days)).isoformat(timespec="seconds")
        g("commit", "-q", "-m", ("Full review: base" if full_review else "base"), env={"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when})
        for i in range(edits):
            open(doc, "a", encoding="utf-8", newline="\n").write("\n<!-- edit %d -->\n" % i)
            g("commit", "-q", "-a", "-m", "edit %d" % i)
        return d, repo, doc

    def tier(self, cadence, edits=0, churn=0, age_days=3.0, full_review=True):
        """Runs the gate with an every-edit message that lacks the 'Full review:' prefix, so a full review tier is refused and named."""
        d, repo, doc = self.build(cadence, edits, age_days, full_review)
        text = open(doc, encoding="utf-8").read()
        if churn:
            text += "".join("Added line %d for the churn test.\n" % i for i in range(churn))
        open(doc, "w", encoding="utf-8", newline="\n").write(text)
        h = sha_text(text); pdir = os.path.join(repo, ".passes"); os.makedirs(pdir, exist_ok=True)
        now = "2026-12-16T00:00:00-08:00"
        json.dump({"pass": "Scripted check", "doc_sha256": h, "tool": "check.py", "tool_sha256": tool_sha("check.py"), "exit_code": 0,
                   "findings": 0, "findings_line": 0, "ran_at": now}, open(os.path.join(pdir, "scripted-check.json"), "w"))
        keys = [s["key"] for s in __import__("passlib").sections(text)]
        for n in ("Reader check", "Direct prose check"):
            json.dump({"pass": n, "doc_sha256": h, "scope": "touched", "ran_at": now,
                       "entries": {k: {"result": "checked, nothing found", "note": "test entry, nothing found"} for k in keys}},
                      open(os.path.join(pdir, pg.slug(n) + ".notes.json"), "w"))
        msg = os.path.join(d, "msg.txt")
        open(msg, "w", encoding="utf-8").write("Cadence test\n\nEdit checks: " + ", ".join(self.EVERY) + "\n")
        r = subprocess.run([sys.executable, os.path.join(repo, "tools", "push-gate.py"), "--doc", doc, "--message-file", msg, "--repo", repo,
                            "--doc-in-repo", "SKILL.md", "--tool-path", os.path.join(HERE, "check.py")], capture_output=True, text=True, encoding="utf-8")
        out = r.stdout + r.stderr
        tier = [l for l in out.splitlines() if l.startswith(("tier:", "GATE OK: tier"))]
        return ("full review" if tier and "full review" in tier[0] else "edit" if tier else "?"), out

    def test_percentage_small_change_is_an_edit_even_when_old(self):
        t, out = self.tier("20% changed lines.", edits=12, churn=2, age_days=30)
        self.assertEqual(t, "edit", out); self.assertIn("% of the lines changed", out)

    def test_percentage_large_change_is_a_full_review(self):
        n = len(SKILL.splitlines())
        t, out = self.tier("20% changed lines.", churn=n // 4)
        self.assertEqual(t, "full review", out); self.assertIn("must start with 'Full review:'", out)

    def test_percentage_counts_lines_changed_by_earlier_commits(self):
        n = len(SKILL.splitlines())
        t, out = self.tier("20% changed lines.", edits=0, churn=n // 4)
        self.assertEqual(t, "full review", out)

    def test_no_earlier_full_review_is_a_full_review(self):
        t, out = self.tier("20% changed lines.", full_review=False)
        self.assertEqual(t, "full review", out); self.assertIn("no earlier Full review commit", out)

    def test_old_day_and_commit_cadence_still_uses_days(self):
        t, out = self.tier("1 day or 10 commits.", churn=1, age_days=3)
        self.assertEqual(t, "full review", out)

    def test_old_commit_cadence_still_counts_commits(self):
        t, out = self.tier("1 day or 10 commits.", edits=10, churn=1, age_days=0.01)
        self.assertEqual(t, "full review", out)
        t, out = self.tier("1 day or 10 commits.", edits=2, churn=1, age_days=0.01)
        self.assertEqual(t, "edit", out)

    def test_changed_lines_matches_numstat(self):
        a = "one\ntwo\nthree\n"; b = "one\n2\nthree\nfour\n"
        self.assertEqual(pg.changed_lines(a, b), (3, 3))

if __name__ == "__main__":
    unittest.main()
