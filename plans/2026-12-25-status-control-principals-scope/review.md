# Review — round 1 (pls-x-reviewer, sonnet, medium), 2026-12-25

Working tree against `bf4eeaa`. **Verdict: accept.** No Critical, High or Medium finding.

| ID | Severity | Finding | Disposition |
|---|---|---|---|
| L1 | Low | `Users: [-1]` in a status control passed scope without evidence | Fixed after the review: still refused, with a test. Source (`StatusControl.cs` `Accessable`): `Users` is compared with the user's own id only |
| L2 | Low | No refusal test for a raw id in a `StatusControls` list | Fixed: lint and pack assertions in `test_pls.py` |
| L3 | Low | Onboarding eval case 001 says `pls adopt` reports `Tabs` and `StatusControls`; the tool no longer does | Open for Nam: `expected.md` is a protected path |
| L4 | Low | A test expectation inverted, the `Groups: []` assertion dropped | Task required the inversion (log); empty lists still covered by `"Depts": []` |

The fixes for L1 and L2 were made after this review; no second round (Low only, they refuse more, not less).
