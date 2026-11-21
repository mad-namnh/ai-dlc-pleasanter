# Reviews — readiness to the trial

## Round 1 — `5b01a00..5e58d2c` (4 commits)

Reviewer: `pls-x-reviewer`, opus, effort high. `git status` before and after: only the two pre-existing untracked
plan folders. Suites run by the reviewer: py `Ran 895 … OK`, node 16/16.

**Verdict: accept with fixes.** AC2, AC5, AC6, AC8 met; AC1 not met for `refs`; AC3, AC4, AC7 partly.

| # | Sev | Finding | Disposition |
|---|---|---|---|
| F1 | High | `refs --keep/--ref --by " "` records with nobody typing (`pls_person.decision` strips to "", `_main` skips; `refs_cmd` does not strip) — run in scratch, record written | fix: refuse a blank name centrally; strip in refs; test |
| F2 | High | A program the agent writes beats the typed check (console input injection via `WriteConsoleInputW`; `python -c` that replaces `pls_person.typed`; `pls_gate.record` called directly) — G1 records written in scratch; ADR-0014 amendment, README, architecture, CHANGELOG, `pls_person` overclaim | fix docs (guard against mistakes and plain spellings, not a boundary); hook asks on console-input / pls-module imports; Nam 2026-11-21 "Kiểm soát ngoài máy (Recommended)": stg writes need G3/G4 on the reviewed `origin/main`; owner keeps the stg key out of the agent's reach |
| F3 | Medium | PTY rule misses `/usr/bin/script`, `env script`, `winpty.exe`, `from pty import`, `__import__('pty')`, tmux send-keys, screen stuff, ssh -tt, SendKeys | fix: broader text rules + tests |
| F4 | Medium | PowerShell lacks the destructive checks (`git clean -fdx`, `git reset --hard`, `git checkout … -- gates`, `Remove-Item ..\proj`) and some writers (robocopy, xcopy, Export-Csv, -OutFile, Expand-Archive) | fix + tests |
| F5 | Medium | Read / Grep / Glob reach another project's `.pls/`; glob spellings `{.pls,x}`, `[.]pls`, `?pls` not seen | fix: `.pls` in any path; glob components matched against `.pls` |
| F6 | Medium | `design/refs-literal.json` (refs decisions) editable by hand | fix: hook + template deny rule |
| F7 | Low | stg `--yes` refusal trusts the role in `environments.json` when stg has no role record | disposition: a recorded stg role refuses a hand edit (`role_record_problem`, pls.py:263-276); owner step: record the stg role (golden path) |
| F8 | Low | template CLAUDE.md patch not applied | open — Nam applies |
| F9 | Low | hand-over command quoted for POSIX only; CODEOWNERS in root or `docs/` not accepted; removed template rule re-added | fix the first two; the third by design (template rules are the floor), documented |
