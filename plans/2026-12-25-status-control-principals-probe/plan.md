# Plan — probe D53: status controls naming principals

- **Date / branch / parent commit:** 2026-12-25 / `brownfield-adr` / `5f763a0`
- **Objective:** evidence that a status control with `Groups` / `Users` survives `updatesite` → export and applies to the named group only, so `pls scope` can stop refusing it (ADR-0001, ADR-0023). Approved by Nam 2026-12-25 ("dong y"), before the tag `v0.3.4`.
- **Tier:** Standard (probe definition and an unverified KB row; no `pls` code in this step).
- **Scope:** probe `D53-status-control-principals`, index entry (`verified_on: []`), KB rows, KB version.
- **Out of scope:** the scope rule in `pls_scope.unverified` (only after the probe passes, then for the principal kinds the probe read back; `Depts` has no probe variable and stays refused); screen behaviour (`plans/2026-11-16-d42-screen-check/`).
- **Files:** `skills/pls-kb-pleasanter/**`, `skills/README.md`, `HANDOFF.md`, this folder.
- **Invariants and ADRs touched:** I9, ADR-0001, 0006, 0023, 0025, 0027.
- **Stop points expected:** 5 — Nam runs `pls kb-verify --env dev`.
- **Acceptance criteria:**
  1. The probe passes `check_probe`; principals appear only as `$group_<role>` / `$admin_uid`; a teardown leaves the site harmless.
  2. Stored shape checked for `Groups`, `Users`, `Status: -1`, `Disabled`, a per-column state and a `View` filter.
  3. Behaviour: the named group is refused, another group with the same rights is not, and the refused user is shown to have the right to update otherwise.
  4. The KB says source-derived / not verified, probe contained, not covered (`Depts`, screen, …).
  5. `pls_scope.py` unchanged; both suites green; review without open Critical / High.
- **Subagents planned:** `pls-kb-curator`, `pls-x-reviewer` (sonnet, medium).
