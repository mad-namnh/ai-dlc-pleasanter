# Reviews of the readiness batch

## Item 1 — F-01 pre hook asks before recording commands

Reviewer: `pls-x-reviewer`, opus, effort high. Working tree against `c7b5bcc`. `git status` unchanged by the reviewer.

**Round 1: accept with fixes.**
- F1 Medium: a `-h` / `--help` word anywhere in the line, e.g. `--quote "ok -h"` or `# -h`, silenced the hook. Fixed by
  removing the exemption.
- F2 Low: whether a hook `ask` beats a settings allow rule was unverified. Docs read (code.claude.com/docs/en/hooks and
  /permissions): in auto mode a hook `ask` goes to the person; ask-over-allow is not stated outright. Recorded as an open
  question in ADR-0029, to be checked in the trial.
- F3 Low: launcher upper case (`PLS.py`) was not matched; fixed (also for `--yes`).
- F4 Low: a commit message or `echo` naming `pls gate` asks. Kept: it fails safe. Documented and tested.
- F5 Low: stale docstring and `docs/architecture.md` row; fixed.
- F6 Low: missing test cases; added.

**Round 2: accept.**
- R2-1 Low: README line wrap; fixed.
- R2-2 Low: criterion 3 wording. The help of a recording command now asks on purpose; read-only commands stay silent.

Evidence:
- New test fails on the parent: 18 failures, 1 error.
- 853 tests OK; node 16/16.
- Python 3.10 not runnable locally (CI runs it).

## Item 2 — F-03 hooks reported when missing or broken (+ F-13 missing profile / launcher)

Reviewer: `pls-x-reviewer`, opus, effort high. Working tree against `94aa632`. `git status` unchanged by the reviewer.

**Round 1: accept with fixes.**
- M-1: `skills sync` crashed half-way on a bad settings file. Fixed: it validates in memory first and refuses with
  "nothing was synced".
- M-2: an OS-unreadable settings file crashed `status`. Fixed: said as a warning.
- M-3: `disableAllHooks` was not detected. Fixed: reported from `settings.json` / `settings.local.json`. That Claude Code
  honours the key is taken from its settings docs, not verified in a session.
- L-1: skip decorator misplaced; fixed.
- L-2: Git Bash discovery; added `<git>/../bin`, WindowsApps excluded.
- L-3: the self-test used a 60 s timeout; it now uses the installed timeout.
- L-4: ADR-0029 and the architecture tree updated. The lifecycle skill was not edited (messages say "the person runs
  `pls hook install`"); the F-13 count part is moved to item 6.

**Round 2: accept.** Low items remained:
- R-1: bash next to `ucrt64/bin/git.exe`; fixed (two levels up tried).
- R-2: message wording; fixed.
- R-3: user-level settings and managed policy not checked; already listed in ADR-0029.

Evidence:
- New tests error on the parent (6).
- 859 tests OK; node 16/16.
- The real Git Bash run of `pls hook check` passes on this machine.
