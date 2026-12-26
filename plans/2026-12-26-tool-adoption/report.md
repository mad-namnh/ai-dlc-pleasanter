# Tool adoption report — Ruff, Pleasanter on Docker, Playwright

- **Date:** 2026-12-26. Measured on commit `0c02d56` (`git archive` copy; the uncommitted work of that day is not included).
- **Request:** Nam asked for a report on the proposed tools, to be handed to the framework development session for an execution plan.
- **Reader:** the Orchestrator that writes the plan (`pls-x-dev-orchestrator`).
- **Status:** input for a plan. No ADR, code or CI change has been made.

## 1. Summary

| # | Proposal | Weakness it addresses | Tried? | Depends on |
|---|---|---|---|---|
| A | Fix the undefined name in `restore_readback` | `pls apply` crashes instead of recording `recovery-required` | Reproduced | nothing |
| B | Ruff in CI, bug-finding rules only | no linter on `tools/pls`; `pls.py` has more than 5,000 lines (TD-32) | Yes | A (CI is red until A is fixed) |
| C | Disposable Pleasanter 1.5.2.0 on Docker, localhost only | probes, volume and failure tests need a person and shared dev | No, documentation only | Nam's decisions, §7 |
| D | A few Playwright screen checks | behaviour that only the screen shows is checked by hand | No, documentation only | result of C; ADR-0014 TB-7 |

Recommended order: A, B, C, then decide D on what C shows.

**Out of scope, by Nam's decision (2026-12-26):** Pleasanter 1.5.11.1, meaning the upgrade, running it on Docker and verifying the KB on it. Work stays on 1.5.2.0.

## 2. A — Bug: `restore_readback` uses a name that does not exist

- **Where:** `tools/pls/pls.py`, function `restore_readback` (line 1461 at `0c02d56`), at `except H.TransportError as ex:`. `H` is imported locally in other functions (`import pls_http as H`), not in this one. The module-level name is `HTTP`.
- **When:** an apply fails, the touched sites are restored, and the read-back export then raises `TransportError` (for example, the connection is lost).
- **Reproduced:** calling the function with a client whose `export_site` raises `TransportError` gives `NameError: name 'H' is not defined`. Expected: one `read-back <site>: …` problem in the returned list.
- **Effect, from reading the caller:** the command ends with an exception. `apply-log.json` is not written and `plan.json` stays `applying` instead of `recovery-required`. `applying` is still not `planned`, so the release cannot be blindly applied again. What is lost is the recovery record and the message to the operator.
- **Acceptance criteria:**
  1. A transport error during the read-back after a restore ends in `recovery-required` in both `plan.json` and `apply-log.json`, and the message names the site.
  2. The regression test goes through `pls apply`, not only the function, and fails on the parent commit.
- **Suggested tier:** Critical (recovery state).

## 3. B — Ruff in CI

