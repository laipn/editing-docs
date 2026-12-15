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
        self.plant("Every edit check flags each issue it finds.", "Every edit check basically flags each issue it finds.", "finding: hedge word")

    def test_may(self):
        self.plant("Every edit check flags each issue it finds.", "Every edit check may flag each issue it finds.", "finding: may used")

    def test_trigger_table_unlisted_check(self):
        # direction 1: a check that no row of the Triggers table names
        self.plant("[Reader check](#reader-check), ", "", "finding: trigger table mismatch")

    def test_trigger_table_unknown_check(self):
        # direction 2: a row that names something that is not an edit check
        self.plant("[Reader check](#reader-check), ", "[Reader check](#reader-check), [No such check](#no-such-check), ", "finding: trigger table mismatch")

    def test_no_runs_when_lines(self):
        self.assertNotRegex(SKILL, "Runs when: [a-z]")

    def test_unknown_enforcer(self):
        self.plant("Enforced by: judgment (Reader check).", "Enforced by: check.py no-such-check.", "finding: unknown enforcer")

    def test_bad_link(self):
        self.plant("(see [Reader check](#reader-check))", "(see [Reader check](#no-such-anchor))", "finding: bad link")

    def test_heading_collision(self):
        code, out = run_check("# Doc\n\n### Timing\n\nText here.\n\n### Timings\n\nMore text.\n")
        self.assertIn("finding: heading collision", out)

    def test_suppression_with_reason(self):
        code, out = run_check("# Doc\n\nThe step is basically done. <!-- check: allow hedge-word: quoted from a source -->\n")
        self.assertEqual(code, 0, out)

    def test_suppression_without_reason(self):
        code, out = run_check("# Doc\n\nThe step is done. <!-- check: allow hedge-word -->\n")
        self.assertIn("finding: bad suppression", out)

class ProseLimits(unittest.TestCase):
    HEAD = "# Doc\n\n"

    def findings(self, body):
        code, out = run_check(self.HEAD + body)
        return out

    def test_long_paragraph(self):
        out = self.findings("- The editor opens the draft and checks the first clip. The editor then reads the captions on the draft. After that the editor saves the draft and closes it. The editor writes a note about the draft in the log. Finally the editor moves on to the next draft in the list.\n")
        self.assertIn("finding: paragraph too long", out)

    def test_short_paragraph_passes(self):
        out = self.findings("- The editor opens the draft. The editor saves the draft.\n")
        self.assertNotIn("finding: paragraph too long", out)

    def test_chained_sentence(self):
        out = self.findings("- The editor opens the draft, the editor checks the captions, the editor saves the draft, and the editor closes the draft.\n")
        self.assertIn("finding: sentence chains too much", out)

    def test_far_subject(self):
        out = self.findings("- The editor who opens the draft after the long export of the last build saves the captions.\n")
        self.assertIn("finding: subject far from verb", out)

    def test_long_sentence_outside_steps(self):
        words = " ".join(["the clip"] * 28)
        out = self.findings("The editor checks " + words + ".\n")
        self.assertIn("finding: sentence too long", out)

if __name__ == "__main__":
    unittest.main()


def _block_of(lines, anchor):
    """Return (start, end) of the Recipe <details> block holding the recipe anchor, and the entry lines."""
    i = next(k for k, l in enumerate(lines) if ('<a id="%s"></a>' % anchor) in l)
    s = i
    while not lines[s].strip().startswith('<details'): s -= 1
    e = i
    while lines[e].strip() != '</details>': e += 1
    return s, e


def _entry(lines, anchor):
    i = next(k for k, l in enumerate(lines) if ('<a id="%s"></a>' % anchor) in l and l.startswith('- <a id'))
    j = i + 1
    while j < len(lines) and not lines[j].startswith('- <a id') and lines[j].strip() != '</details>': j += 1
    return i, j


