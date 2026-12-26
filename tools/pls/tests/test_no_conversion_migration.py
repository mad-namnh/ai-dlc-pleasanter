"""A `no_conversion` migration folder (ADR-0004): a data-impacting release on a site that holds records, where the
approved design converts no value. Nothing is sent; the G2-approved DES is the decision and a backup equal to the live
records is the way back. Fake Pleasanter on 127.0.0.1 only."""
import contextlib
import io
import json
import os
import unittest
from unittest import mock

import pls
from person_at_terminal import setUpModule, tearDownModule, types_the_confirmation  # noqa: F401 — the person confirms each decision
import pls_gate as GT
import pls_http as H
import pls_migrate as MI
import pls_no_conversion as NC
import test_gate as TG
import test_http as TH
import test_migrate_over_http as TM
import test_package_and_verify as TP
import test_pls as TPLS

MIG = TM.MIG
DES = """---
id: DES-9
status: awaiting G2
reqs: [REQ-1]
classification: {cls}
elements:
  - id: E1
    site: {site}
    setting: column ClassB removed
    req: REQ-1
    rung: 1
---
# DES-9

No value is converted.
"""
PROFILE = "| Item | Value |\n|---|---|\n| Approvers | Nam (G1, G2, G3, G4) |\n"


def approve(root, site="equipment", cls="data-impacting", decision="approved"):
    d = root / "design/decisions"
    d.mkdir(parents=True, exist_ok=True)
    (d / "DES-9-x.md").write_text(DES.format(site=site, cls=cls), encoding="utf-8")
    if not (root / "CLAUDE.md").exists():
        (root / "CLAUDE.md").write_text(PROFILE, encoding="utf-8")
    GT.record(root, "G2", decision, "Nam", "the design is approved", ["DES-9"], [], "2026-12-26")


def folder(root, site="equipment", mig=MIG, **over):
    doc = {"site": site, "no_conversion": {"design": "DES-9", "reason": "the values stay hidden in the slot"}, "data": []}
    doc.update(over)
    (root / mig / "backup").mkdir(parents=True, exist_ok=True)
    (root / mig / "migration.json").write_text(json.dumps(doc), encoding="utf-8")


