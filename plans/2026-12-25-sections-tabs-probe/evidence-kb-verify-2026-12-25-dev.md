# Evidence — kb-verify on MADLAB dev, 2026-12-25 (run by Nam)

Source: `ops/kb-verify/2026-12-25-dev.{md,json}` of the trial project `pls-trial-store-promo` (Pleasanter 1.5.2.0, build 201520, schema 1.017, as recorded for the environment on 2026-11-13; not read again by this run). The framework folder was at `f16e621` (not recorded in the report). Result 21/25 entries verified (26/30 probes pass). Only probe-site data appears below.

**D52 editor-sections-and-tabs — pass** (no teardown). Save HTTP 200; whole values read back equal to what was sent, list order included:
- `Sections`: ids 2, 1, 3; `LabelText`, `AllowExpand` (true, false, true), `Expand` (false, true, true). No further key (no `Hide`).
- `SectionLatestId` 5; `TabLatestId` 4 (both above the highest id in use).
- `Tabs`: ids 3, 1 with `LabelText`.
- `EditorColumnHash`: `General` [ResultId, Title, _Section-2, ClassA, _Section-1, NumA]; `_Tab-1` [_Section-3, ClassB]; `_Tab-3` [Body].
- API: create with `ClassB` "zz-tab" (only on `_Tab-1`) and `ClassC` "zz-none" (on no list); get → `ClassB` "zz-tab", `ClassC` null / absent.

Failing as on 2026-11-17, nothing new: D40 (NumB 0), D41a (NumB 0, NumC 0), D46 (`DashboardPartsAsynchronousLoading` not stored). D49 observed. Every other entry passed again.
