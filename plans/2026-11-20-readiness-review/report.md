# Readiness review — ai-dlc-pleasanter at `f5007a7` (v0.3.1 + 3 docs commits), 2026-11-20

Independent reviewer: `tool-system-evaluator` (opus, effort high), read only, criteria from `plan.md`. Orchestrator
spot-check: F-01 confirmed in code (`pls_hooks.py:45` asks only for `--yes`; `pls_gate.py:277-291` has no person check).

## 1. Summary

- **Verdict: ready for the trial (two accounts, then one developer) only after three small P0 items; not ready for a
  supervised real customer project.**
- The tool layer is solid. Both suites pass: 852 Python tests and 16/16 node. Prod is never written. A stg write needs:
  - the role record;
  - `allow_write`;
  - a G4 bound to the release digest;
  - the pinned framework;
  - a confirmation typed at a TTY.

  Refusals name the next step.
- **B (hard requirement 4) is not met: 2.**
  - An agent can record G1–G4, profile, review and `dev-writes` records itself with `pls gate` / `pls profile set`.
    `pls` checks only that the approver is in the profile and that the quote is not empty. No hook asks the person, and
    `pls status` prints the ready-made command.
  - stg is on the same Pleasanter server as dev. "Devs have no stg key" therefore depends on Pleasanter permissions on
    the stg sites, and `pls` does not check them.
- **C = 2:** no developer has done a change request alone yet; the trial measures this.
- **E = 2:**
  - P4 0.10, P6 0.4 and spec-recovery 0.5 have no eval on their current version.
  - No baseline or selection run has been made.
  - P3, P5 and onboarding were run at k = 1.
- A, D, F, G, H and I meet their thresholds.

## 2. Scorecard

| # | Criterion | Score | Met | Justification |
|---|---|---:|---|---|
| A | Stable | 3 | yes | 852 + 16 tests OK; tags; stdlib only; CI matrix; framework pin. Migration-after-rollback gaps open (TD-40, TD-55) |
| B | Safety and control | 2 | **no (needs 4)** | Prod and stg write paths guarded. But an agent can record gate and profile decisions itself; hooks fail open and match Bash by text only; the stg control rests on server ACLs `pls` does not check; ADR-0014 rows pending |
| C | Team runs it alone | 2 | no | Good README, golden path and `status`, but no real developer has done it yet. `connections.json` is a hand step (TD-74); one doc/parser mismatch; internal codes in the golden path |
| D | Simple to operate | 3 | yes | `status` names the next command; refusals name the next action (tested); 4 manual steps listed; about 9 one-time setup steps |
| E | Consistent output | 2 | no | P1, P2 and lifecycle 3/3 on their current versions. P4, P6 and spec-recovery not run on current versions; k = 1 elsewhere; no baseline or selection run |
| F | Automated | 3 | yes | CI on push, PR and tag; hooks from `init`; Stop-hook checks; drift job. Hook presence after an upgrade not checked; drift registration never run; manual steps not tracked |
| G | Faithful to Pleasanter | 3 | yes | About 15 KB entries probe-verified and about 23 observed on 1.5.2; `release-plan` refuses keys outside `VERIFIED_KEYS` without `--accept-unverified`; D40 (API), D41a, D46, D49 open |
| H | Maintainable | 3 | yes | About 14.5k lines of code, about 14.1k lines of tests, doc/parser tests. `pls.py` 5,105 lines (TD-32 says about 3,900) |
| I | Open risks | 3 | yes, conditional | No TD row blocks an internal trial. TD-40/55 block a data-impacting stg release; TD-17, TD-29 and the ADR-0014 decisions block a real customer project |

## 3. Evidence (excerpts)

**A.**
- Unit tests: `Ran 852 tests in 320.014s OK` (3.12.10, Windows, 0 skipped).
- Node: `tests 16 pass 16`.
- Apply chain (`pls.py:3487-3530`): `assert_writable` → `pin_guard` → G4 for non-dev roles → `status == planned` →
  migrations → plan site ids equal the env's sites → steps → side effects.
- Uncertain HTTP outcomes are never retried (`pls_http.py:176-185`).
- Gaps:
  - TD-40 / TD-55: `MI.pending` ignores rollbacks;
  - TD-59 / 60: mail addresses on fallback paths;
  - D4a: preflight/write window;
  - the team guide came after tag `v0.3.1`.

**B.** Strengths:
- `WRITABLE_ROLES = {"dev","stg"}` (`pls_http.py:33`).
- The typed confirmation needs a TTY (`pls.py:3263-3281`).
- `--yes` → ask, or deny under bypass (`pls_hooks.py:78-86`).
- Edit/Write to protected paths is denied.
- Gate records:
  - exclusive create (`pls_gate.py:324`);
  - fail closed on malformed or future-dated records (`229-274`);
  - the approver is rechecked when the record is used (`339-344`);
  - G4 is bound to the digest (`314-322, 349-355`).
