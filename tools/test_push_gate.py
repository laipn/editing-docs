"""Tests for the check names push-gate.py accepts on the "Edit checks:" line."""
import importlib.util, json, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from passlib import sha_text, lf

spec = importlib.util.spec_from_file_location("push_gate", os.path.join(HERE, "push-gate.py"))
pg = importlib.util.module_from_spec(spec); spec.loader.exec_module(pg)

SKILL = lf(os.path.join(REPO, "SKILL.md"))
BASE = ["Scripted check", "Similarity check", "Reader check", "Direct prose check", "Redundancy check", "Pronoun check", "Subject-first check", "Define every term", "Headings check", "Consistency check", "Merge-first check"]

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
        json.dump({"pass": "Similarity check", "doc_sha256": h, "tool": "sentence-similarity.py", "tool_sha256": tool_sha("sentence-similarity.py"),
                   "exit_code": 0, "meaning_score": True, "clusters": 0, "ran_at": now}, open(os.path.join(pdir, "similarity-check.json"), "w"))
        keys = [s["key"] for s in __import__("passlib").sections(doc_text)]
        for n in sorted(set(list(notes) + [x for x in named if x != "Sample check"])):
            json.dump({"pass": n, "doc_sha256": h, "scope": "touched", "ran_at": now,
                       "entries": {k: {"result": "checked, nothing found", "note": "test entry, nothing found"} for k in keys}},
                      open(os.path.join(pdir, pg.slug(n) + ".notes.json"), "w"))
        msg = os.path.join(self.d, "msg.txt")
        open(msg, "w", encoding="utf-8").write("Full review: test\n\nEdit checks: " + ", ".join(named) + "\n")
        json.dump({"doc_sha256": h, "ok": True, "hard_misses": 0, "hand_fix_selftest": {"planted": 2, "caught": 2, "missed": 0, "false_positives": 0},
                   "per_pass": {n: {"planted": 2, "caught": 2} for n in ["Scripted check", "Similarity check", "Reader check", "Direct prose check", "Pronoun check", "Subject-first check",
                                                                        "Redundancy check", "Define every term", "Headings check", "Consistency check", "Merge-first check"]},
                   "ran_at": now}, open(os.path.join(pdir, "defect-test.json"), "w"))
        r = subprocess.run([sys.executable, os.path.join(repo, "tools", "push-gate.py"), "--doc", doc, "--message-file", msg, "--repo", repo,
                            "--doc-in-repo", "SKILL.md", "--base", os.path.join(REPO, "SKILL.md"), "--tool-path", os.path.join(HERE, "check.py"),
                            "--tool-path", os.path.join(HERE, "sentence-similarity.py")], capture_output=True, text=True, encoding="utf-8")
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

if __name__ == "__main__":
    unittest.main()
