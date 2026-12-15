import io, os, sys, tempfile, unittest
from contextlib import redirect_stdout
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import check

def run_check(text, name="DOC.md"):
    d = tempfile.mkdtemp()
    p = os.path.join(d, name)
    open(p, "w", encoding="utf-8").write(text)
    out = io.StringIO()
    with redirect_stdout(out):
        code = check.main([p, "--skill", os.path.join(REPO, "SKILL.md")])
    return code, out.getvalue()

SKILL = open(os.path.join(REPO, "SKILL.md"), encoding="utf-8").read()

class RepoDocs(unittest.TestCase):
    def test_repo_docs_are_clean(self):
        for doc in ("SKILL.md", "README.md", "AGENTS.md", "triggers.md"):
            out = io.StringIO()
            with redirect_stdout(out):
                code = check.main([os.path.join(REPO, doc), "--root", REPO])
            self.assertEqual(code, 0, doc + ": " + out.getvalue())

class Plants(unittest.TestCase):
    def plant(self, old, new, finding):
        self.assertIn(old, SKILL)
        code, out = run_check(SKILL.replace(old, new, 1), "SKILL.md")
        self.assertEqual(code, 1, out)
        self.assertIn(finding, out)

    def test_hedge_word(self):
        self.plant("Every rule and pass flags each issue it finds.", "Every rule and pass basically flags each issue it finds.", "finding: hedge word")

    def test_may(self):
        self.plant("Every rule and pass flags each issue it finds.", "Every rule and pass may flag each issue it finds.", "finding: may used")

    def test_missing_trigger(self):
        self.plant("Enforced by: judgment (Model guidance). Runs when: every-edit.", "Enforced by: judgment (Model guidance).", "finding: missing trigger")

    def test_unknown_trigger(self):
        self.plant("Enforced by: judgment (Model guidance). Runs when: every-edit.", "Enforced by: judgment (Model guidance). Runs when: on-tuesday.", "finding: unknown trigger")

    def test_index_drift(self):
        self.plant("[Model guidance](#model-guidance), ", "", "finding: trigger index drift")

    def test_unknown_enforcer(self):
        self.plant("Enforced by: judgment (Model guidance).", "Enforced by: check.py no-such-check.", "finding: unknown enforcer")

    def test_bad_link(self):
        self.plant("(see [Reader pass](#reader-pass))", "(see [Reader pass](#no-such-anchor))", "finding: bad link")

    def test_heading_collision(self):
        code, out = run_check("# Doc\n\n### Timing\n\nText here.\n\n### Timings\n\nMore text.\n")
        self.assertIn("finding: heading collision", out)

    def test_suppression_with_reason(self):
        code, out = run_check("# Doc\n\nThe step is basically done. <!-- check: allow hedge-word: quoted from a source -->\n")
        self.assertEqual(code, 0, out)

    def test_suppression_without_reason(self):
        code, out = run_check("# Doc\n\nThe step is done. <!-- check: allow hedge-word -->\n")
        self.assertIn("finding: bad suppression", out)

if __name__ == "__main__":
    unittest.main()
