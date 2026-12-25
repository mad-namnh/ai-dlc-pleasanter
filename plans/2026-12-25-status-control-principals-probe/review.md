# Review — round 1 (pls-x-reviewer, sonnet, medium), 2026-12-25

Working tree against `5f763a0`. **Verdict: accept with fixes.** No Critical, High or Medium finding.

| ID | Severity | Finding | Disposition |
|---|---|---|---|
| F1 | Low | `Disabled` not isolated: control 2 also has a View | Fixed: control 3, disabled, no View, any status, naming `accounting` |
| F2 | Low | KB: "`View` always" stored; only when the control has one | Fixed |
| F3 | Low | Not covered: an enabled control with Status -1; `Users` only as stored shape | Fixed |
| F4 | Low | Wording: a pass alone does not lift the refusal, `pls_scope.py` must change | Fixed in HANDOFF and KB row |

Not verifiable without a server: the probe itself; that the two test users' keys exist. Round 2 not run (Low fixes only).

## Round 2 — corrected probe after the first run (working tree against `bb9e649`), pls-x-reviewer (sonnet, medium)

Verdict: accept with fixes; no Critical, High or Medium. Every step of the corrected probe traced against the source: expected to succeed whether the administrator is privileged or a member of the named group.

- L1 (Low) the evidence file quoted D42 without "expected, not probed" — fixed.
- L2 (Low) HANDOFF said "the shape is stored as sent" without naming the fields — fixed.
- L3 (Low) a pass shows `Users` as stored shape only — stated in HANDOFF; the scope change must say it too.

Not verified by the reviewer: the 403 in the update validator (not in the local source copies), the corrected probe on a server.
