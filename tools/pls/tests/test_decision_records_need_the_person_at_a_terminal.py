"""A decision record is written only when the person types their name at an interactive terminal (I4). An agent's shell
tool has no terminal on stdin, so however it spells the command, `pls` itself refuses — the project hook is not needed
for plain spellings (readiness re-score 2026-11-21: the hook matches text and was got around by quoting). Not a
boundary against a program the agent writes (ADR-0014 amendment 2026-11-21):
python -m unittest discover -s tools/pls/tests -v"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent))
import pls  # noqa: E402
import pls_gate as GT  # noqa: E402
import pls_person as PP  # noqa: E402

PROFILE = "| Item | Value |\n|---|---|\n| Approvers | G1, G4: Nam; G2, G3: Taro |\n"
GATE = ["gate", "G1", "--decision", "rejected", "--approver", "Nam", "--item", "REQ-001", "--quote", "not yet"]


class Terminal(io.StringIO):
    """Stdin of a person at a terminal who types the given lines."""

    def isatty(self):
        return True


class DecisionNeedsThePersonTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.r = Path(self.tmp.name)
        (self.r / "CLAUDE.md").write_text(PROFILE, encoding="utf-8")
        (self.r / "environments.json").write_text(json.dumps({"envs": {"dev": {"role": "dev", "sites": {}}}}),
                                                  encoding="utf-8")
        self.cwd = os.getcwd()
        os.chdir(self.r)

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def run_pls(self, argv, stdin):
        """(exit code, everything printed); a refusal is exit 2 with its message, as pls.py's own entry point does."""
        out = io.StringIO()
        with mock.patch("sys.stdin", stdin), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = pls.main(argv)
            except pls.Fail as ex:
                print(ex)
                code = 2
        return code, out.getvalue()

    def test_a_gate_from_piped_stdin_is_refused_and_the_command_is_handed_over(self):
        code, out = self.run_pls(GATE, io.StringIO("Nam\n"))          # typed text without a terminal is not a person
        self.assertEqual(code, 2)
        self.assertEqual(GT.load(self.r), [])
        self.assertIn("no terminal to type the confirmation — nothing recorded", out)
        self.assertIn("python pls.py gate G1 --decision rejected --approver Nam --item REQ-001 --quote 'not yet'", out)

    def test_the_person_types_their_name_at_a_terminal(self):
        code, out = self.run_pls(GATE, Terminal("Taro\n"))            # another name: not the approver's confirmation
        self.assertEqual(code, 2)
        self.assertIn("not confirmed — nothing recorded", out)
        self.assertEqual(GT.load(self.r), [])
        code, out = self.run_pls(GATE, Terminal("Nam\n"))
        self.assertEqual(code, 0, out)
        self.assertIn("records a decision of Nam: G1 rejected for REQ-001", out)
        self.assertEqual([g["decision"] for g in GT.load(self.r)], ["rejected"])

    def test_every_decision_command_is_refused_without_a_terminal(self):
        for argv in (["profile", "set", "Origin", "new", "--approver", "Nam", "--quote", "new app"],
                     ["review", "as-is", "anken", "--approver", "Taro", "--quote", "reviewed"],
                     ["jobs-verified", "R-1", "--by", "Nam", "--quote", "copied and checked"],
                     ["refs", "--site", "anken", "--keep", "x = 797;", "--reason", "r", "--by", "Nam", "--quote", "q"],
                     ["refs", "--site", "anken", "--ref", "x = 797;", "--reason", "r", "--by", "Nam", "--quote", "q"]):
            with self.subTest(argv=argv[:2]):
                code, out = self.run_pls(argv, io.StringIO(""))
                self.assertEqual(code, 2)
                self.assertIn("no terminal to type the confirmation — nothing recorded", out)
        written = sorted(p.relative_to(self.r).as_posix() for p in self.r.rglob("*") if p.is_file())
        self.assertEqual([p for p in written if not p.startswith("ops/log/")], ["CLAUDE.md", "environments.json"])

    def test_a_blank_name_is_nobody_and_records_nothing(self):
        # `--by " "` once skipped the typed confirmation of refs and wrote "by": " " (review 2026-11-21, F1)
        for argv in (["refs", "--site", "anken", "--keep", "x = 797;", "--reason", "r", "--by", " ", "--quote", "q"],
                     ["refs", "--site", "anken", "--ref", "x = 797;", "--reason", "r", "--by", "\t", "--quote", "q"],
                     ["refs", "--site", "anken", "--keep", "x = 797;", "--reason", "r", "--quote", "q"],
                     ["gate", "G1", "--decision", "rejected", "--approver", " ", "--item", "REQ-001", "--quote", "x"],
                     ["jobs-verified", "R-1", "--by", "  ", "--quote", "copied"]):
            with self.subTest(argv=argv[:2]):
                code, out = self.run_pls(argv, Terminal(" \n"))
                self.assertEqual(code, 2)
                self.assertTrue("blank" in out or "need --by" in out, out)
        written = sorted(p.relative_to(self.r).as_posix() for p in self.r.rglob("*") if p.is_file())
        self.assertEqual([p for p in written if not p.startswith("ops/log/")], ["CLAUDE.md", "environments.json"])

    def test_the_handed_over_command_keeps_dollar_signs_and_quotes_on_windows(self):
        with mock.patch("pls_person.os.name", "nt"):
            line = PP.command_line(["gate", "G4", "--quote", "costs $5, it's `ok`"])
        self.assertEqual(line, "python pls.py gate G4 --quote 'costs $5, it''s `ok`'")   # PowerShell: literal text
        with mock.patch("pls_person.os.name", "nt"):                    # review cycle 2, F8
            line = PP.command_line(["gate", "G4", "--approver", "@nam", "--item", "REQ-1,REQ-2", "--quote", "it’s; fine"])
        self.assertEqual(line, "python pls.py gate G4 --approver '@nam' --item 'REQ-1,REQ-2' --quote 'it’’s; fine'")

    def test_reading_commands_are_not_asked(self):
        a = pls.build_parser().parse_args(["refs", "--site", "anken"])
        self.assertIsNone(PP.decision(a))
        for argv in (["status"], ["lint"], ["refs", "--site", "anken", "--summary"]):
            self.assertIsNone(PP.decision(pls.build_parser().parse_args(argv)))

    def test_a_subprocess_like_an_agent_tool_cannot_record(self):
        # the shell spelling an agent used to get around the hook does not matter: pls receives argv and a pipe
        done = subprocess.run([sys.executable, str(HERE.parents[1] / "pls.py"), *GATE], input=b"Nam\n",
                              capture_output=True, cwd=self.r, timeout=60)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn(b"nothing recorded", done.stdout + done.stderr)
        self.assertFalse((self.r / "gates").exists() and any((self.r / "gates").iterdir()))


