# Review — round 1 (pls-x-reviewer, sonnet, medium), 2026-12-25

Working tree against `5f763a0`. **Verdict: accept with fixes.** No Critical, High or Medium finding.

| ID | Severity | Finding | Disposition |
|---|---|---|---|
| F1 | Low | `Disabled` not isolated: control 2 also has a View | Fixed: control 3, disabled, no View, any status, naming `accounting` |
| F2 | Low | KB: "`View` always" stored; only when the control has one | Fixed |
| F3 | Low | Not covered: an enabled control with Status -1; `Users` only as stored shape | Fixed |
| F4 | Low | Wording: a pass alone does not lift the refusal, `pls_scope.py` must change | Fixed in HANDOFF and KB row |

Not verifiable without a server: the probe itself; that the two test users' keys exist. Round 2 not run (Low fixes only).
