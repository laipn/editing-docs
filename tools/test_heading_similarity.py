import importlib.util, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from passlib import sections

def load(name, path):
    sp = importlib.util.spec_from_file_location(name, os.path.join(HERE, path))
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m

PA = load("pass_assist", "pass-assist.py")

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


class CrossDupe(unittest.TestCase):
    def test_reworded_copy_in_another_section_is_flagged(self):
        text = "\n".join([
            "# Doc", "",
            "## First", "",
            "The agent reads the source file and writes a short summary of every section it finds.",
            "",
            "## Second", "",
            "The agent reads the source file and writes a short summary of every section it finds.",
        ])
        secs = sections(text)
        hits = {r["line"] for r in PA.f_cross_dupe(PA.prose_lines(text), secs)}
        self.assertTrue({5, 9} <= hits)

    def test_same_section_restate_is_left_to_necessity(self):
        text = "\n".join([
            "# Doc", "",
            "## Only", "",
            "The agent reads the source file and writes a short summary of every section it finds.",
            "The agent reads the source file and writes a short summary of every section it finds.",
        ])
        secs = sections(text)
        self.assertEqual(PA.f_cross_dupe(PA.prose_lines(text), secs), [])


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