@mock.patch("pls_records_shared.problem", new=lambda root: None)
class NoConversionOverHttp(unittest.TestCase):
    tearDown = TH.HttpTest.tearDown
    plan_json = TM.MigrateTest.plan_json
    writes = TM.MigrateTest.writes
    bulk = TM.MigrateTest.bulk

    def setUp(self):
        TH.HttpTest.setUp(self)
        TH.HttpTest.plan(self)
        approve(self.r)
        folder(self.r)
        for i in (1, 2):
            self.fake.records[i] = {"site": TH.EQ, "ResultId": i, "ClassA": f"E-{i}", "ClassB": "secret value"}
        self.set_migrations([MIG])
        self.backup()

    def set_migrations(self, migs):
        plan = dict(self.plan_json(), classification="data-impacting", migration=migs)
        for s in plan["sites"]:
            plan["per_site"][s].update(payload_file=f"payload-{s}.json", classification={
                "classification": "data-impacting" if s == "equipment" else "config-only"})
        (self.r / "releases/R-1/plan.json").write_text(json.dumps(plan), encoding="utf-8")

    def backup(self, name="b1", site=TH.EQ, when=None):
        recs = [dict(x) for x in self.fake.records.values() if x["site"] == site]
        p = self.r / MIG / "backup" / f"{name}.json"
        p.write_text(json.dumps({"site_id": site, "count": len(recs), "records": recs}), encoding="utf-8")
        if when:
            os.utime(p, (when, when))

    def run_pls(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = pls.main(list(args))
        return rc, out.getvalue()

    def refused(self, cmd, text, rc=2):
        n = len(self.fake.calls)
        got, out = self.run_pls(cmd, "R-1", "--yes")
        self.assertEqual((got, self.writes(n)), (rc, []), out)
        self.assertIn(text, out)
        self.assertNotIn("secret value", out)
        self.assertEqual(self.plan_json()["status"], "planned")
        return out

    def test_a_backup_equal_to_the_site_lets_apply_run_and_nothing_is_sent(self):
        self.refused("apply", "have not run")
        n = len(self.fake.calls)
        rc, out = self.run_pls("migrate", "R-1", "--yes")
        self.assertEqual((rc, self.writes(n)), (0, []), out)
        run = self.plan_json()["migrations_run"][-1]
        self.assertEqual((run["status"], run["no_conversion"], run["design"], run["approved_by"], run["records_read"], run["backup"]),
                         ("migrated", True, "DES-9", "Nam", 2, "b1.json"))
        self.run_pls("apply", "R-1", "--yes")
        self.assertTrue([p for p in self.writes(n) if p.endswith("/updatesite")])
        self.assertEqual(self.bulk(n), [])

    def test_a_backup_that_is_not_the_site_as_it_is_now_is_refused(self):
        cases = {"changed: 1 in ClassB": lambda: self.fake.records[1].update(ClassB="secret value 2"),
                 "not in the backup: 3": lambda: self.fake.records.update({3: {"site": TH.EQ, "ResultId": 3}}),
                 "only in the backup: 2": lambda: self.fake.records.pop(2)}
        kept = {k: dict(v) for k, v in self.fake.records.items()}
        for text, change in cases.items():
            with self.subTest(text):
                self.fake.records = {k: dict(v) for k, v in kept.items()}
                change()
                self.refused("migrate", text, rc=1)
                self.assertEqual(self.plan_json()["migrations_run"][-1]["status"], "failed")
                self.refused("apply", "have not run")

    def test_a_backup_of_another_site_or_an_unreadable_file_proves_nothing(self):
        p = self.r / MIG / "backup/b1.json"
        for text in (json.dumps({"site_id": TH.LO, "records": []}), "{not json", json.dumps([1])):
            p.write_text(text, encoding="utf-8")
            self.refused("migrate", "holds no pls backup of site", rc=1)

    def test_an_incomplete_backup_or_live_read_is_refused(self):
        rec = {"ResultId": 1}
        live = {"records": [rec]}
        for bad in ([rec, rec], [{"ClassA": "x"}], None):
            (self.r / MIG / "backup/b1.json").write_text(json.dumps({"site_id": 5, "records": bad}), encoding="utf-8")
            self.assertIn("cannot be compared", NC.backup_problem(self.r / MIG, 5, live)[0])
            self.assertIn("could not be read completely", NC.backup_problem(self.r / MIG, 5, {"records": bad})[0])

    def test_issues_sites_are_compared_by_issue_id_and_long_lists_are_cut(self):
        recs = [{"IssueId": i} for i in range(1, 9)]
        (self.r / MIG / "backup/b1.json").write_text(json.dumps({"site_id": 5, "records": []}), encoding="utf-8")
        self.assertIn("1, 2, 3, 4, 5 … (8)", NC.backup_problem(self.r / MIG, 5, {"records": recs})[0])
        (self.r / MIG / "backup/b2.json").write_text(json.dumps({"site_id": 5, "records": recs[::-1]}), encoding="utf-8")
        self.assertEqual(NC.backup_problem(self.r / MIG, 5, {"records": recs}), (None, "b2.json"))   # order is no difference

    def test_a_record_changed_between_migrate_and_apply_stops_apply_until_a_new_backup(self):
        self.assertEqual(self.run_pls("migrate", "R-1", "--yes")[0], 0)
        self.fake.records[1]["ClassB"] = "secret value 2"
        self.refused("apply", "take a new backup")
        self.backup("b2", when=4_000_000_000)
        rc, out = self.run_pls("migrate", "R-1", "--yes")                       # checked again, never a dead end
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.plan_json()["migrations_run"][-1]["backup"], "b2.json")
        n = len(self.fake.calls)
        self.run_pls("apply", "R-1", "--yes")
        self.assertTrue(self.writes(n))

    def test_the_newest_backup_names_the_difference(self):
        self.backup("a-new", when=4_000_000_000)
        self.fake.records.pop(2)
        self.assertIn("a-new.json", self.refused("migrate", "only in the backup: 2", rc=1))

    def test_a_failed_read_is_recorded_and_may_run_again(self):
        with mock.patch.object(H.Client, "backup_records", side_effect=H.TransportError("HTTP 500")):
            self.refused("migrate", "could not read the site to compare", rc=1)
        self.assertEqual(self.run_pls("migrate", "R-1", "--yes")[0], 0)

    def test_apply_refuses_when_the_design_or_the_folder_changed_after_migrate(self):
        self.assertEqual(self.run_pls("migrate", "R-1", "--yes")[0], 0)
        p = self.r / "design/decisions/DES-9-x.md"
        p.write_text(p.read_text(encoding="utf-8") + "edited\n", encoding="utf-8")
        self.refused("apply", "changed since its G2 approval")
        approve(self.r)
        (self.r / MIG / "dry-run.md").write_text("x\n", encoding="utf-8")
        (self.r / MIG / "migration.json").write_text(json.dumps(
            {"site": "equipment", "keys": ["ClassA"], "data": [{"ClassA": "E-1"}], "rollback": {"data": []}}), encoding="utf-8")
        self.refused("apply", "is not the no_conversion folder pls migrate checked")

    def test_the_decision_must_be_a_standing_g2_approval_that_names_the_site(self):
        approve(self.r, site="loans")
        self.refused("migrate", "has no element for site 'equipment'")
        approve(self.r, cls="config-only")
        self.refused("migrate", "not classified data-impacting")
        approve(self.r, decision="rejected")
        self.refused("migrate", "not approved at G2")
        folder(self.r, no_conversion={"design": "DES-77", "reason": "x"})
        self.refused("migrate", "no document design/decisions/DES-77")

    def test_a_g2_record_by_someone_who_is_no_approver_is_not_a_decision(self):
        p = max((self.r / "gates").glob("*G2*.json"))
        rec = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(self.run_pls("migrate", "R-1", "--yes")[0], 0)
        p.write_text(json.dumps(dict(rec, approver="Eve")), encoding="utf-8")
        self.refused("migrate", "'Eve' is not an approver")
        self.refused("apply", "'Eve' is not an approver")

    def test_the_reason_is_shown_before_the_person_confirms_and_kept_in_the_plan(self):
        rc, out = self.run_pls("migrate", "R-1")                                  # no terminal: asked, not run
        self.assertNotEqual(rc, 0)
        self.assertIn("DES-9 (G2 Nam) converts no value: the values stay hidden in the slot", out)
        self.assertIn("DES-9 (G2 Nam) converts no value: the values stay", self.run_pls("migrate", "R-1", "--yes")[1])
        self.assertEqual(self.plan_json()["migrations_run"][-1]["reason"], "the values stay hidden in the slot")

    def test_a_folder_edited_after_the_plan_must_still_cover_the_impacted_site(self):
        self.assertEqual(self.run_pls("migrate", "R-1", "--yes")[0], 0)
        approve(self.r, site="loans")
        folder(self.r, site="loans")
        self.backup("b1", site=TH.LO)
        for cmd in ("migrate", "apply"):
            self.assertIn("data-impacting site 'equipment' has no migration folder",
                          self.refused(cmd, "names site 'loans', which has no data-impacting change"))

    def test_a_malformed_or_mixed_declaration_is_refused_and_never_read_as_another_kind(self):
        ok = {"design": "DES-9", "reason": "x"}
        cases = [({"no_conversion": True}, "needs \"design\""), ({"no_conversion": {"design": "DES-9", "reason": " "}}, "needs \"design\""),
                 ({"no_conversion": ok, "nothing_to_convert": True}, "cannot be combined with nothing_to_convert"),
                 ({"no_conversion": ok, "data": [{"ClassA": "E-1"}], "keys": ["ClassA"]}, "\"data\" must be []"),
                 ({"no_conversion": None, "keys": ["ClassA"], "data": [{"ClassA": "E-1"}], "rollback": {"data": []}}, "must be []"),
                 ({"no_conversion": ok, "Data": [], "note": "x"}, "cannot be combined with Data, note"),
                 ({"site": ["equipment"]}, "not a name")]
        for over, text in cases:
            with self.subTest(text, over=over):
                folder(self.r, **over)
                self.assertTrue([x for x in pls.migration_problems(self.r, [MIG]) if text in x])
                self.refused("migrate", text)

    def test_the_backup_stays_required_and_the_dry_run_is_not(self):
        self.assertEqual(pls.migration_problems(self.r, [MIG]), [])
        (self.r / MIG / "backup/b1.json").unlink()
        self.assertEqual(pls.migration_problems(self.r, [MIG]), [f"{MIG}/backup/ is empty"])
        (self.r / MIG / "backup").rmdir()
        self.assertEqual(pls.migration_problems(self.r, [MIG]), [f"{MIG}/backup is missing"])

    def test_rollback_has_nothing_to_send(self):
        self.assertEqual(self.run_pls("migrate", "R-1", "--yes")[0], 0)
        n = len(self.fake.calls)
        rc, out = self.run_pls("migrate", "R-1", "--rollback", "--yes")
        self.assertEqual((rc, self.writes(n)), (2, []))
        self.assertIn("nothing to roll back", out)
        with self.assertRaisesRegex(MI.MigrateError, "nothing to roll back"):
            MI.load(self.r, MIG, True)

    def test_a_conversion_in_the_same_release_is_still_sent_only_once(self):
        d2 = self.r / "migrations/m2"
        (d2 / "backup").mkdir(parents=True)
        (d2 / "backup/r.json").write_text("{}", encoding="utf-8")
        (d2 / "dry-run.md").write_text("ok\n", encoding="utf-8")
        (d2 / "migration.json").write_text(json.dumps({"site": "loans", "keys": ["ClassA"], "data": [{"ClassA": "L-1"}],
                                                       "rollback": {"data": [{"ClassA": "L-1"}]}}), encoding="utf-8")
        self.set_migrations([MIG, "migrations/m2"])
        self.assertEqual(self.run_pls("migrate", "R-1", "--yes")[0], 0)
        rc, out = self.run_pls("migrate", "R-1", "--yes")
        self.assertEqual((rc, len(self.bulk())), (0, 1), out)
        self.assertIn("never sent twice", out)
        approve(self.r, decision="rejected")                                      # the way back stays open
        rc, out = self.run_pls("migrate", "R-1", "--rollback", "--yes")
        self.assertEqual((rc, len(self.bulk())), (0, 2), out)

    def test_a_read_below_the_total_is_refused_and_short_pages_are_followed(self):
        client = H.Client(self.url, "K-ADMIN")
        rows = [{"ResultId": i} for i in range(1, 251)]

        def server(cap, held=250):
            return lambda path, body: (200, {"Response": {"Data": rows[:held][body["Offset"]:][:cap], "TotalCount": 250}}, "")
        for cap in (100, 200, 500):
            with mock.patch.object(client, "call", side_effect=server(cap)):
                self.assertEqual(client.backup_records(1)["records"], rows)
        with mock.patch.object(client, "call", side_effect=server(100, held=120)):
            with self.assertRaisesRegex(H.TransportError, "only 120 of 250"):
                client.backup_records(1)
        for last in ({"Data": [], "TotalCount": 0}, {"Data": []}):               # the empty last page forgets the total
            pages = [(200, {"Response": {"Data": rows[:240], "TotalCount": 250}}, ""), (200, {"Response": last}, "")]
            with mock.patch.object(client, "call", side_effect=pages):
                with self.assertRaisesRegex(H.TransportError, "only 240 of 250"):
                    client.backup_records(1)


