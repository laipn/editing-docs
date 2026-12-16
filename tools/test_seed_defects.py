import json, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
SEED = os.path.join(HERE, "seed-defects.py")

def doc(sections):
    out = ["# Plain doc", ""]
    for title, lines in sections:
        out += ["## " + title, ""] + lines + [""]
    return "\n".join(out)

PROSE = doc([
    ("Getting started", ["The agent reads the source file and writes a short summary of every section it finds.",
                       "Each summary names the section and counts the words in it before the next section starts."]),
    ("Writing notes", ["- The agent writes each note beside the paragraph that it describes, and keeps the note under two lines.",
                      "- A note that repeats the paragraph is dropped, and the agent records why it dropped the note in the log."]),
    ("Checking results", ["The agent compares each result with the earlier result and reports every difference to the owner.",
                         "When a result is missing, the agent runs the step again and reports the second result instead."]),
])

def plant(text, seed="1", check_all=False):
    d = tempfile.mkdtemp()
    p = os.path.join(d, "DOC.md")
    open(p, "w", encoding="utf-8").write(text)
    w = os.path.join(d, "work")
    r = subprocess.run([sys.executable, SEED, "plant", "--doc", p, "--work", w, "--seed", seed] + (["--check-all"] if check_all else []),
                       capture_output=True, text=True)
    key = None
    kp = os.path.join(w, ".key", "answers.json")
    if os.path.exists(kp):
        with open(kp) as f: key = json.load(f)
    scratch = None
    if os.path.exists(os.path.join(w, "scratch.md")):
        with open(os.path.join(w, "scratch.md"), encoding="utf-8") as f: scratch = f.read()
    return r, key, scratch

class AnyDoc(unittest.TestCase):
    def test_plain_prose_doc_plants_without_crashing(self):
        for seed in ("1", "2", "3", "22"):
            r, key, scratch = plant(PROSE, seed)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIsNotNone(scratch)
            self.assertGreaterEqual(len(key["plants"]), 20)

    def test_check_all_on_plain_doc(self):
        r, key, scratch = plant(PROSE, "5", check_all=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("skipped Scripted check / long-sentence", r.stdout)

    def test_every_plant_points_at_a_changed_line(self):
        r, key, scratch = plant(PROSE, "3")
        lines = scratch.split("\n")
        orig = set(PROSE.split("\n"))
        for p in key["plants"]:
            span = lines[p["line"] - 1:p["line"] - 1 + p["span"]]
            self.assertTrue(any(l not in orig for l in span) or p["type"] == "renamed-heading", p)

    def test_doc_with_no_prose_is_skipped_not_crashed(self):
        r, key, scratch = plant("# Empty\n\n## Nothing\n", "1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("skipped", r.stdout)
        self.assertEqual(key["plants"], [])

    def test_headings_below_level_four_get_heading_plants(self):
        r, key, scratch = plant(PROSE, "2", check_all=True)
        kinds = {p["type"] for p in key["plants"] if p["pass"] == "Headings check"}
        self.assertTrue(kinds, "no heading plant on a doc whose headings are level 2")

class RewordAndGrade(unittest.TestCase):
    def test_reword_stays_above_lex_bar(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("seed_defects", SEED)
        sd = importlib.util.module_from_spec(spec); spec.loader.exec_module(sd)
        src = "The agent reads the source file and writes a short summary of every section it finds."
        out = sd.reword(src)
        self.assertNotEqual(out, src)
        self.assertGreaterEqual(sd._lex_overlap(src, out), sd.REWORD_MIN_LEX)

    def test_grade_counts_partner_and_adjacent_line(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("seed_defects", SEED)
        sd = importlib.util.module_from_spec(spec); spec.loader.exec_module(sd)
        plant = {"line": 40, "span": 1, "partner_line": 12, "pass": "Similarity check", "type": "reworded-duplicate"}
        self.assertTrue(sd._finding_hit(plant, {12}, "Similarity check"))
        self.assertTrue(sd._finding_hit(plant, {41}, "Similarity check"))
        self.assertTrue(sd._finding_hit(plant, {40}, "Merge-first check"))
        self.assertFalse(sd._finding_hit(plant, {12}, "Consistency check"))
        self.assertFalse(sd._finding_hit(plant, {99}, "Similarity check"))

if __name__ == "__main__":
    unittest.main()