class RecipePlacement(unittest.TestCase):
    def findings(self, lines):
        code, out = run_check("\n".join(lines), "SKILL.md")
        return [l for l in out.splitlines() if 'recipe placement' in l]

    def test_current_doc_places_every_recipe(self):
        self.assertEqual(self.findings(SKILL.split("\n")), [])

    def move_to_group_end(self, anchor, group_heading):
        L = SKILL.split("\n")
        i, j = _entry(L, anchor)
        ent = L[i:j]; del L[i:j]
        # drop the emptied block
        s, e = _block_of(L, anchor) if any(('<a id="%s"></a>' % anchor) in l for l in L) else (None, None)
        for k in range(len(L) - 1, 0, -1):
            if L[k].strip() == '</details>' and L[k - 1].strip() == '' :
                pass
        g = next(k for k, l in enumerate(L) if l.strip() == group_heading)
        nxt = next((k for k in range(g + 1, len(L)) if L[k].startswith('## ')), len(L))
        end = max(k for k in range(g, nxt) if L[k].strip() == '</details>')
        start = max(k for k in range(g, end) if L[k].strip().startswith('<details'))
        L[end:end] = ent
        return L

    def test_single_use_recipe_back_in_group_end_block(self):
        L = SKILL.split("\n")
        i, j = _entry(L, 'recipe-subject-first')
        ent = L[i:j]
        s, e = _block_of(L, 'recipe-subject-first')
        del L[s:e + 1]
        # remove leftover blank lines
        L = self._tidy(L)
        g = L.index('## Prose')
        nxt = next(k for k in range(g + 1, len(L)) if L[k].startswith('## '))
        end = max(k for k in range(g, nxt) if L[k].strip() == '</details>')
        L[end:end] = ent
        f = self.findings(L)
        self.assertTrue(any('recipe-subject-first is linked by one check only' in x for x in f), f)

    def test_shared_recipe_moved_under_one_check(self):
        L = SKILL.split("\n")
        i, j = _entry(L, 'recipe-defect-catalog')
        ent = L[i:j]; del L[i:j]
        m = next(k for k, l in enumerate(L) if l.startswith('- <a id="missed-check">'))
        L[m + 1:m + 1] = ['', '<details>', '<summary>Recipe</summary>', ''] + ent + ['', '</details>', '']
        f = self.findings(L)
        self.assertTrue(any('recipe-defect-catalog is linked by 2 checks' in x for x in f), f)

    def test_setting_moved_under_one_check(self):
        L = SKILL.split("\n")
        i, j = _entry(L, 'recipe-capital-words')
        ent = L[i:j]; del L[i:j]
        m = next(k for k, l in enumerate(L) if l.startswith('- <a id="pronoun-check">'))
        L[m + 1:m + 1] = ['', '<details>', '<summary>Recipe</summary>', ''] + ent + ['', '</details>', '']
        f = self.findings(L)
        self.assertTrue(any('recipe-capital-words is a domain doc setting' in x for x in f), f)

    def test_single_use_recipe_under_another_check(self):
        L = SKILL.split("\n")
        i, j = _entry(L, 'recipe-hedge-words')
        ent = L[i:j]
        s, e = _block_of(L, 'recipe-hedge-words')
        del L[s:e + 1]
        L = self._tidy(L)
        m = next(k for k, l in enumerate(L) if l.startswith('- <a id="pronoun-check">'))
        L[m + 1:m + 1] = ['', '<details>', '<summary>Recipe</summary>', ''] + ent + ['', '</details>', '']
        f = self.findings(L)
        self.assertTrue(any('recipe-hedge-words is linked by one check only' in x for x in f), f)

    def test_doc_without_recipes_is_not_checked(self):
        self.assertEqual(self.findings(['# Doc', '', 'Some text here.']), [])

    @staticmethod
    def _tidy(L):
        out = []
        for k, l in enumerate(L):
            out.append(l)
        # collapse runs of 3+ blank lines and drop an empty details block
        res = []
        k = 0
        while k < len(out):
            if out[k].strip().startswith('<details') and k + 3 < len(out) and out[k + 1].strip() == '<summary>Recipe</summary>':
                q = k + 2
                while q < len(out) and not out[q].strip(): q += 1
                if q < len(out) and out[q].strip() == '</details>':
                    k = q + 1
                    continue
            res.append(out[k]); k += 1
        return res
