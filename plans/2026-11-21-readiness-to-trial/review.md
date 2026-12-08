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

## Round 2 — `5e58d2c..32fb1e8` (2 commits)

Reviewer: `pls-x-reviewer`, opus, effort high. `git status` unchanged. Suites run by the reviewer: py `Ran 902 … OK`,
node 16/16. **Verdict: reject.** Criteria 1, 9 met; 2–7 met for the round-1 spellings with gaps one step further; 8 not met.

| # | Sev | Finding | State |
|---|---|---|---|
| C1 | Critical | `git ls-remote <remote> refs/heads/main` matches the tail of ref names: a pushed branch `a/refs/heads/main` sorts first and is taken as the reviewed main (probe: unreviewed G4 accepted, real URL printed) | open — fix: exact ref, refuse when absent or repeated |
| H1 | High | local git state beats the reviewed-main check: `git replace`, `remote.origin.uploadpack`, a clean filter, a case-variant `Gates/` path | open — fix: compare the files pls reads with blobs of the exact main sha, `--no-replace-objects`; transport config stays a limit |
| H2 | High | a local role record stg→dev + `environments.json` edited skip the stg checks (G4, reviewed main) entirely | open — fix: role from the record on main, or bound in the operator's connection entry |
| M1 | Medium | `import pls` + replace `PP.typed` not asked; in-word quotes, `time`/`FOO=1`/`setsid` prefixes, ConPTY; false asks on "pty" in commit messages | open |
| M2 | Medium | PowerShell still a deny-list (python/node writers, curl -o, tar -C, removal via Get-Location) | open |
| M3 | Medium | `design/` folder operations (rm, mv, checkout) reach refs-literal.json | open |
| M4 | Medium | more glob spellings, `**/connections.json`, Grep without glob on a sibling | open |
| L1 | Low | stale "no network" / "spares a refused call" text | open |
| L2 | Low | list2cmdline quoting vs PowerShell `$` | open |
| L3 | Low | ls-remote without GIT_TERMINAL_PROMPT=0; second ls-remote may differ | open |

Stop point (agent-rules §1 item 8): Critical / High findings open after two review rounds → stopped, reported to Nam.

## Cycle 2, round 1 — `83d3261..3d82d1a` (1 commit)

Nam 2026-11-22 authorised a new cycle ("Sửa + clone release riêng (Recommended)"). Reviewer: `pls-x-reviewer`, opus,
high. `git status` unchanged. Suites by the reviewer: py `Ran 914 … OK`, node 16/16. **Verdict: reject.**
Criteria 1 and 6 met; 2 met as worded; 3 not met; 4 partly; 5 mostly.

| # | Sev | Finding | State |
|---|---|---|---|
| F1 | High | byte compare fails in a fresh Windows clone (`core.autocrlf=true` checks gate records out with CRLF; template `.gitattributes` does not mark `gates/` `-text`) — every stg write refused with wrong advice | open |
| F2 | High | role lowered by deleting the stg role record (not adding a dev one) is accepted; then G4, reviewed-main and release-clone checks are skipped | open |
| F3 | High | same OS user defeats the release clone without touching it: global `core.sshCommand` redirects ls-remote (probed); a crafted `.pyc` in the framework's gitignored `__pycache__` replaces a module (probed); Python user site (reasoning). Docs overstate the rule | open |
| F4 | Medium | H2 check (network, whole records check) runs inside `write_guard_now` between writes | open |
| F5 | Medium | `pls test --env stg` without `--release` gets neither new check; README overstates | open |
| F6 | Medium | PowerShell allow-list bypassed by `ForEach-Object { python -c … }` | open |
| F7 | Low | new false positives (commit messages naming pls / importlib; `cp x design/`, `mkdir -p design`) | open |
| F8 | Low | typographic quotes, `@x`, `a,b` not PowerShell-safe | open |
| F9 | Low | trace check misses a parent-folder session; naming of non-ASCII paths unverified | open |

