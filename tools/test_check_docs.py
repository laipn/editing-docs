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

## Sentence rules

The agent reads the source file and writes a short summary of every section it finds.

## Sentence rules

The agent reads the source file again and writes a second summary of every section it finds.
"""

GENERIC = """# Doc

## Rules

The agent reads the source file and writes a short summary of every section it finds.

## Timing

The agent records when each step starts and when it ends.
"""

SIMILAR = """# Doc

## Timing

The agent records when each step starts and when it ends.

## Timing correction

The agent corrects a recorded time when the clock jumps.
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
        self.assertIn("duplicate heading", out)

    def test_generic_heading_does_not_fail(self):
        code, out = run_check(GENERIC)
        self.assertEqual(code, 0, out)
        self.assertNotIn("generic heading", out)
        self.assertNotIn("SUGGEST ", out)
        self.assertIn("bad 0", out)

    def test_similar_heading_does_not_fail(self):
        code, out = run_check(SIMILAR)
        self.assertEqual(code, 0, out)
        self.assertNotIn("similar heading", out)
        self.assertNotIn("SUGGEST ", out)
        self.assertIn("bad 0", out)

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
        text = SUGGEST.replace("## Sentence rules\n\nThe agent reads the source file again", "## Sentence rules\n\n<!-- check: allow suggest: the second Sentence rules heading is a fixture for the duplicate-heading test -->\n\nThe agent reads the source file again", 1)
        code, out = run_check(text)
        self.assertEqual(code, 0, out)
        self.assertIn("suppressed: suggest in Sentence rules:", out)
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

    def test_many_ignores_details_recipe_diagram_and_comments(self):
        text = """# Doc

## Packed notes

First unlabeled paragraph of this section.

Second unlabeled paragraph of this section.

Third unlabeled paragraph of this section.

Fourth unlabeled paragraph of this section.

Fifth unlabeled paragraph of this section.

<!-- a layout comment that used to count as a paragraph -->

<details open><summary>Diagram</summary>

```mermaid
flowchart TD
  a --> b
```

Unlabeled prose inside the diagram block.

</details>

<details>
<summary>Recipe</summary>

Unlabeled prose inside the recipe block.

Another unlabeled recipe paragraph.

</details>
"""
        code, out = run_check(text)
        self.assertEqual(code, 0, out)
        self.assertNotIn("MANY ", out)
        self.assertIn("bad 0", out)

    def test_many_still_counts_unlabeled_prose_outside_blocks(self):
        text = """# Doc

## Packed notes

First unlabeled paragraph of this section.

Second unlabeled paragraph of this section.

Third unlabeled paragraph of this section.

Fourth unlabeled paragraph of this section.

Fifth unlabeled paragraph of this section.

Notes:

Policies:

<details>
<summary>Recipe</summary>

This recipe paragraph must not hide the sixth unlabeled paragraph.

</details>
"""
        code, out = run_check(text)
        self.assertEqual(code, 1, out)
        self.assertIn("MANY ", out)
        self.assertIn("Packed notes 7", out)

    def test_many_ignores_indented_recipe_under_a_step(self):
        text = """# Doc

## Packed notes

First unlabeled paragraph of this section.

Second unlabeled paragraph of this section.

Third unlabeled paragraph of this section.

Fourth unlabeled paragraph of this section.

Fifth unlabeled paragraph of this section.

1. Do the step.

   <details>
   <summary>Recipe</summary>

   Unlabeled prose inside the indented recipe.

   Another unlabeled recipe paragraph.

   </details>
"""
        code, out = run_check(text)
        self.assertEqual(code, 0, out)
        self.assertNotIn("MANY ", out)
        self.assertIn("bad 0", out)

    def test_many_keeps_bold_label_exclusion(self):
        text = """# Doc

## Packed notes

First unlabeled paragraph of this section.

Second unlabeled paragraph of this section.

Third unlabeled paragraph of this section.

Fourth unlabeled paragraph of this section.

Fifth unlabeled paragraph of this section.

**Notes:** this labeled paragraph stays excluded from the unlabeled count.
"""
        code, out = run_check(text)
        self.assertEqual(code, 0, out)
        self.assertNotIn("MANY ", out)
        self.assertIn("bad 0", out)


if __name__ == "__main__":
    unittest.main()
