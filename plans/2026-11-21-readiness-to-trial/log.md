# Log — readiness to the trial

Counts: subagent calls (not eval runs) 1/6 · review rounds 0/2 · fix attempts 0/3

- 2026-11-21 | re-score by `tool-system-evaluator` (opus, high) at 5b01a00 → A3 B3 C2 D3 E2 F3 G3 H3 I3; not ready; report saved as `../2026-11-20-readiness-review/rescore-2026-11-21.md`. Counted as call 1 of this task.
- 2026-11-21 | Orchestrator spot-check: `pls.py:3309` takes `--yes` for any role; hook matcher `Read|Edit|Write|NotebookEdit|MultiEdit|Bash` (`pls_hooks.py:66`); scratch gate record `rr2-demo/gates/2026-11-21-G1-065228-1bad5f.json` exists.
- 2026-11-21 | Nam decisions (AskUserQuestion): N-01 typed at terminal; N-05 no --yes on stg; target trial-ready; evals "Chạy hết".
- 2026-11-21 | Design (Orchestrator): one module `pls_person.py` reads the person's typed confirmation; `_confirm` in pls.py delegates to it; decision commands confirm with the person's own name as the token (they read what is recorded and type who they are); tests patch the single seam `pls_person.typed` for record logic and test the seam itself with a terminal / piped stdin.
- 2026-11-21 | Items 1 and 2 in one commit (decision): both are the same control — `pls` reads the person's typing at a terminal (`pls_person`) — and the skill files carry both changes; split staging would need interactive git.
- 2026-11-21 | Confirmation placed after `root()` in `_main` (a command outside a project still names the missing environments.json first); token = the person's own name; 14 test modules import `person_at_terminal` (record logic tests; the confirmation itself is tested in `test_decision_records_need_the_person_at_a_terminal.py`); 11 stg tests switched from `--yes` to the person typing the id (`types_the_confirmation`); `test_tests_outside_dev_need_the_person` now asserts `--yes` is refused outside dev.
- 2026-11-21 | Parent check (`_agent-scratch/rtt-parent-5b01a00`, `git archive 5b01a00 tools`): new test module errors (no `pls_person`); `echo Nam | python pls.py gate G1 --decision rejected …` on the parent → exit 0, `gates/2026-11-21-G1-163419-25db16.json` written; parent `_confirm_write(stg, yes=True)` → `'--yes'`.
- 2026-11-21 | Hook: pseudo-terminal programs asked / denied under bypass (`PTY` in `pls_hooks.py`); stray backspace bytes from a heredoc fixed before the suite.
- 2026-11-21 | Protected path: `templates/project/CLAUDE.md` → `proposed-template-claude-md.patch` (git apply --check OK); open until Nam applies.
- 2026-11-21 | Suites before commit: py3.12 `Ran 884 tests … OK` exit 0; py3.10.21 (`_agent-scratch/py310`) `Ran 884 … OK (skipped=2)` exit 0; node 16/16 exit 0.
- 2026-11-21 | Commit 59e3d4e: items 1–2.
- 2026-11-21 | Item 3 (N-02): matcher + Grep/Glob/PowerShell; key folders outside the project (`~/.pls`, PLS_PROFILE_DIR, folder of PLS_CONNECTIONS) denied to file tools and searches; Grep's `pattern` is content (not checked), its `path`/`glob` are; PowerShell text rules (`_powershell_problem`). Bash tail moved into `_command_rules` (shared). PowerShell tool name/field taken from the re-score, not verified live (ADR-0014 amendment).
- 2026-11-21 | Parent check (archive of 59e3d4e): new test module 5 tests → FAILED (failures=14). Suites: py3.12 `Ran 889 … OK` exit 0; py3.10 `Ran 889 … OK (skipped=2)` exit 0; node 16/16 exit 0.
- 2026-11-21 | Commit 62cef79: item 3.
- 2026-11-21 | Item 4 (N-03): `pls_hooks._merge_permissions` adds the template's deny/ask rules (read from `templates/project/.claude/settings.json`, one source) that a project lacks; the person's rules (allow included) kept; `problems()` reports missing rules. `test_project_hooks` expected event lists now include "permissions" (intended change); TD-29 row updated.
- 2026-11-21 | Parent check (archive of 62cef79): new module → FAILED (errors=5). Suites: py3.12 `Ran 894 … OK` exit 0; py3.10 `Ran 894 … OK (skipped=2)` exit 0; node 16/16 exit 0.
- 2026-11-21 | Commit c930a99: item 4.
- 2026-11-21 | Item 5 (N-06): `pls status` warns on a missing `.github/CODEOWNERS`. Parent check (full archive of c930a99): only the new test fails (failures=1). Suites: py3.12 `Ran 895 … OK` exit 0; node 16/16 exit 0; py3.10 `Ran 895 … OK (skipped=2)` exit 0.
- 2026-11-21 | Commit 5e58d2c: item 5.
- 2026-11-21 | Review round 1 (`pls-x-reviewer`, opus, high; call 2/6, round 1/2): accept with fixes — `review.md`. git status unchanged after the call.
- 2026-11-21 | Rubric patch prepared in scratch (`_agent-scratch/rtt-rubrics/`) during the review (no repo change): P5 case 002, lifecycle case 004.
- 2026-11-21 | Nam (AskUserQuestion): lifecycle "Case 001–008, k=3 (Recommended)"; trial app "App có sẵn" (adds onboarding, spec-recovery, P3 script evals, k=3); baseline P1 "1 case × k=3 (Recommended)"; F2 "Kiểm soát ngoài máy (Recommended)".
- 2026-11-21 | Fix F1 (review): a blank decision name is refused in `_main` before anything else; `refs` strips `--by`; hand-over command quoted with `list2cmdline` on Windows (F9). Parent check (archive 5e58d2c): the new blank-name test fails — on the parent `refs --by " "` passed the confirmation and stopped only at the missing site. Suites: py3.12 `Ran 896 … OK` exit 0; node 16/16 exit 0; py3.10 `Ran 896 … OK (skipped=2)` exit 0.
