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