class NoConversionAtPlanTime(unittest.TestCase):
    setUp = TPLS.PlsTest.setUp
    tearDown = TPLS.PlsTest.tearDown
    printed = TPLS.PlsTest.printed
    unpack_dev = TPLS.PlsTest.unpack_dev
    _two_sites = TPLS.PlsTest._two_sites

    def test_never_for_production_only_for_an_impacted_site_and_every_impacted_site_is_covered(self):
        folder(self.r, site="a", mig="nc")
        self.assertEqual(pls.no_conversion_problems(self.r, ["nc"], {"a"}, "dev"), [])
        self.assertIn("not allowed for production", pls.no_conversion_problems(self.r, ["nc"], {"a"}, "prod")[0])
        self.assertIn("no data-impacting change", pls.no_conversion_problems(self.r, ["nc"], set(), "dev")[0])
        self.assertEqual(len(pls.no_conversion_problems(self.r, ["nc"], {"a", "b"}, "dev")), 1)
        self.assertIn("site 'b' has no migration folder", pls.no_conversion_problems(self.r, ["nc"], {"a", "b"}, "dev")[0])
        folder(self.r, site="b", mig="ntc", nothing_to_convert=True)
        p = self.r / "ntc/migration.json"
        p.write_text(json.dumps({"site": "b", "nothing_to_convert": True, "data": []}), encoding="utf-8")
        self.assertEqual(pls.no_conversion_problems(self.r, ["nc", "ntc"], {"a", "b"}, "dev"), [])
        self.assertEqual(pls.no_conversion_problems(self.r, ["ntc"], {"a", "b"}, "dev"), [])      # the other kinds as before
        p.write_text("{not json", encoding="utf-8")
        self.assertIn("not readable JSON", pls.no_conversion_problems(self.r, ["ntc"], {"b"}, "dev")[0])

    def data_impacting(self, site="a"):
        """config/a and config/b change so that each site named removes a column of stg."""
        sa, sb = self._two_sites()
        for s, f in (("a", sa), ("b", sb)):
            if s in site:
                d = json.loads(f.read_text(encoding="utf-8"))
                d["Response"]["Data"]["SiteSettings"]["Columns"].append({"ColumnName": "ClassZ", "LabelText": "Old"})
                f.write_text(json.dumps(d), encoding="utf-8")
        led = self.r / "design/slot-ledger.json"
        doc = json.loads(led.read_text(encoding="utf-8"))
        for s in "ab":
            doc[s]["ClassZ"] = {"label": "Old", "status": "retired"}
        led.write_text(json.dumps(doc), encoding="utf-8")
        TPLS.approve_g3()
        return sa, sb

    def test_the_commands_accept_an_approved_declaration_and_keep_it_in_the_plan(self):
        sa, sb = self.data_impacting()
        approve(self.r, site="a")
        folder(self.r, site="a", mig="nc")
        (self.r / "nc/backup/b.json").write_text(json.dumps({"site_id": 201, "records": []}), encoding="utf-8")
        both = ["release-plan", "--env", "stg", "--release", "R1", "--export", f"a={sa}", "--export", f"b={sb}"]
        rc, out = self.printed(both)
        self.assertEqual(rc, 1)
        self.assertIn("data-impacting change without --migration DIR", out)
        rc, out = self.printed(both + ["--migration", "nc"])
        self.assertEqual(rc, 0, out)
        plan = json.loads((self.r / "releases/R1/plan.json").read_text(encoding="utf-8"))
        self.assertEqual((plan["classification"], plan["migration"]), ("data-impacting", ["nc"]))
        rc, out = self.printed(["plan", str(sa), "--env", "stg", "--site", "a", "--release", "R1", "--migration", "nc"])
        self.assertEqual(rc, 0, out)

    def test_a_production_plan_refuses_it(self):
        sa, sb = self.data_impacting()
        approve(self.r, site="a")
        folder(self.r, site="a", mig="nc")
        (self.r / "nc/backup/b.json").write_text("{}", encoding="utf-8")
        p = self.r / "environments.json"
        envs = json.loads(p.read_text(encoding="utf-8"))
        envs["envs"]["stg"]["role"] = "prod"
        p.write_text(json.dumps(envs), encoding="utf-8")
        for args in (["release-plan", "--export", f"a={sa}", "--export", f"b={sb}"], ["plan", str(sa), "--site", "a"]):
            rc, out = self.printed([*args, "--env", "stg", "--release", "R1", "--migration", "nc"])
            self.assertEqual(rc, 1, out)
            self.assertIn("a no_conversion migration is not allowed for production", out)
        self.assertFalse((self.r / "releases/R1/plan.json").exists())

    def test_the_commands_refuse_and_write_nothing(self):
        sa, sb = self.data_impacting("ab")
        approve(self.r, site="a")
        folder(self.r, site="a", mig="nc")
        (self.r / "nc/backup/b.json").write_text(json.dumps({"site_id": 201, "records": []}), encoding="utf-8")
        both = ["release-plan", "--env", "stg", "--release", "R1", "--export", f"a={sa}", "--export", f"b={sb}", "--migration", "nc"]
        rc, out = self.printed(both)
        self.assertEqual(rc, 1)
        self.assertIn("data-impacting site 'b' has no migration folder", out)
        self.assertIn("release plan REFUSED: no_conversion migration not allowed here", out)
        rc, out = self.printed(["plan", str(sb), "--env", "stg", "--site", "b", "--release", "R1", "--migration", "nc"])
        self.assertEqual(rc, 1)
        self.assertIn("plan REFUSED: no_conversion migration not allowed here", out)
        approve(self.r, site="a", decision="rejected")
        rc, out = self.printed(both)
        self.assertEqual(rc, 1)
        self.assertIn("MIGRATION nc: DES-9: not approved at G2", out)
        self.assertFalse((self.r / "releases/R1/plan.json").exists())


