# Evidence — D53, second run on MADLAB dev, 2026-12-25 (run by Nam)

Source: `ops/kb-verify/2026-12-25-dev.{md,json}` of the trial project `pls-trial-store-promo` (written 21:45; it replaced the report of the first run). Pleasanter 1.5.2.0, build 201520, schema 1.017. The framework folder was at `bf4eeaa` with a clean tree when the result was read (not recorded in the report). Result 22/26 entries verified (27/31 probes pass). Only probe-site data appears below.

**D53 status-control-principals — pass.** One test user per role; both roles at site permission 5 (Read + Update).
- Save HTTP 200; every `expect_stored` check ok, as in the first run: control 1 `Status` 100, `ReadOnly` true, `Groups` [promo]; control 2 `Status` -1, `ReadOnly` true, `Disabled` true, `ColumnHash` {"ClassA": "ReadOnly"}, `View.ColumnFilterHash` {"Status": "[\"100\"]"}, `Groups` [accounting, promo], `Users` [administrator]; control 3 `Disabled` true, `Groups` [accounting].
- Administrator creates in 900 → created, Status 900 read back.
- `accounting` updates Status to 100 → HTTP 200, Status 100 read back; `accounting` updates the title in 100 → HTTP 200.
- `promo` updates the title in 100 → **HTTP 403**; the title is still the one `accounting` wrote.
- `promo` updates Status to 900 → HTTP 200; `promo` updates the title in 900 → HTTP 200; Status 900 and the new title read back.
- Teardown HTTP 200; site deleted.

Shown: an enabled whole-record read-only control naming a group binds that group's user and not the other group's; disabled control 3 (no View, any status, naming `accounting`) did not apply.
Not shown: `Depts` (never sent); an enabled control naming `Users` (stored shape only); that control 2 is off because of `Disabled` (it also has a View); `Status` -1 or a View on an enabled control; the screen and per-column states; Results sites.

Failing as before, nothing new: D40, D41a, D46. D49 observed. Every other entry passed.