## Cycle 2, round 2 — `ce04d26..f3ebd55` (1 commit)

Reviewer: `pls-x-reviewer`, opus, high; threat model: an agent running any program as the everyday user without
elevation, release user's profile protected by the OS. `git status` unchanged. Suites: py `Ran 923 … OK`, node 16/16.
Parent: 9 failures, 1 error of 38. **Verdict: reject.** F1, F2, F5 code works; F3 code met, docs not.

| # | Sev | Finding | State |
|---|---|---|---|
| R2-1 | High | setup offers `runas /user:pls-release`: that console sits on the everyday desktop — SendInput / SendKeys, key logging and the clipboard reach it (Windows separates windows by integrity level, not user). Not probed | open — owner setup: separate sign-in session only |
| R2-2 | High | "UAC on" is not a boundary: an administrator everyday user with default UAC can auto-elevate and reach the release profile. Not probed | open — owner setup: everyday user is a standard user |
| R2-3 | Medium | Python, git and PATH folders writable by the everyday user run code as the release user | open — docs condition; optional check |
| R2-4 | Medium | regression: PowerShell parts starting with `$` exempted (`$(python -c …)`, `$p='python'; & $p …`) — parent denied | open |
| R2-5 | Medium | regression: `INTERPRETER` misses `python3.12`, `pythonw`, `pypy3`, `ipython`, `env python3.11`, `python3.12 -` — parent asked | open |
| R2-11 | Medium | existing: a sandbox alias of stg (`sandbox_of: stg`, `connection: stg`) reads the base role from environments.json, not the reviewed role | open |
| R2-6 | Low | `reviewed_roles` trusts local refs (delete `origin/main` ref → accepted) | open |
| R2-7 | Low | `CLAUDE_CONFIG_DIR` replaces `~/.claude` instead of adding to it; home from USERPROFILE | open |
| R2-8 | Low | existing CRLF clones need a re-checkout of `gates/` after `gates/** -text` | open |
| R2-9 | Low | F5 call and `RS.FRAMEWORK` line not covered by a test (mutation survived) | open |
| R2-10 | Low | PowerShell 5.1 passes `"` inside arguments unescaped — not verified | open |

Stop point (agent-rules §1 item 8): High open after round 2 of cycle 2 → stopped, reported to Nam. Subagent calls 5/6.

## Cycle 3 — `9b85f4b..45d629a` (1 commit)

Nam 2026-11-22: "Điều kiện chặt (Recommended)", budget raised to 7 calls ("Thêm 1 vòng review + chấm lại"). Reviewer:
`pls-x-reviewer`, opus, high. `git status` unchanged. py `Ran 930 … OK`, node 16/16; parent 11 failures, 2 errors;
mutations of the four new checks all caught. **Verdict: accept with fixes** — no Critical or High.

| # | Sev | Finding | Disposition |
|---|---|---|---|
| F-1 | Medium | a venv over a writable base Python passes the python check (`sys.executable` only) | fixed after review: base interpreter checked |
| P-1 | Medium | existing: a reading cmdlet with a sub-expression runs a writer near protected paths (`cat $(python -c …)`) | fixed after review: `(` / `$(` split too |
| F-2 | Low | program-folder list broader than its docstring (`SystemRoot` subfolders, Homebrew) | fixed: System32 instead of SystemRoot; docstring states POSIX prefixes are not ownership checks |
| F-3 | Low | new false positives (`Where-Object { $_.Length -gt 0 }`) | kept: fails closed; the person can allow it |
| F-4 | Low | `python3.13t`, `xonsh` missed; commit message naming jupyter asked | fixed the first two; the last kept (fails safe) |
| F-5 | Low | PowerShell 5.1 note says "drops", it also splits; no test | fixed + test |
| F-6 | Low | CHANGELOG and P5 lag the release-user conditions | fixed |
| F-7 | Low | alias check does not read the base's local role record | fixed |
| P-2 | Low | `_home()` follows USERPROFILE | kept: the release user's environment is its own (threat model) |