@mock.patch("pls_records_shared.problem", new=lambda root: None)
class NoConversionOnStg(unittest.TestCase):
    setUp = TH.HttpTest.setUp
    tearDown = TH.HttpTest.tearDown
    plan = TH.HttpTest.plan
    stg = TG.StgWriteTest.stg
    g4 = TP.PackageTest.g4

    @types_the_confirmation
    def test_a_new_backup_after_g4_keeps_the_approval(self):
        self.stg()
        (self.r / "CLAUDE.md").write_text(PROFILE, encoding="utf-8")
        approve(self.r)
        folder(self.r)
        self.fake.records[1] = {"site": TH.EQ, "ResultId": 1, "ClassA": "new"}
        p = self.r / "releases" / TP.R / "plan.json"
        plan = json.loads(p.read_text(encoding="utf-8"))
        plan.update(migration=[MIG])
        plan["per_site"]["equipment"]["classification"] = {"classification": "data-impacting"}
        p.write_text(json.dumps(plan), encoding="utf-8")
        b = self.r / MIG / "backup/b1.json"
        b.write_text(json.dumps({"site_id": TH.EQ, "records": []}), encoding="utf-8")
        self.g4()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pls.main(["migrate", TP.R]), 1)
            b.write_text(json.dumps({"site_id": TH.EQ, "records": [self.fake.records[1]]}), encoding="utf-8")
            self.assertEqual(pls.main(["migrate", TP.R]), 0)

    def test_a_no_conversion_migration_is_never_packaged(self):
        self.stg()
        for over in ({}, {"no_conversion": None}):                                # malformed: refused all the same
            folder(self.r, **over)
            p = self.r / "releases" / TP.R / "plan.json"
            p.write_text(json.dumps(dict(json.loads(p.read_text(encoding="utf-8")), migration=[MIG])), encoding="utf-8")
            self.g4()
            with self.assertRaisesRegex(Exception, "is a no_conversion migration"):
                pls.main(["package", TP.R])
            self.assertFalse((self.r / "dist").exists())


if __name__ == "__main__":
    unittest.main()
