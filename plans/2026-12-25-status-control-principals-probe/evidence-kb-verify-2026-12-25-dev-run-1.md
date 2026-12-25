# Evidence — D53, first run on MADLAB dev, 2026-12-25 (run by Nam)

Source: `ops/kb-verify/2026-12-25-dev.{md,json}` of the trial project `pls-trial-store-promo` (written 21:14; it replaced the earlier report of the same day). Pleasanter 1.5.2.0, build 201520, schema 1.017. Result 21/26 entries verified (26/31 probes pass). Only probe-site data appears below.

**D53 status-control-principals — error** (the probe could not run to its end: no verdict on the entry).

Observed:
- Save HTTP 200; every `expect_stored` check ok: control 1 `Status` 100, `ReadOnly` true, `Groups` [one id]; control 2 `Status` -1, `ReadOnly` true, `Disabled` true, `ColumnHash` {"ClassA": "ReadOnly"}, `View.ColumnFilterHash` {"Status": "[\"100\"]"}, `Groups` [two ids, order as sent], `Users` [administrator's id]; control 3 `Disabled` true, `Groups` [one id].
- First step, API create by the administrator without `Status`: **HTTP 403**, message この操作を行うための権限がありません。, the returned Id is the site's own. No record was created; no later step ran.
- Teardown HTTP 200; the site was deleted.

Not observed: whether a control applies to the named group only; that a disabled control does not apply.

Explanation (source-derived, not shown by this run): a record created without `Status` is in 100; control 1 is `ReadOnly` on 100; `StatusControl.Accessable` returns true for a privileged user whoever is named, and also for a member of the named group. Which of the two holds for the administrator here was not checked. D42 expects (source-derived, not probed) that an API create or update into a whole-record read-only status is refused.

Other entries as in the earlier run of the day: D40, D41a, D46 fail; D49 observed; the rest pass, D52 included.