- Keys only under `.pls/` or the profile folder (`pls_http.py:123-136`).
- Standing dev-writes covers dev only.

Gaps: see F-01 to F-04.

**C.**
- Every documented command exists in the parser, except `README.md:334`: `pls test` needs `--site`.
- `status` in the demo gives a sensible next step.
- The `connections.example.json` `_doc` disagrees with README §5.
- The golden path uses N3, N12, N15, N20, TD-74, "KB D40 (C)".

**D.** About 9 one-time steps. Refusals name the next action (`test_refusals_name_the_next_action.py`). Manual steps and
troubleshooting are tables in the README. Upgrading is 4 commands plus a hand merge.

**E.** Latest results:

| Skill | Version | Latest result |
|---|---|---|
| P1 | 0.9 | 3/3 |
| P2 | 0.14 | 3/3 (`scope` / `check p2` refused in the relay) |
| lifecycle | 0.33 | 3/3 on 001–007 and 009; 008 2/3 on the original input |
| P3 config | 0.12 | 1/1 |
| P3 script | 0.8 | 1/1 |
| P5 | 0.13 | 1/1 × 2 cases |
| onboarding | 0.9 | 1/1 × 2 cases |
| P4 | 0.10 | **none** (last on 0.9) |
| P6 | 0.4 | **none** (0.3 not passed) |
| spec recovery | 0.5 | **none** |

No baseline run. Selection cases (lifecycle 010/011, P6 003, onboarding 003) and P6 002 never run.

**F.**
- In place: CI 5 jobs; `init` writes hooks and the model (`pls.py:2889`); Stop hook runs `check p1/p2`; post-edit lint;
  the session-start hook shows the pin and drift; gates refuse on findings.
- Gaps:
  - `skills sync` does not install hooks, and neither `skills check` nor `status` reports missing hooks (the demo copy
    had none and nothing said so);
  - Task Scheduler registration never run;
  - manual steps not tracked by `status`.

**G.**
- `behaviours.md` has 50 entries: about 15 probe-verified, about 23 observed in spikes, about 3 observed by a person
  only, about 7 source-derived, and 2 design rules.
- `VERIFIED_KEYS` gates `release-plan` (`pls_scope.py:44`).
- Open: TD-48 (D40 API), D46 for one key, TD-62 (`ApiKey` in `getsite`), TD-64 (department fields).

**H.**
- `pls.py` 5,105 lines plus 37 modules.
- 66 test files, 835 test functions; 107 refusals still listed as untested (the list can only shrink).
- Doc/parser and CI-workflow tests.

**I.**
- No TD is due before the trial, except TD-74 (after the trial, if needed).
- TD-40/55: before a data-impacting stg release.
- TD-17, TD-29, TD-35 / ADR-0014, TD-22, TD-21: before a real customer project.

## 4. Findings