[Ruff](https://docs.astral.sh/ruff/) reads Python code without running it and reports likely defects. It is a development tool: `pls` itself stays standard library only.

**Trial:** Ruff 0.17.8, `--isolated --select F,PLE,B023`, on `tools/pls`.

| Rule | Meaning | Without tests | With tests |
|---|---|---|---|
| F821 | undefined name (the bug in A) | 1 | 1 |
| B023 | inner function uses a loop variable | 11 | 12 |
| F401 | unused import | 4 | 6 |
| F541 | f-string without placeholder | 2 | 2 |
| F841 | unused variable | 2 | 2 |
| **Total** | | **20** | **23** |

- The B023 hits are in `pls.py` 3924–3943 (8), `pls_site_lists.py` 89 and 93, and `pls_profile_records.py` 142. **They have not been examined.** Each is a defect only if the inner function runs after the loop has moved on.
- A wider rule set (adding all of `B`, `S`, `PLW`) gave 140 findings. Of these, 67 were B904 (`raise` without `from`), so it is not recommended as a start.

**Acceptance criteria:**
1. CI runs a pinned Ruff version with `F`, `PLE`, `B023` on `tools/pls`, tests included.
2. Every current finding is fixed, or suppressed on its line with a reason.
3. `test_framework_ci_workflow.py` also covers the new job.
4. No formatter and no style rules, so there is no mass diff.
5. HANDOFF "How we work" names the command to run before a commit.

## 4. C — Disposable Pleasanter on Docker

**Facts from the documentation:**
- The vendor publishes [`implem/pleasanter`](https://hub.docker.com/r/implem/pleasanter/tags), and tag `1.5.2.0` exists. Licence: AGPL-3.0.
- The [Docker guide](https://pleasanter.org/en/manual/setup/installation/running-with-docker/getting-started-pleasanter-docker/) uses PostgreSQL. A separate `codedefiner` image creates the database.

**What it could serve:**

| Item | Use |
|---|---|
| ADR-0009 | run `pls kb-verify` without the shared dev server |
| TD-27 | measure a migration at realistic volume, with generated data |
| TD-40, TD-55 | exercise partial runs, rollback and re-run against a real server |
| TD-25 | save a record on each site with server scripts after a deploy |

**Pilot, before any wider use:**
1. Start 1.5.2.0 from an empty database, create an API key and a probe folder, and connect a scratch project.
2. Run `pls kb-verify` and compare each probe with the recorded MADLAB dev results. Probes that already fail there (D40, D41a, D46) are expected to fail the same way.
3. Record setup time, run time and every difference with its cause.

**Go / no-go:** go when the environment can be rebuilt from nothing by documented commands and every difference from dev is explained. Otherwise stop and record why.

**Constraints:**
- Bind ports to `127.0.0.1` only. The vendor lists [vulnerabilities](https://pleasanter.org/news/vulnerability-update-20261222/) in every version up to 1.5.11.0, which includes 1.5.2.0.
- Generated data only: no customer configuration, package or records.
- Passwords and keys stay out of git. Agents do not read `.pls/`, so the plan must say who creates the first key and how.
- `assert_writable` is not changed. The environment is declared like any dev environment.
- Mail and outgoing notifications stay off (ADR-0010).
- ADR-0011 rejected one instance per developer as too heavy. This proposal is one temporary test instance and does not reopen that decision; the plan should say so.
- A pass on Docker does not replace a dev result. Database engine and server parameters may differ, so KB evidence must name the environment.

**Not known:** the database engine of MADLAB dev; how the first API key can be created without the screen; whether `kb-verify` needs changes for this setup; memory and disk needs.

## 5. D — Playwright, small scope

[Playwright](https://playwright.dev/python/docs/auth) drives a real browser from a script and can keep one login state per role.

**Candidates, all checked by hand today:**
- a role sees, or does not see, a process button;
- a link drop-down lists its choices after a deploy (KB D40, TD-50);
- a record can be saved on the edit screen after a deploy (TD-25).

**Limits:**
- Review finding C3 says end-to-end tests on Pleasanter's screens are brittle and keeps Playwright for smoke tests only. This proposal stays within that.
- ADR-0014 TB-7 is to be revisited when the end-to-end runner is decided. **An ADR and Nam's decision come before any code.** The ADR should cover localhost or dev only, test users only, where login state is stored, and whether an agent may start the run.
- It must be an optional tool, not a dependency of `pls`.

**Go / no-go:** decide after C. If C succeeds, build one check first and run it repeatedly on the Docker instance to measure false failures.

## 6. Considered and not proposed

| Tool | Reason |
|---|---|
| graphify | On `tools/pls` it found 0 of 432 calls made through an imported module, and reported nothing affected by `assert_writable` |
| Obsidian | A reader for people; adds nothing for agents or checks |
| [Official Pleasanter MCP](https://pleasanter.org/en/manual/ai-integration/pleasanter-mcp/) | Cannot change columns, processes or scripts, but can write records and views and send mail outside the `pls` guards |
| [`claude plugin eval`](https://code.claude.com/docs/en/plugin-evals) | Close to ADR-0030, but cases need rewriting and no simulated person is documented; possible one-case trial after the freeze |
| Gitleaks | Reasonable second check for secrets in a public repository; not tried, no data |

## 7. Decisions for Nam

| # | Question | Recommendation |
|---|---|---|
| Q1 | Do B, C and D fit the feature freeze? | A is a bug fix and fits. B changes CI only, so allow it. C as a pilot outside the repository. D waits |
| Q2 | May an agent start and stop the Docker instance and run `kb-verify --yes` against it? | Yes for that localhost instance only, named explicitly |
| Q3 | Does C need an ADR? | Not for the pilot; yes before it becomes a standard environment |

## 8. Expected from the plan

- One plan item per commit. A and B are separate commits, A first.
- For each item: tier, files, acceptance criteria, tests, documents to update, stop points.
- C is planned as a pilot with the go / no-go above. D only as a decision point.
- `tools/pls/pls.py` had uncommitted changes from other work on 2026-12-26. A starts after those are committed.
