# Review — G3 binds the build

## Round 1 (`pls-x-reviewer`, opus, effort high; working tree against `6b43425`)

Verdict: **accept with fixes**. Guard correct and fails closed; py3.12 `Ran 939 … OK`, node 16/16. `git status`
identical before and after the call.

| ID | Sev | Finding | Disposition |
|---|---|---|---|
| F1 | Medium | Three refusal tests (`test_mail_address_settings_never_reach_git_or_release_files`, `test_unverified_component_only_in_git_refuses_too`, the hand-edit step of `test_release_plan_refuses_a_secret_in_the_live_site_or_in_config`) passed for a second reason, the stale G3 — they no longer showed the refusal they were written for | Fixed: G3 re-recorded after each edit so the refusal under test is the only one; each asserts its own message and that no "G3 approval" refusal is printed |
| F2 | Low | ADR-0020 (source for gate records) not amended | Fixed: Consequences line "Amended (2026-12-02) by ADR-0029 B (TD-71)" (not Decision / Status) |
| F3 | Low | `pls status` treated any approved G3 as done | Fixed: names "config/ changed after its G3 (or G3 predates the binding)" with `check p3` + ask G3 again; test `test_a_g3_the_build_has_moved_past_is_named` |
| F4 | Low | `bound_build` checked only as str/None | Fixed: `^[0-9a-f]{64}$` or None; test covers `""`, `"abc"`, uppercase, list |
| F5 | Low | Working tree incl. untracked files hashed; refusal names no file | Disposition: kept fail closed; TD-78 (per-file digests before a developer runs a stg release alone) |
| F6 | Low | CHANGELOG said "on stg" (guard is every non-dev target); skill / golden-path texts silent; dev test did not assert rc 0; env check not reported together with the binding refusal | Fixed: CHANGELOG "outside dev (stg, prod)"; golden-path step states the rule; dev test asserts rc 0. Skill texts → TD-78 (next P5 / lifecycle change, with eval). Env-check co-reporting: not changed (both refusals name what to do; the second appears after the first is fixed) |

Not a finding (reviewer): single-site `pls plan` has no G3, but `apply` and `package` refuse single-site plans
(`pls.py:3524`, `4580`) — no bypass. TD-51 confirmed done in `581bf7d`.

## Round 2 (`pls-x-reviewer`, opus, effort high; working tree against `6b43425`)

Verdict: **accept with fixes**. Round-1 dispositions checked by the reviewer: F1, F2, F4, F5, F6 fixed / recorded; F3
too broad (M-1). `git status` hash identical before and after the call. Last round (2/2): the fixes below are not
reviewed again; each has a test or is a doc line.

| ID | Sev | Finding | Disposition |
|---|---|---|---|
| M-1 | Medium | `pls status` named every DES whose G3 the build moved past — also releases already planned (hiding the G4 / apply step) or applied (reopening finished work, and every DES of an upgraded project) | Fixed: the binding is checked only for a G3 release with no `plan.json` yet (release-plan is the only reader; G4 binds the plan after); digest computed once per call; test `test_a_config_change_after_the_plan_does_not_reopen_the_release` (G4 step still shown after a later `config/` change; "Nothing open" after the stg apply) — fails on the round-1 code (mutation copy `_agent-scratch/td71-m1-mut`) |
| L-1 | Low | status treated `bound_build: null` as stale while `require` accepts null == null (no `config/`) | Fixed: status reads it as `require` does (missing key or another digest) |
| L-2 | Low | LF normalisation hides a real CRLF↔LF script change in template projects (`config/** -text`) | Documented in ADR-0029 As built (G4 still binds payloads byte for byte); kept as AC 2 asks |
| L-3 | Low | ADR-0020 amendment out of date order; `ReleasePlanSummaryTest.plan` refused for two reasons | Fixed: line order; `TP.approve_g3()` after the edit |
