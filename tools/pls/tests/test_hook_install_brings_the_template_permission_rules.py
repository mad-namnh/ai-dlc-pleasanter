"""`pls hook install` (and so `pls skills sync`) gives a project the deny / ask rules of the project template, and
`problems()` reports them missing — before, an upgraded project never got them (readiness re-score 2026-11-21, N-03):
python -m unittest discover -s tools/pls/tests -v"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
import pls_hooks as HK  # noqa: E402


class TemplatePermissionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.f = Path(self.tmp.name) / ".claude" / "settings.json"
        self.want = HK.template_permissions()

    def tearDown(self):
        self.tmp.cleanup()

    def read(self):
        return json.loads(self.f.read_text(encoding="utf-8"))

    def test_the_template_has_rules_for_keys_records_and_decisions(self):
        self.assertIn("Read(/.pls/*.key)", self.want["deny"])
        self.assertIn("Edit(/gates/**)", self.want["deny"])
        self.assertIn("Bash(python pls.py gate *)", self.want["ask"])

    def test_install_adds_them_to_a_project_without_them(self):
        self.f.parent.mkdir(parents=True)
        self.f.write_text(json.dumps({"model": "opus"}), encoding="utf-8")       # an upgraded project: no rules
        self.assertIn("permissions", HK.install(self.f))
        perms = self.read()["permissions"]
        self.assertEqual((perms["deny"], perms["ask"]), (self.want["deny"], self.want["ask"]))
        self.assertEqual(HK.install(self.f), [])                                  # current: the file is left alone
        self.assertEqual(HK.problems(self.f), [])

    def test_the_persons_own_rules_are_kept(self):
        self.f.parent.mkdir(parents=True)
        mine = {"permissions": {"allow": ["Bash(git status)"], "deny": ["Read(/secrets/**)"],
                                "ask": [self.want["ask"][0]]}}
        self.f.write_text(json.dumps(mine), encoding="utf-8")
        HK.install(self.f)
        perms = self.read()["permissions"]
        self.assertEqual(perms["allow"], ["Bash(git status)"])
        self.assertEqual(perms["deny"][0], "Read(/secrets/**)")
        self.assertEqual(perms["ask"].count(self.want["ask"][0]), 1)                # no duplicate
        self.assertTrue(set(self.want["deny"]) <= set(perms["deny"]))

    def test_a_missing_rule_is_reported(self):
        HK.install(self.f)
        data = self.read()
        data["permissions"]["deny"].remove("Read(/.pls/*.key)")
        self.f.write_text(json.dumps(data), encoding="utf-8")
        found = HK.problems(self.f)
        self.assertEqual(len(found), 1)
        self.assertIn("permissions", found[0])
        self.assertIn("pls hook install", found[0])

    def test_a_malformed_permissions_value_is_a_refusal_not_a_crash(self):
        self.f.parent.mkdir(parents=True)
        for bad in ({"permissions": ["x"]}, {"permissions": {"deny": "Read(/.pls/**)"}}):
            with self.subTest(bad=bad):
                self.f.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaises(ValueError):
                    HK.install(self.f)
                self.assertTrue(HK.problems(self.f))


if __name__ == "__main__":
    unittest.main()
