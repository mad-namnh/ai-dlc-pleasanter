"""A write outside dev runs only when the gate records match the branch's upstream on the shared remote (readiness
review F-04, ADR-0014 TB-3): a real git repository with a bare remote, no network."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
import pls  # noqa: E402
import pls_http as H  # noqa: E402
import pls_records_shared as RS  # noqa: E402


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


def repo(path: Path) -> None:
    git(path, "config", "user.email", "t@example.invalid")
    git(path, "config", "user.name", "t")
    git(path, "config", "commit.gpgsign", "false")


@unittest.skipUnless(shutil.which("git"), "needs git")
class RecordsSharedTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.base = Path(self.t.name)
        self.remote, self.root = self.base / "remote.git", self.base / "proj"
        git(self.base, "init", "-q", "--bare", str(self.remote))
        self.root.mkdir()
        git(self.root, "init", "-q", "-b", "main")
        repo(self.root)
        (self.root / "gates").mkdir()
        (self.root / "gates" / "2026-11-20-G4-R1.json").write_text("{}", encoding="utf-8")
        (self.root / "README.md").write_text("x", encoding="utf-8")
        git(self.root, "add", ".")
        git(self.root, "commit", "-q", "-m", "records")
        git(self.root, "remote", "add", "origin", str(self.remote))
        # the person's own terminal: not inside Claude Code, and no Claude Code project folder for this clone
        self.env = mock.patch.dict("os.environ", {"CLAUDE_CONFIG_DIR": str(self.base / "claude-config")})
        self.env.start()
        import os
        os.environ.pop("CLAUDECODE", None)
        self.home = mock.patch("pls_records_shared._inside_home", lambda p: True)   # the release user's own folders
        self.home.start()
        self.home_dir = mock.patch("pls_records_shared._home", lambda: self.base / "release-home")   # no ~/.claude there
        self.home_dir.start()

    def tearDown(self):
        self.home_dir.stop()
        self.home.stop()
        self.env.stop()
        self.t.cleanup()

    def test_only_the_release_user_writes_outside_dev(self):
        # Nam 2026-11-22 "User Windows riêng cho release": not inside Claude Code, no Claude Code configuration of
        # this OS user, framework and project in this user's home folder
        import os
        self.push()
        self.assertIsNone(RS.problem(self.root))
        with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}):
            self.assertIn("pls runs inside Claude Code", RS.problem(self.root))
        projects = self.base / "claude-config" / "projects"
        (projects / "C--some-other-project").mkdir(parents=True)        # any project: this user runs Claude Code
        self.assertIn("this OS user runs Claude Code", RS.problem(self.root))
        (projects / "C--some-other-project").rmdir()
        self.assertIsNone(RS.problem(self.root))                         # an empty folder is no session
        self.home.stop()
        try:
            with mock.patch("pls_records_shared._home", lambda: self.base / "home-of-release-user"):
                self.assertIn("the project", RS.problem(self.root))
                self.assertFalse(RS._inside_home(self.root))
            with mock.patch("pls_records_shared._home", lambda: self.base):
                self.assertTrue(RS._inside_home(self.root))
                with mock.patch.object(RS, "FRAMEWORK", self.base.parent):
                    self.assertIn("the framework", RS.problem(self.root))
        finally:
            self.home.start()

    def push(self):
        git(self.root, "push", "-q", "-u", "origin", "main")

    def test_records_must_be_committed_and_on_the_upstream(self):
        self.assertIn("no upstream", RS.problem(self.root))
        self.push()
        self.assertIsNone(RS.problem(self.root))
        (self.root / "gates" / "2026-11-21-G4-R2.json").write_text("{}", encoding="utf-8")       # new, not committed
        self.assertIn("not committed", RS.problem(self.root))
        git(self.root, "add", "gates")
        git(self.root, "commit", "-q", "-m", "G4 R2")
        self.assertIn("1 commit(s) with gate records are not on origin/main", RS.problem(self.root))
        git(self.root, "push", "-q")
        self.assertIsNone(RS.problem(self.root))
        (self.root / "gates" / "2026-11-20-G4-R1.json").write_text('{"x": 1}', encoding="utf-8")  # edited
        self.assertIn("not committed", RS.problem(self.root))
        git(self.root, "checkout", "-q", "--", "gates")
        (self.root / "gates" / "2026-11-20-G4-R1.json").unlink()                                   # deleted
        self.assertIn("not committed", RS.problem(self.root))

    def test_records_hidden_from_git_are_refused(self):
        self.push()
        (self.root / ".git" / "info" / "exclude").write_text("gates/forged*.json\n", encoding="utf-8")
        (self.root / "gates" / "forged.json").write_text("{}", encoding="utf-8")                  # ignored by a rule
        self.assertIn("not committed", RS.problem(self.root))
        (self.root / "gates" / "forged.json").unlink()
        for flag in ("--skip-worktree", "--assume-unchanged"):
            with self.subTest(flag=flag):
                git(self.root, "update-index", flag, "gates/2026-11-20-G4-R1.json")
                self.assertIn("not to look at gates/2026-11-20-G4-R1.json", RS.problem(self.root))
                git(self.root, "update-index", "--no" + flag[1:], "gates/2026-11-20-G4-R1.json")
        self.assertIsNone(RS.problem(self.root))

    def test_a_local_branch_as_upstream_and_a_record_withdrawn_on_the_remote(self):
        git(self.root, "branch", "shadow")
        git(self.root, "branch", "-u", "shadow")                     # upstream that is not on a remote
        self.assertIn("no upstream on the shared remote", RS.problem(self.root))
        self.push()
        other = self.base / "other"
        git(self.base, "clone", "-q", "-b", "main", str(self.remote), str(other))
        repo(other)
        git(other, "rm", "-q", "gates/2026-11-20-G4-R1.json")
        git(other, "commit", "-q", "-m", "withdraw G4")
        git(other, "push", "-q")
        git(self.root, "fetch", "-q")
        self.assertIn("1 commit(s) with gate records this copy does not have — git pull", RS.problem(self.root))

    def test_a_commit_elsewhere_does_not_count_and_a_folder_without_git_is_refused(self):
        self.push()
        (self.root / "README.md").write_text("y", encoding="utf-8")
        git(self.root, "commit", "-q", "-am", "docs only")
        self.assertIsNone(RS.problem(self.root))                  # a commit outside gates/ need not be pushed first
        plain = self.base / "plain"
        plain.mkdir()
        self.assertIn("does not see a work tree", RS.problem(plain))

    def test_git_failures_are_refusals_with_the_reason(self):
        self.push()
        real = RS._git
        def failing(sub):
            def fake(root, *args):
                return (1, "boom") if args[0] == sub else real(root, *args)
            return fake
        with mock.patch.object(RS, "_git", failing("status")):
            self.assertIn("git status of gates/ failed (boom)", RS.problem(self.root))
        with mock.patch.object(RS, "_git", failing("rev-list")):
            self.assertIn("git cannot compare with origin/main (boom)", RS.problem(self.root))

    def test_records_must_be_those_of_the_reviewed_main_on_the_remote(self):
        # Nam 2026-11-21 "Kiểm soát ngoài máy": a record pushed on a branch is not reviewed until it is merged into main
        self.push()
        git(self.root, "checkout", "-q", "-b", "release")
        (self.root / "gates" / "2026-11-21-G4-R2.json").write_text("{}", encoding="utf-8")
        git(self.root, "add", "gates")
        git(self.root, "commit", "-q", "-m", "G4 R2")
        git(self.root, "push", "-q", "-u", "origin", "release")
        why = RS.problem(self.root)
        self.assertIn("1 gate record(s) differ from the reviewed main of", why)
        self.assertIn("gates/2026-11-21-G4-R2.json", why)
        # a local origin/main moved by hand does not count: main is read from the remote itself
        git(self.root, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.assertIn("differ from the reviewed main", RS.problem(self.root))
        git(self.root, "push", "-q", "origin", "release:main")            # merged (the review happens on the remote)
        self.assertIsNone(RS.problem(self.root))
        self.assertIn("gate records match main of", RS.checked_against(self.root))

    def unreviewed_g4(self) -> None:
        """main pushed; then a G4 committed on a branch that is pushed but not merged into main."""
        self.push()
        git(self.root, "checkout", "-q", "-b", "release")
        (self.root / "gates" / "2026-11-21-G4-R2.json").write_text("{}", encoding="utf-8")
        git(self.root, "add", "gates")
        git(self.root, "commit", "-q", "-m", "G4 R2")
        git(self.root, "push", "-q", "-u", "origin", "release")

    def test_only_the_exact_main_ref_counts(self):
        # review cycle 1 round 2, C1: ls-remote matches the end of ref names, so a branch a/refs/heads/main was taken
        self.unreviewed_g4()
        git(self.root, "push", "-q", "origin", "HEAD:refs/heads/a/refs/heads/main")
        self.assertIn("differ from the reviewed main", RS.problem(self.root))

    def test_local_git_state_does_not_make_unreviewed_records_pass(self):
        # review cycle 1 round 2, H1: replace refs, a redirected upload-pack, a clean filter, a case-variant folder
        self.unreviewed_g4()
        main = git(self.root, "rev-parse", "origin/main")
        git(self.root, "replace", main, "HEAD")                            # main's commit shown as this one
        self.assertIn("differ from the reviewed main", RS.problem(self.root))
        git(self.root, "replace", "-d", main)
        git(self.root, "config", "remote.origin.uploadpack", "git-upload-pack ../elsewhere.git")
        self.assertIn("git settings redirect the remote (remote.origin.uploadpack)", RS.problem(self.root))
        git(self.root, "config", "--unset", "remote.origin.uploadpack")
        git(self.root, "config", "url.../elsewhere.git.insteadOf", str(self.remote))
        self.assertIn("url.", RS.problem(self.root))
        git(self.root, "config", "--remove-section", "url.../elsewhere.git")
        git(self.root, "push", "-q", "origin", "release:main")             # reviewed and merged
        self.assertIsNone(RS.problem(self.root))
        # a clean filter hides an edit on disk from git status: the bytes on disk are compared with main's blob
        (self.root / ".git" / "info").mkdir(exist_ok=True)
        (self.root / ".git" / "info" / "attributes").write_text("gates/** filter=keep\n", encoding="utf-8")
        git(self.root, "config", "filter.keep.clean", "git show HEAD:gates/2026-11-21-G4-R2.json")
        (self.root / "gates" / "2026-11-21-G4-R2.json").write_text('{"decision": "approved"}', encoding="utf-8")
        # (whether git status still sees it depends on the platform's stat cache; the main comparison never asks git)
        self.assertIn("2026-11-21-G4-R2.json", RS.reviewed_problem(self.root, "refs/remotes/origin/release"))

    def test_a_record_on_disk_that_main_lacks_is_refused_whatever_git_shows(self):
        # H1 (case-variant path): a file under gates/ that git does not list there still is a record pls reads
        self.push()
        (self.root / ".git" / "info").mkdir(exist_ok=True)
        (self.root / ".git" / "info" / "exclude").write_text("", encoding="utf-8")
        extra = self.root / "gates" / "2026-11-21-G4-R9.json"
        extra.write_text("{}", encoding="utf-8")
        self.assertIn("2026-11-21-G4-R9.json", RS.reviewed_problem(self.root, "refs/remotes/origin/main"))

    def test_a_stg_role_lowered_to_dev_counts_only_once_reviewed_into_main(self):
        # review cycle 1 round 2, H2: a local role record stg → dev (and the file edited) skipped every stg check
        import json
        import time
        import pls_profile_records as PR
        (self.root / "CLAUDE.md").write_text("| Item | Value |\n|---|---|\n| Approvers | G1, G4: Nam |\n", encoding="utf-8")
        envs = {"envs": {"stg": {"role": "stg", "sites": {}}}}
        (self.root / "environments.json").write_text(json.dumps(envs), encoding="utf-8")
        PR.set_field(self.root, PR.ROLE, "stg", "Nam", "stg is the customer's staging", env="stg")
        git(self.root, "add", ".")
        git(self.root, "commit", "-q", "-m", "stg role")
        self.push()
        time.sleep(1.1)                                                    # a later instant for the next record
        PR.set_field(self.root, PR.ROLE, "dev", "Nam", "make it dev", env="stg")
        envs["envs"]["stg"]["role"] = "dev"
        (self.root / "environments.json").write_text(json.dumps(envs), encoding="utf-8")
        with self.assertRaises(pls.Fail) as ctx:
            pls.env_conf(self.root, "stg")
        self.assertIn("stg has the role 'stg' on the reviewed main", str(ctx.exception))
        # removing the stg record instead of adding a dev one is refused the same way (review cycle 2, F2)
        for f in (self.root / "gates" / "profile").glob("*role-stg*.json"):
            f.unlink()
        with self.assertRaises(pls.Fail):
            pls.env_conf(self.root, "stg")
        git(self.root, "checkout", "-q", "--", "gates")
        PR.set_field(self.root, PR.ROLE, "dev", "Nam", "make it dev", env="stg")
        git(self.root, "add", ".")
        git(self.root, "commit", "-q", "-m", "stg lowered to dev")
        git(self.root, "push", "-q")                                       # on main: reviewed (in a real project, by PR)
        self.assertEqual(pls.env_conf(self.root, "stg")["role"], "dev")

    def test_a_fresh_clone_with_crlf_checkout_matches_main(self):
        # review cycle 2, F1: git for Windows (core.autocrlf=true) checks multi-line records out with CRLF
        record = self.root / "gates" / "2026-11-21-G4-R3.json"
        record.write_text('{\n  "gate": "G4",\n  "decision": "approved"\n}\n', encoding="utf-8", newline="\n")
        git(self.root, "add", "gates")
        git(self.root, "commit", "-q", "-m", "G4 R3")
        self.push()
        clone = self.base / "release-clone"
        git(self.base, "-c", "core.autocrlf=true", "clone", "-q", "-b", "main", "-c", "core.autocrlf=true", str(self.remote), str(clone))
        copy = clone / "gates" / "2026-11-21-G4-R3.json"
        self.assertIn(b"\r\n", copy.read_bytes())
        self.assertIsNone(RS.problem(clone))
        copy.write_text('{\n  "gate": "G4",\n  "decision": "rejected"\n}\n', encoding="utf-8")
        self.assertIn("2026-11-21-G4-R3.json", RS.reviewed_problem(clone, "refs/remotes/origin/main"))

    def test_a_remote_without_main_or_a_main_not_fetched_is_refused(self):
        git(self.root, "branch", "-m", "work")
        git(self.root, "push", "-q", "-u", "origin", "work")
        self.assertIn("cannot read main of the shared remote", RS.problem(self.root))
        other = self.base / "other"
        git(self.base, "clone", "-q", "-b", "work", str(self.remote), str(other))
        repo(other)
        (other / "README.md").write_text("z", encoding="utf-8")
        git(other, "commit", "-q", "-am", "main elsewhere")
        git(other, "push", "-q", "origin", "work:main")                  # main moved; this copy has not fetched it
        self.assertIn("which this copy does not have — git fetch", RS.problem(self.root))
        git(self.root, "fetch", "-q")
        self.assertIsNone(RS.problem(self.root))

    def test_the_check_refuses_until_the_records_are_shared(self):
        with self.assertRaises(H.TransportError) as ctx:
            pls.records_shared_or_refuse(self.root)
        self.assertIn("REFUSED: the branch has no upstream", str(ctx.exception))
        self.push()
        pls.records_shared_or_refuse(self.root)                    # shared: no refusal


if __name__ == "__main__":
    unittest.main()
