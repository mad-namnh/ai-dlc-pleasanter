"""The project pre hook also covers Grep, Glob and Claude Code's PowerShell tool, and the key folders outside the
project (`~/.pls`, PLS_PROFILE_DIR, the folder of PLS_CONNECTIONS) — readiness re-score 2026-11-21, N-02:
python -m unittest discover -s tools/pls/tests -v"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
import pls_hooks as HK  # noqa: E402


class SearchPowerShellAndKeyFoldersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root, self.home = base / "proj", base / "home"
        (self.root / ".pls" / "exports").mkdir(parents=True)
        (self.home / ".pls" / "profiles").mkdir(parents=True)
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        for var in ("PLS_PROFILE_DIR", "PLS_CONNECTIONS"):
            os.environ.pop(var, None)
        self.homep = mock.patch("pathlib.Path.home", return_value=self.home)
        self.homep.start()

    def tearDown(self):
        self.homep.stop()
        self.env.stop()
        self.tmp.cleanup()

    def answer(self, tool, inp, mode="default"):
        out = HK.pre(self.root, {"tool_name": tool, "tool_input": inp, "permission_mode": mode})
        return (out or {}).get("hookSpecificOutput", {}).get("permissionDecision")

    def test_the_matcher_names_the_new_tools(self):
        matcher = HK.SETTINGS["PreToolUse"][0]["matcher"].split("|")
        for tool in ("Grep", "Glob", "PowerShell", "Read", "Bash"):
            self.assertIn(tool, matcher)

    def test_grep_and_glob_into_keys_are_denied(self):
        for tool, inp in (("Grep", {"pattern": "key", "path": str(self.root / ".pls")}),
                          ("Grep", {"pattern": "x", "glob": "**/.pls/*.key"}),
                          ("Glob", {"pattern": "**/.pls/**"}),
                          ("Glob", {"pattern": "*.json", "path": str(self.root / ".pls")}),
                          ("Grep", {"pattern": "k", "path": str(self.home / ".pls")})):
            with self.subTest(tool=tool, inp=inp):
                self.assertEqual(self.answer(tool, inp), "deny")

    def test_ordinary_searches_and_exports_are_not(self):
        for tool, inp in (("Grep", {"pattern": "\\.pls", "path": str(self.root)}),       # a regex over contents
                          ("Glob", {"pattern": "**/*.md"}),
                          ("Glob", {"pattern": ".pls/exports/*.json", "path": str(self.root)}),
                          ("Grep", {"pattern": "Title", "path": str(self.root / ".pls" / "exports")})):
            with self.subTest(tool=tool, inp=inp):
                self.assertIsNone(self.answer(tool, inp))

    def test_key_folders_outside_the_project_are_denied_to_file_tools(self):
        key = self.home / ".pls" / "profiles" / "dev.admin.key"
        self.assertEqual(self.answer("Read", {"file_path": str(key)}), "deny")
        self.assertEqual(self.answer("Write", {"file_path": str(key), "content": "x"}), "deny")
        other = Path(self.tmp.name) / "profiles-elsewhere"
        other.mkdir()
        with mock.patch.dict(os.environ, {"PLS_PROFILE_DIR": str(other)}):
            self.assertEqual(self.answer("Read", {"file_path": str(other / "stg.key")}), "deny")
        conns = Path(self.tmp.name) / "conns" / "connections.json"
        conns.parent.mkdir()
        with mock.patch.dict(os.environ, {"PLS_CONNECTIONS": str(conns)}):
            self.assertEqual(self.answer("Read", {"file_path": str(conns)}), "deny")
        self.assertIsNone(self.answer("Read", {"file_path": str(self.root / "README.md")}))

    def test_powershell_follows_the_shell_rules(self):
        for cmd in ("Get-Content .pls/connections.json", "gc $HOME\\.pls\\profiles\\dev.admin.key",
                    "Set-Content gates/x.json '{}'", "echo x > g`ates/x.json", "Remove-Item -Recurse releases",
                    "[IO.File]::WriteAllText('gates/a.json', '{}')"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.answer("PowerShell", {"command": cmd}), "deny")
        for cmd in ("Get-ChildItem gates", "python pls.py status", "Get-Content .pls/exports/dev.json", "git log -3"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.answer("PowerShell", {"command": cmd}))
        self.assertEqual(self.answer("PowerShell", {"command": "python pls.py gate G1 --approver Nam --quote ok"}), "ask")
        self.assertEqual(self.answer("PowerShell", {"command": "python pls.py apply R-1 --yes"}, "bypassPermissions"),
                         "deny")


if __name__ == "__main__":
    unittest.main()