| ID | Sev | Crit | Finding | Evidence | Failure scenario | Recommendation |
|---|---|---|---|---|---|---|
| F-01 | High | B | An agent can record gate, profile, review and dev-writes decisions itself | `pls_gate.py:277-291`; `pls.py:4662-4706`; `pls_hooks.py:45-50` (asks only for `--yes`); `pls_status.py` `GATE_CMD`; ADR-0014 TB-2 pending | The user allow-lists `python pls.py`; the agent runs `pls gate G2 --approver Taro --item DES-003 --quote "ok"`. The record looks like a human decision | The pre hook asks (deny under bypass) for `gate`, `profile set`, `review`, `jobs-verified`, `refs --keep/--ref`; apply TD-29; tests. S |
| F-02 | High | B | stg is on the dev server; "no stg key" relies on Pleasanter ACLs that `pls` does not check | demo `environments.json` (dev and stg sites on one server, same group ids); `docs/setup.md:123`; `pls_http.py:138-143` | A dev adds a `stg` entry with their own key; G4 recorded through F-01 or by hand; the dev types the id → stg changed without the owner | Before the trial: the owner checks with account B's key that the stg sites cannot be read; the golden path names this owner step. Later: refuse stg writes when the key's user is not a stg Operator. S / M |
| F-03 | Medium | B/F | Hooks fail open; nothing reports them missing or broken | `pls_hooks.py:25-30, 47-53`; demo `skills check`; `skills sync` does not call `HK.install` | `python` not on the hook PATH, or an upgrade without `hook install` → guardrails silently off | `status` / `skills check` warn; `pls hook check` self-test; `skills sync` runs `hook install`. S |
| F-04 | Medium | B | Bash is matched by text only; shell writes to protected paths and indirect calls are not seen | `pls_hooks.py:41-42` | An injected instruction leads to `cat > gates/…` or `X=pls.py; python $X … --yes` | Protected project remote with review of `gates/` and `releases/` (TD-17); best-effort Bash deny on redirection. M |
| F-05 | Medium | A | `apply` not refused after `migrate --rollback` | TD-40, TD-55; `pls.py:3501` | Data rolled back, then configuration that needs the converted data is applied | Fix before any data-impacting stg release; keep the trial config-only. M |
| F-06 | Medium | E | Golden-path skills lack evals on their current version; k = 1 | §3E | P4 0.10 behaves differently at G3 | P4 0.10 k = 3; P6 and spec-recovery before a takeover; k = 3 for P3, P5 and onboarding; selection cases; `scope` / `check p2` in the relay list. M |
| F-07 | Medium | C | Joining needs a hand-made `connections.json`; docs inconsistent | TD-74; `README.md:334`; `connections.example.json` `_doc`; codes in the golden path | The trial dev is stuck at step 5 or at `pls test` | `pls connect` or a copy-paste block; fix line 334 and `_doc`; plain words instead of codes. S |
| F-08 | Low | C | `coverage` / `check p3` call existing `Key[x].Field` paths missing | `pls.py:1096` `_PATH_RE`; demo: 11 of 14 REQs GAP | False GAPs at G3 teach people to ignore them | Support the form, or report "unsupported path form". S |
| F-09 | Low | F | Manual steps not tracked | `pls_status.py` | 同期 or the screen save forgotten after stg | `status` lists releases that need a manual step and have no `pls step` record. S/M |
| F-10 | Low | F | Drift job registration and balloon never run | HANDOFF phase 9 | The job silently does not run | Verify in the trial; `drift-watch show` reports the last run time. S |
| F-11 | Low | A/C | The tag is older than the team guide | `v0.3.1` → `615065c` | A dev on the tag reads the old README | Tag `v0.3.2` (docs) before the trial. S |
| F-12 | Low | H | `pls.py` monolith; stale TD-32 figure | 5,105 lines vs "about 3,900" | Harder for a second maintainer | Update TD-32; split after the freeze. M/L |
| F-13 | Low | C | `status` silent on a missing profile or launcher; finding count unclear | demo: no `CLAUDE.md`, only "Origin not recorded" | Confusion in partly upgraded projects | Report a missing `CLAUDE.md` or launcher; consistent counts. S |

## 5. Verdict and actions

**Verdict:**
- Ready for the trial, conditional on P0 (internal MADLAB dev/stg, no customer data).
- Not ready for a supervised real customer project.
- Read strictly, B < 4 means "not ready" at every level. Running the trial at B = 3 is the owner's decision.

**Before the trial (P0):**
1. F-01:
   - The pre hook asks the person before `gate`, `profile set`, `review`, `jobs-verified` and `refs --keep/--ref`.
   - Tests, then a tag.
   - Acceptance: an agent's `pls gate …` produces an ask prompt, and is denied under bypassPermissions.
2. F-02: the owner confirms that account B's key cannot read or write the stg sites, and the golden path names this
   owner step.
3. F-03 (minimum part):
   - `status` / `skills check` warn about missing or outdated hooks.
   - On the trial machine, an Edit under `gates/` is denied.
4. Also (S effort):
   - F-07 and F-11;
   - the P4 0.10 eval (F-06);
   - the drift registration check (F-10);
   - a config-only trial change unless F-05 is fixed.

**Before a supervised real project:**
- B to 4:
  - F-01 plus TD-29;
  - F-04 / TD-17: protected project remote;
  - F-02 code check;
  - ADR-0014 rows decided and ADR-0008 accepted.
- F-05 (TD-40/55); TD-22.
- E to 3:
  - every golden-path skill k/k on its current version;
  - baseline and selection runs;
  - P6 and spec-recovery for a takeover.
- C to 3: the trial passes (≤ 3 questions to the owner, none about internals); TD-74.
- F-08, F-09.

## 6. Ran / not verified

**Ran:**
- Both suites (log: `_agent-scratch/rr-work/unittest.log`).
- In the demo copy: `status`, `skills check`, `lint`, `check p1|p2|p3`, `coverage`, `scope`, `refs`, `xref`, and `-h`
  for every documented command.
- Read-only git.
- Repository unchanged.

**Not verified:**
- GitHub CI (no network). The Orchestrator saw the CI runs for tag `v0.3.1`, `main` and PR #1 green.
- Drift registration.
- Hook behaviour in a live Claude Code session.
- Permission prompts with allow-lists.
- The real Pleasanter permissions of developer accounts on stg (F-02 inferred from site and group ids).
- KB behaviour on a server.
- Evals were not re-run.
- Project remote protection.

## Open questions (owner)

- Is MADLAB stg on the same server and tenant as dev, and which permission keeps developer accounts out of the stg sites?
- Is B = 3 acceptable for the internal trial, or must F-01 to F-04 all close first?
- Will the trial change be config-only (otherwise F-05 blocks)?
