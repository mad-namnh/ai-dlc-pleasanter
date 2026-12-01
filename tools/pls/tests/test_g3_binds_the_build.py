"""A G3 approval binds the build it approved: `pls gate G3` stores a digest of config/, and release-plan outside dev
refuses when config/ changed after G3 — the designs were compared with another build (TD-71)."""
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent))
import pls  # noqa: E402
from person_at_terminal import setUpModule, tearDownModule  # noqa: E402,F401 — the person confirms each decision
import pls_gate as GT  # noqa: E402
import test_pls as TP  # noqa: E402 — a module, so its test class is not collected twice


def run(argv):
    """(exit code or the refusal text, everything printed)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            rc = pls.main(argv)
        except pls.Fail as ex:
            rc = f"Fail: {ex}"
    return rc, out.getvalue()


class G3BindsTheBuildTest(unittest.TestCase):
    setUp, tearDown = TP.PlsTest.setUp, TP.PlsTest.tearDown
    unpack_dev, _two_sites = TP.PlsTest.unpack_dev, TP.PlsTest._two_sites

    def plan(self, sa, sb, release="R1"):
        return run(["release-plan", "--env", "stg", "--release", release, "--export", f"a={sa}", "--export", f"b={sb}"])

    def edit_site_a(self, change):
        f = self.r / "config/a/site.json"
        s = json.loads(f.read_text(encoding="utf-8"))
        change(s)
        f.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")

    def test_an_approval_stores_the_digest_of_config(self):
        self._two_sites()
        rec = GT.latest(self.r, "G3", release="R1")
        self.assertEqual(rec["decision"], "approved")
        self.assertEqual(rec["bound_build"], GT.build_digest(self.r))
        self.assertEqual(len(rec["bound_build"]), 64)

    def test_a_decision_other_than_approval_binds_nothing(self):
        self._two_sites()
        rc, _ = run(["gate", "G3", "--approver", "Nam", "--release", "R9", "--quote", "not yet",
                     "--decision", "changes-requested"])
        self.assertEqual(rc, 0)
        self.assertNotIn("bound_build", GT.latest(self.r, "G3", release="R9"))

    def test_release_plan_refuses_a_config_change_after_g3_until_g3_is_recorded_again(self):
        sa, sb = self._two_sites()
        self.edit_site_a(lambda s: s["Columns"][0].update(LabelText="relabelled after G3"))
        rc, out = self.plan(sa, sb)
        self.assertEqual(rc, 1, out)
        self.assertIn("config/ changed after the G3 approval of R1", out)
        self.assertIn("record G3 of R1 again", out)
        self.assertFalse((self.r / "releases/R1").exists())
        TP.approve_g3()                                   # the approver approves the build as it is now
        rc, out = self.plan(sa, sb)
        self.assertEqual(rc, 0, out)

    def test_a_new_or_removed_file_under_config_counts_as_a_change(self):
        sa, sb = self._two_sites()
        before = GT.build_digest(self.r)
        extra = self.r / "config/b/server-scripts"
        extra.mkdir(parents=True, exist_ok=True)
        (extra / "late.js").write_text("context.Log('x');", encoding="utf-8")
        self.assertNotEqual(GT.build_digest(self.r), before)
        rc, out = self.plan(sa, sb)
        self.assertEqual(rc, 1, out)
        self.assertIn("config/ changed after the G3 approval of R1", out)
        (extra / "late.js").unlink()
        extra.rmdir()
        self.assertEqual(GT.build_digest(self.r), before)
        self.assertEqual(self.plan(sa, sb)[0], 0)

    def test_line_ends_alone_are_not_a_change(self):
        sa, sb = self._two_sites()
        f = self.r / "config/a/site.json"
        f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))   # a checkout with CRLF
        rc, out = self.plan(sa, sb)
        self.assertEqual(rc, 0, out)

    def test_an_approval_recorded_before_g3_bound_the_build_is_asked_again(self):
        sa, sb = self._two_sites()
        for p in (self.r / "gates").glob("*.json"):       # as written by an earlier pls: no bound_build
            rec = json.loads(p.read_text(encoding="utf-8"))
            rec.pop("bound_build", None)
            p.write_text(json.dumps(rec), encoding="utf-8")
        rc, out = self.plan(sa, sb)
        self.assertEqual(rc, 1, out)
        self.assertIn("was recorded before G3 bound the build", out)
        self.assertFalse((self.r / "releases/R1").exists())

    def test_a_bound_build_of_the_wrong_shape_refuses_every_gate_check(self):
        self._two_sites()
        p = sorted((self.r / "gates").glob("*.json"))[-1]
        rec = json.loads(p.read_text(encoding="utf-8"))
        for bad in (["not", "a", "digest"], "", "abc", "A" * 64):
            with self.subTest(bad=bad):
                rec["bound_build"] = bad
                p.write_text(json.dumps(rec), encoding="utf-8")
                with self.assertRaisesRegex(GT.GateError, "bound_build is not a sha256"):
                    GT.load(self.r)

    def test_dev_plans_do_not_need_g3(self):
        self._two_sites()
        self.edit_site_a(lambda s: s["Columns"][0].update(LabelText="changed on dev"))
        dev = self.r / "dev-a.json"
        dev.write_text(json.dumps(TP.export(101, 102, "http://dev.internal")), encoding="utf-8")
        rc, out = run(["release-plan", "--env", "dev", "--release", "R7", "--export", f"a={dev}",
                       "--export", f"b={self.r / 'dev-b.json'}"])
        self.assertEqual(rc, 0, out)
        self.assertNotIn("G3", out)


if __name__ == "__main__":
    unittest.main()
