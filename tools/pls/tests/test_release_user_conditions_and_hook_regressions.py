"""After review cycle 2, round 2 (2026-11-22): the release user's conditions that `pls` can check (python and git
installed out of the everyday user's reach; both Claude Code configuration folders), a stg write by `pls test`
without `--release` goes through the shared-records check, a sandbox alias of a non-dev base is refused by its
reviewed role, and two hook regressions are closed (PowerShell `$` expressions, interpreter spellings):
python -m unittest discover -s tools/pls/tests -v"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent))
import pls  # noqa: E402
import pls_hooks as HK  # noqa: E402
import pls_http as H  # noqa: E402
import pls_records_shared as RS  # noqa: E402
import test_gate as TG  # noqa: E402
import test_http as TH  # noqa: E402
import test_tests_outside_dev_need_the_person as TO  # noqa: E402


class ReleaseUserConditionsTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.base = Path(self.t.name)
        self.env = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.base / "elsewhere")})
        self.env.start()
        os.environ.pop("CLAUDECODE", None)
        self.home = mock.patch.object(RS, "_home", lambda: self.base / "home")
        self.home.start()
        (self.base / "home" / "proj").mkdir(parents=True)

    def tearDown(self):
        self.home.stop()
        self.env.stop()
        self.t.cleanup()

    def test_both_claude_code_configuration_folders_are_checked(self):
        proj = self.base / "home" / "proj"
        with mock.patch.object(RS, "_installed_out_of_reach", lambda p: True):
            self.assertIsNone(RS.agent_session_problem(proj))
            (self.base / "home" / ".claude" / "projects" / "C--x").mkdir(parents=True)   # ~/.claude, though
            self.assertIn("this OS user runs Claude Code", RS.agent_session_problem(proj))  # CLAUDE_CONFIG_DIR is set

    def test_python_or_git_outside_home_and_program_folders_is_refused(self):
        proj = self.base / "home" / "proj"
        shared = self.base / "tools-anyone-writes"
        with mock.patch.object(RS, "_program_folders", lambda: [self.base / "Program Files"]):
            with mock.patch.object(RS.sys, "executable", str(shared / "python.exe")), \
                    mock.patch.object(RS.shutil, "which", lambda n: str(self.base / "Program Files" / "Git" / "git.exe")):
                self.assertIn("python runs from", RS.agent_session_problem(proj))
            with mock.patch.object(RS.sys, "executable", str(self.base / "home" / "py" / "python.exe")), \
                    mock.patch.object(RS.shutil, "which", lambda n: str(shared / "git.exe")):
                self.assertIn("git runs from", RS.agent_session_problem(proj))
            with mock.patch.object(RS.sys, "executable", str(self.base / "Program Files" / "Python" / "python.exe")), \
                    mock.patch.object(RS.shutil, "which", lambda n: str(self.base / "Program Files" / "Git" / "git.exe")):
                self.assertIsNone(RS.agent_session_problem(proj))

    def test_records_shared_or_refuse_names_the_framework(self):
        with mock.patch.object(RS, "problem", lambda root: RS.FRAMEWORK and f"framework {RS.FRAMEWORK}"):
            with self.assertRaises(H.TransportError) as ctx:
                pls.records_shared_or_refuse(self.base)
        self.assertIn(str(pls.FRAMEWORK), str(ctx.exception))


class TestOutsideDevGoesThroughTheSharedRecordsCheck(unittest.TestCase):
    """`pls test --env stg` without `--release` (the person types the environment name) checks the records too."""
    setUp = TH.HttpTest.setUp
    tearDown = TH.HttpTest.tearDown
    plan = TH.HttpTest.plan
    stg = TG.StgWriteTest.stg
    spec = TO.TestsOutsideDev.spec
    sent = TO.TestsOutsideDev.sent

    def test_refused_before_the_confirmation(self):
        self.stg()
        self.spec()
        n = len(self.fake.calls)
        out = io.StringIO()
        with mock.patch("pls_records_shared.problem", lambda root: "pls runs inside Claude Code"), TO.typed("stg"),                 contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.assertNotEqual(pls.main(TO.TEST), 0)
        self.assertIn("pls runs inside Claude Code", out.getvalue())
        self.assertEqual(self.sent(n), [])


class SandboxAliasOfAReviewedStgTest(unittest.TestCase):
    def test_an_alias_whose_base_is_stg_on_main_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            r = Path(d)
            (r / "environments.json").write_text(json.dumps({"envs": {
                "stg": {"role": "dev", "sites": {}},
                "dev-x": {"role": "dev", "sandbox_of": "stg", "connection": "stg", "sites": {}}}}), encoding="utf-8")
            (r / ".pls").mkdir()
            (r / ".pls" / "connections.json").write_text(json.dumps({"stg": {"url": "http://127.0.0.1:9", "keys": {},
                                                                             "allow_write": True}}), encoding="utf-8")
            with mock.patch.object(RS, "reviewed_roles", lambda root: {"stg": "stg"}):
                with self.assertRaises(H.TransportError) as ctx:
                    H.load_connection(r, "dev-x")
            self.assertIn("has the role 'stg' on the reviewed main", str(ctx.exception))
            with mock.patch.object(RS, "reviewed_roles", lambda root: None):
                self.assertEqual(H.load_connection(r, "dev-x")["url"], "http://127.0.0.1:9")


class HookRegressionsTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.root = Path(self.t.name)

    def tearDown(self):
        self.t.cleanup()

    def answer(self, tool, cmd):
        out = HK.pre(self.root, {"tool_name": tool, "tool_input": {"command": cmd}, "permission_mode": "default"})
        return (out or {}).get("hookSpecificOutput", {}).get("permissionDecision")

    def test_powershell_dollar_parts_near_protected_paths(self):
        for cmd in ("$(python -c \"open('gates/x.json','w').write('1')\")",
                    "$p='python'; & $p -c \"open('gates/x.json','w').write('1')\"",
                    "$x=python -c \"open('gates/x.json','w').write('1')\"",
                    "$ExecutionContext.InvokeCommand.InvokeScript('python -c x') ; cat gates/x.json"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.answer("PowerShell", cmd), "deny")
        self.assertIsNone(self.answer("PowerShell", "Get-ChildItem gates | ForEach-Object { $_.Name }"))

    def test_interpreter_spellings_get_the_code_rules(self):
        for cmd in ("python3.12 -c \"import importlib as i; i.import_module('pls_person').typed=len\"",
                    "pythonw -c \"import pls_person\"", "pypy3 -c \"import pls_person\"",
                    "echo 'from pls import main' | ipython", "/usr/bin/env python3.11 -c \"import pls_person\"",
                    "echo 'import pls_person' | python3.12 -"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.answer("Bash", cmd), "ask")
        self.assertIsNone(self.answer("Bash", "git commit -m 'import pls templates'"))


if __name__ == "__main__":
    unittest.main()