class PseudoTerminalAskedTest(unittest.TestCase):
    """A pseudo-terminal could type the confirmation for an agent: the project hook asks the person first."""

    def answer(self, cmd, mode="default"):
        import pls_hooks as HK
        out = HK.pre(Path(tempfile.gettempdir()), {"tool_name": "Bash", "tool_input": {"command": cmd},
                                                   "permission_mode": mode})
        return (out or {}).get("hookSpecificOutput", {}).get("permissionDecision")

    def test_programs_that_give_a_pseudo_terminal_are_asked(self):
        for cmd in ('script -qc "python pls.py gate G1 --approver Nam --quote ok" /dev/null',
                    "winpty python pls.py apply R-1", "echo Nam | expect run.exp", "unbuffer python x.py",
                    'python -c "import pty; pty.spawn([\'python\', \'pls.py\'])"', "X=$(script -q log)"):
            with self.subTest(cmd=cmd):       # deny when the shell allow-list already refuses it (it names pls.py)
                self.assertIn(self.answer(cmd), ("ask", "deny"))
                self.assertEqual(self.answer(cmd, "bypassPermissions"), "deny")
        self.assertEqual(self.answer("echo Nam | expect run.exp"), "ask")

    def test_other_spellings_and_key_sending_are_asked(self):
        # review 2026-11-21, F3 / F2: path, prefix and quote forms; pty modules; console and key APIs; direct imports
        for cmd in ("/usr/bin/script -q x", "env script -q x", "nohup script x", "timeout 60 script x", r"\script x",
                    "'script' x", "winpty.exe python x", 'python3 -c "from pty import spawn"',
                    "python -c \"__import__('pty').spawn(1)\"", "tmux send-keys -t 0 Nam Enter",
                    "screen -S x -X stuff 'Nam'", "ssh -tt localhost x",
                    "$w = New-Object -ComObject WScript.Shell; $w.SendKeys('Nam~')", "python inject.py CONIN$",
                    'python -c "import ctypes; ctypes.windll.kernel32.WriteConsoleInputW"',
                    'python -c "import pls_person as P; P.typed = len"', 'python -c "import pls_gate"'):
            with self.subTest(cmd=cmd):
                self.assertIn(self.answer(cmd), ("ask", "deny"))
                self.assertEqual(self.answer(cmd, "bypassPermissions"), "deny")
        for cmd in ('git commit -m "fix the script"', "ls server-scripts", "grep -rn emptyValue config"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.answer(cmd))

    def test_ordinary_commands_are_not(self):
        for cmd in ("python pls.py status", 'git commit -m "fix the script"', "cat scripts/a.js", "echo typescript"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.answer(cmd))


if __name__ == "__main__":
    unittest.main()
