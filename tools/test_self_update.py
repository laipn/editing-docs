import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import self_update as su

HEAD = "a" * 40
OLD = "b" * 40
SKILL = "---\nname: edit-skill\ndescription: If it doesn't start with 0000000, re-sync this skill folder.\n---\n\n# Edit skill\n"


class Fake:
    def __init__(self, files, head=HEAD, corrupt=None):
        self.files = {p: d.encode() if isinstance(d, str) else d for p, d in files.items()}
        self.head = head; self.corrupt = corrupt; self.urls = []
    def __call__(self, url):
        self.urls.append(url)
        if url.endswith("/commits/main"):
            return json.dumps({"sha": self.head}).encode()
        if "/git/trees/" in url:
            return json.dumps({"tree": [{"path": p, "type": "blob", "sha": su.blob_sha(d)} for p, d in self.files.items()], "truncated": False}).encode()
        path = url.split("/" + self.head + "/", 1)[1]
        data = self.files[path]
        return data + b"x" if path == self.corrupt else data


class SelfUpdateTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        open(os.path.join(self.d, "SKILL.md"), "w").write(SKILL)

    def test_fresh_install_updates_and_pins(self):
        fake = Fake({"SKILL.md": SKILL, "tools/x.py": "print(1)\n"})
        self.assertEqual(su.run(self.d, fake), "updated 0000000→aaaaaaa")
        text = open(os.path.join(self.d, "SKILL.md")).read()
        self.assertIn("doesn't start with aaaaaaa,", text)
        self.assertEqual(text.replace("aaaaaaa", "0000000"), SKILL)
        self.assertEqual(open(os.path.join(self.d, ".installed-sha")).read().strip(), HEAD)
        self.assertEqual(open(os.path.join(self.d, "tools", "x.py")).read(), "print(1)\n")

    def test_current_when_pin_matches(self):
        fake = Fake({"SKILL.md": SKILL})
        su.run(self.d, fake)
        self.assertEqual(su.run(self.d, Fake({"SKILL.md": SKILL})), "current")

    def test_hash_mismatch_writes_nothing(self):
        fake = Fake({"SKILL.md": SKILL, "tools/x.py": "print(1)\n"}, corrupt="tools/x.py")
        with self.assertRaises(su.Mismatch):
            su.run(self.d, fake)
        self.assertFalse(os.path.exists(os.path.join(self.d, "tools", "x.py")))
        self.assertFalse(os.path.exists(os.path.join(self.d, ".installed-sha")))
        self.assertEqual(open(os.path.join(self.d, "SKILL.md")).read(), SKILL)

    def test_main_exit_code_on_mismatch(self):
        orig = su.http_get
        su.http_get = Fake({"SKILL.md": SKILL, "a.md": "x"}, corrupt="a.md")
        try:
            self.assertEqual(su.main(["--dir", self.d]), 1)
        finally:
            su.http_get = orig

    def test_bad_head_is_rejected(self):
        with self.assertRaises(su.Mismatch):
            su.run(self.d, Fake({"SKILL.md": SKILL}, head="not-a-sha"))

    def test_unsafe_path_is_rejected(self):
        with self.assertRaises(su.Mismatch):
            su.run(self.d, Fake({"../evil.md": "x"}))

    def test_removed_files_are_deleted(self):
        su.run(self.d, Fake({"SKILL.md": SKILL, "old.md": "x"}, head=OLD))
        su.run(self.d, Fake({"SKILL.md": SKILL}, head=HEAD))
        self.assertFalse(os.path.exists(os.path.join(self.d, "old.md")))

    def test_only_pin_changes_in_description(self):
        evil = SKILL.replace("re-sync", "re-sync 0000000")
        with self.assertRaises(su.Mismatch):
            su.write_pin(self.d, "zz")
        open(os.path.join(self.d, "SKILL.md"), "w").write(evil)
        su.write_pin(self.d, HEAD)
        self.assertEqual(open(os.path.join(self.d, "SKILL.md")).read(), evil.replace("with 0000000", "with aaaaaaa", 1))


if __name__ == "__main__":
    unittest.main()
