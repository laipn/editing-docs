import importlib.util, json, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from passlib import sections

def load(name, path):
    sp = importlib.util.spec_from_file_location(name, os.path.join(HERE, path))
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m

PA = load("pass_assist", "pass-assist.py")
SS = load("sentence_similarity", "sentence-similarity.py")

FILL = ["Rules for how a sentence reads: its length, its subject, its words and its names. A rule with a check names the finding the check gives.",
        "",
        "- Step section: a step section whose steps, Notes and Policies are read together before the section ends, and each finding is fixed.",
        "- A sentence names its subject before its verb, and the agent fixes a sentence that opens with a clause instead of its subject."]

class HeadingFit(unittest.TestCase):
    def fit(self, title):
        text = "\n".join(["# Doc", "", "## " + title, ""] + FILL + ["", "## Other", "", "Other text."])
        return [r["line"] for r in PA.f_heading_fit(sections(text))]

    def test_renamed_heading_matching_only_a_capitalized_label_is_flagged(self):
        self.assertIn(3, self.fit("Miscellaneous notes"))

    def test_heading_that_fits_is_not_flagged(self):
        self.assertNotIn(3, self.fit("Sentence rules"))

    def test_capitalized_name_in_code_span_counts_as_a_fit(self):
        text = "\n".join(["# Doc", "", "## Build VOD deliverable", "",
                          "The whole stream with every cut removed, as the new " + chr(96) + "Deliverable - Polished VOD" + chr(96) + " timeline, ready for the editor.",
                          "The editor checks the result and keeps it when the cuts are right and nothing else changed in the timeline."])
        self.assertEqual(PA.f_heading_fit(sections(text)), [])

FRONT = "\n".join(["---", "name: edit-skill",
    "description: Trigger every-edit, new-check, correction, hand-fix, full-review, before-push, missed-check, criteria-change and self-update. Load this skill when you edit a doc.",
    "triggers: [every-edit, new-check, correction, hand-fix, full-review, before-push]", "---", "", "# Edit skill", ""])

class FrontMatter(unittest.TestCase):
    def parse(self, text):
        d = tempfile.mkdtemp(); p = os.path.join(d, "DOC.md")
        open(p, "w", encoding="utf-8").write(text)
        return SS.parse_doc(p, "DOC.md")[0]

    def test_description_is_read_without_its_key(self):
        ss = self.parse(FRONT + "## Body\n\nSome body text that is long enough to count as a sentence here.\n")
        fm = [s for s in ss if s["line"] == 3]
        self.assertTrue(fm and fm[0]["text"].startswith("Trigger every-edit"))

    def test_triggers_list_is_left_out(self):
        ss = self.parse(FRONT + "## Body\n\nSome body text that is long enough to count as a sentence here.\n")
        self.assertFalse([s for s in ss if s["line"] == 4])

    def test_body_copy_of_description_is_a_candidate(self):
        d = tempfile.mkdtemp(); p = os.path.join(d, "DOC.md"); out = os.path.join(d, "sim.json")
        body = "## Body\n\nSome body text that is long enough to count as a sentence here.\n\n## More\n\n- description: Trigger every-edit, new-check, correction, hand-fix, full-review, before-push, missed-check, criteria-change and self-update.\n"
        open(p, "w", encoding="utf-8").write(FRONT + body)
        subprocess.run([sys.executable, os.path.join(HERE, "sentence-similarity.py"), p, "--no-semantic", "--json", out, "--md", os.path.join(d, "sim.md")], capture_output=True, text=True)
        data = json.load(open(out))
        pairs = data.get("pairs", [])
        S = data.get("sentences", [])
        def ln(x):
            return S[x]["line"] if isinstance(x, int) else x["line"]
        lines = {tuple(sorted((ln(q["a"]), ln(q["b"])))) for q in pairs}
        copy_line = (FRONT + body).split("\n").index("- description: Trigger every-edit, new-check, correction, hand-fix, full-review, before-push, missed-check, criteria-change and self-update.") + 1
        self.assertIn((3, copy_line), lines)


class MoreMisses(unittest.TestCase):
    def test_heading_truncated_after_final_s_collides(self):
        text = "# Doc\n\n## Edit process\n\nThe editor reads this part.\n\n## Edit proces\n\nThe editor reads this part after the build ends.\n"
        secs = sections(text)
        self.assertEqual(sorted(r["line"] for r in PA.f_heading_collision(text, secs)), [3, 7])

    def test_unrelated_headings_do_not_collide(self):
        text = "# Doc\n\n## Edit process\n\nText.\n\n## Review checks\n\nText.\n"
        self.assertEqual(PA.f_heading_collision(text, sections(text)), [])

    def test_short_sentence_copied_with_changed_number_is_flagged(self):
        text = "# Doc\n\n## Repeats\n\n- The report lists each kind with 3 or more.\n- The report lists each kind with 10 or more.\n"
        self.assertEqual(sorted({r["line"] for r in PA.f_consistency(PA.prose_lines(text))}), [5, 6])

if __name__ == "__main__":
    unittest.main()
