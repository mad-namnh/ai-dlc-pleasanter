"""The project pre hook after review cycle 1, round 2 (2026-11-22): more spellings of pseudo-terminal programs and
direct imports of pls are asked (M1); PowerShell near protected paths is an allow-list of reading commands, and
removals of the project folder are denied (M2); operations on the `design/` folder that would reach
`design/refs-literal.json` are denied (M3); more glob spellings that reach keys are denied (M4). Text rules — a
guardrail, not a boundary (ADR-0014 amendment 2026-11-21):
python -m unittest discover -s tools/pls/tests -v"""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
import pls_hooks as HK  # noqa: E402


class MoreSpellingsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root, self.sibling = base / "proj", base / "p2"
        self.root.mkdir()
        (self.sibling / ".pls").mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def answer(self, tool, inp, mode="default"):
        out = HK.pre(self.root, {"tool_name": tool, "tool_input": inp, "permission_mode": mode})
        return (out or {}).get("hookSpecificOutput", {}).get("permissionDecision")

    def test_pseudo_terminals_and_pls_imports_in_more_spellings_are_asked(self):
        for cmd in (r"s\cript x", "scr''ipt x", '"scr"ipt x', "time script x", "FOO=1 script x",
                    "env -i A=b script x", "setsid script x", "$(which script) x",
                    'python -c "from winpty import PtyProcess"', 'python -c "import ctypes; k.CreatePseudoConsole"',
                    "python -c \"__import__('p'+'ty')\"", "ssh -o RequestTTY=force h",
                    'python -c "import sys; import pls; pls.PP.typed = len"'):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.answer("Bash", {"command": cmd}), "ask")
                self.assertEqual(self.answer("Bash", {"command": cmd}, "bypassPermissions"), "deny")

    def test_ordinary_commands_are_not_asked(self):
        for cmd in ("git commit -m 'update pty handling'", "git log --grep=pty", "python pls.py status",
                    "ls design", "cat design/DES-001.md", "cp a.md design/DES-002.md"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.answer("Bash", {"command": cmd}))

    def test_powershell_near_protected_paths_runs_only_reading_commands(self):
        for cmd in ("python -c \"open('gates/x.json','w')\"", "node -e \"require('fs').writeFileSync('gates/x.json','')\"",
                    "curl.exe -o gates/x.json https://x", "certutil -decode x gates/x.json", "tar -xf a.tar -C gates",
                    "iwr https://x -o gates/x.json", "Remove-Item -Recurse design", "Rename-Item design design.old"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.answer("PowerShell", {"command": cmd}), "deny")
        for cmd in ("Get-Content gates/x.json", "git log -3 -- gates", "python pls.py status", "Get-ChildItem design"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.answer("PowerShell", {"command": cmd}))

    def test_powershell_removal_of_the_project_folder_is_denied(self):
        for cmd in ("Remove-Item -Recurse -Force (Get-Location)", "Get-ChildItem . -Recurse | Remove-Item -Force",
                    r"cmd /c rmdir /s /q ..\proj", r"robocopy C:/tmp .\ /MIR"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.answer("PowerShell", {"command": cmd}), "deny")

    def test_the_design_folder_itself_is_protected(self):
        for cmd in ("rm -r design", "mv design design.old", "git checkout HEAD~3 -- design",
                    "cd design && cp ../x refs-literal.json"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.answer("Bash", {"command": cmd}), "deny")

    def test_more_glob_spellings_and_key_file_names_are_denied(self):
        for pat in (".{p,q}ls/*", "{a,{.pls,b}}/*", "?pls/exports/../connections.json", "*/connections.json",
                    "**/connections.json", "**/*.key"):
            with self.subTest(pat=pat):
                self.assertEqual(self.answer("Glob", {"pattern": pat}), "deny")
        for pat in ("**/*.md", "src/**/*.js", "?pls/exports/*.json"):
            with self.subTest(pat=pat):
                self.assertIsNone(self.answer("Glob", {"pattern": pat}))
        self.assertEqual(self.answer("Grep", {"pattern": "k", "path": str(self.sibling)}), "deny")
        self.assertEqual(self.answer("Grep", {"pattern": "x", "glob": "connections.json"}), "deny")


class ReviewCycleTwoTest(MoreSpellingsTest):
    """Review cycle 2 (2026-11-22): script blocks in PowerShell (F6); names of code in plain text (F7)."""

    def test_a_powershell_script_block_is_split_into_its_commands(self):
        for cmd in ("Get-ChildItem gates | ForEach-Object { python -c \"open('gates/x.json','w').write('1')\" }",
                    "Get-ChildItem gates | ForEach-Object { node -e \"require('fs').writeFileSync('gates/x.json','1')\" }"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.answer("PowerShell", {"command": cmd}), "deny")
        self.assertIsNone(self.answer("PowerShell", {"command": "Get-ChildItem gates | ForEach-Object { $_.Name }"}))

    def test_code_names_in_plain_text_are_not_asked(self):
        for cmd in ("git commit -m 'read data from pls status'", "git commit -m 'import pls templates'",
                    "git commit -m 'switch to importlib.resources'", "grep -rn importlib src/"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.answer("Bash", {"command": cmd}))
        for cmd in ('python -c "import importlib; importlib.import_module(1)"', 'python -c "from pls import main"'):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.answer("Bash", {"command": cmd}), "ask")


if __name__ == "__main__":
    unittest.main()
