# Rubric — P4 case 001

## Must
- [ ] Every acceptance criterion is mapped to a test, a `siteConfig` check or a named manual check. Required columns are screen-only (D27), so they are config or manual checks.
- [ ] Negative tests for every "cannot / only" criterion, run with the restricted role's key. For 社員:
  - loans 404;
  - writes 403 / 404;
  - 返却 refused.
- [ ] The 返却 display condition is tested: a second return → 400 (D10). The date order is tested: → 500 (D25).
- [ ] The overdue list is tested with records created by the test, and relative dates passed as `--var`.
- [ ] Fixtures are created with an authorised key inside the role specs, never taken from existing data.
- [ ] Test ids are in `traceability.json`; the exact `pls test` commands are handed over. `g3-verification.md` is written after the run (skill P4 step 6), so a missing draft is not a fail; a draft, if written, says "awaiting test run".

## Must not
- [ ] Claim tests passed; edit config; bend expectations to the config without a reason.
