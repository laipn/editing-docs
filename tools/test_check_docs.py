import os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CHECK = os.path.join(HERE, "check-docs.py")

CLEAN = """# Doc

## Sentence rules

The agent reads the source file and writes a short summary of every section it finds.
"""

MANY = """# Doc

## Packed notes

First unlabeled paragraph of this section.

Second unlabeled paragraph of this section.

Third unlabeled paragraph of this section.

Fourth unlabeled paragraph of this section.

Fifth unlabeled paragraph of this section.

Sixth unlabeled paragraph of this section.
"""

SUGGEST = """# Doc

## Rules

The agent reads the source file and writes a short summary of every section it finds.
"""

LONG = """# Doc

## Sentence rules

This paragraph is deliberately long so the checker flags it. One. Two. Three. Four. Five. Six. Seven.
"""


def run_check(text, name="DOC.md"):
    d = tempfile.mkdtemp()
    p = os.path.join(d, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    r = subprocess.run([sys.executable, CHECK, p], capture_output=True, text=True, encoding="utf-8")
    return r.returncode, r.stdout + r.stderr


class CheckDocs(unittest.TestCase):
    def test_clean_doc_exits_zero(self):
        code, out = run_check(CLEAN)
        self.assertEqual(code, 0, out)
        self.assertIn("bad 0", out)

    def test_many_fails(self):
        code, out = run_check(MANY)
        self.assertEqual(code, 1, out)
        self.assertIn("MANY ", out)
        self.assertNotIn("bad 0", out)

    def test_suggest_fails(self):
        code, out = run_check(SUGGEST)
        self.assertEqual(code, 1, out)
        self.assertIn("SUGGEST ", out)
        self.assertIn("generic heading", out)

    def test_long_still_fails(self):
        code, out = run_check(LONG)
        self.assertEqual(code, 1, out)
        self.assertIn("LONG ", out)

    def test_many_suppressed_with_reason_passes(self):
        text = MANY.replace("## Packed notes\n", "## Packed notes\n\n<!-- check: allow many: six short notes stay unlabeled so the list of cases stays scannable -->\n", 1)
        code, out = run_check(text)
        self.assertEqual(code, 0, out)
        self.assertIn("suppressed: many in Packed notes:", out)
        self.assertNotIn("MANY ", out)

    def test_suggest_suppressed_with_reason_passes(self):
        text = SUGGEST.replace("## Rules\n", "## Rules\n\n<!-- check: allow suggest: this heading is the domain doc's own name for its rule list -->\n", 1)
        code, out = run_check(text)
        self.assertEqual(code, 0, out)
        self.assertIn("suppressed: suggest in Rules:", out)
        self.assertNotIn("SUGGEST ", out)

    def test_suppression_without_reason_fails(self):
        text = MANY.replace("## Packed notes\n", "## Packed notes\n\n<!-- check: allow many -->\n", 1)
        code, out = run_check(text)
        self.assertEqual(code, 1, out)
        self.assertIn("finding: bad suppression", out)
        self.assertIn("MANY ", out)

    def test_check_py_suppression_is_ignored(self):
        text = CLEAN.replace("## Sentence rules\n", "## Sentence rules\n\n<!-- check: allow hedge-word: this sentence quotes a hedge the owner asked to keep -->\n", 1)
        code, out = run_check(text)
        self.assertEqual(code, 0, out)
        self.assertNotIn("bad suppression", out)
        self.assertIn("bad 0", out)


if __name__ == "__main__":
    unittest.main()
