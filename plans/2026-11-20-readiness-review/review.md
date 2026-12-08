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

## Item 3 — F-04 shell commands near records and keys

Reviewers: `pls-x-reviewer`, opus, effort high. Working tree against `54b7082`; `git status` unchanged by every reviewer.

- **Blocklist design.** Rejected twice:
  - multi-line commands, the `pls.py` exemption, `cd .pls`;
  - then globs read as `.pls` (false denials), `cat < .pls/…`, `curl -d @…`, `<<<` hiding lines.
- **Allow-list design** (Nam: "Đảo sang allow-list"). A fresh reviewer rejected it with one Critical: key reads via
  `.p''ls`, `.pl{s,}`, `cd .pls/exports && cat ../…`. It also found High items: joined operators, `<(…)`, heredocs
  fed to bash, globs past the root, `--output` / `git -c`.
- **Decision (Nam: "Hook làm lan can + WSL2 trước dự án thật"):** the hook is a guardrail against mistakes, not a
  security boundary. The boundary for keys is Claude Code's sandbox in WSL2 (TD-76). The sandbox contract was read in
  code.claude.com/docs/en/sandboxing on 2026-11-20: the sandbox does not run on native Windows.
- **Guardrail review, 4 rounds with the same reviewer:**
  - Round 1: accept with fixes; 1 High (folder kept between calls) and 11 Medium/Low; all fixed.
  - Round 2: accept with fixes; 1 High (unquoted `$(…)` argument); fixed.
  - Round 3: accept with fixes; 2 Medium (`$(…)` with parentheses inside, 1–2 letter git prefixes); fixed after the
    round (fail-safe deny; any `--x` prefix).
- **Open by design, documented as limits:**
  - brace and ANSI-C expansion, POSIX classes, extglob;
  - commands that name no protected path;
  - `git checkout <older commit>`.
- **Not verified:**
  - that Claude Code fills the hook's `cwd` with the folder kept from an earlier `cd` (to check in the trial);
  - Windows 8.3 / trailing-dot behaviour when writing.
- **Evidence:** the new test file fails on the parent hook (219 subtests at round 3, more after); 866 tests OK; node
  16/16.

## Item 4 — stg writes need gate records on the shared remote; CODEOWNERS template

Reviewer: `pls-x-reviewer`, opus, effort high. Working tree against `3c99950`; `git status` unchanged by the reviewer.

**Round 1: accept with fixes.**
- F1 High: the docs claimed review before the write; the owner's own records were deadlocked.
  - Orchestrator's decision: the check guarantees visibility on the remote, not review. Docs say so; there are two
    code owners.
- F2: ignored, skip-worktree and assume-unchanged records, and a local-branch upstream. Fixed.
- F3: the check ran mid-run and after the confirmation. It now runs once, before the confirmation.
- F4: `pls test --release` was not covered; covered now.
- F5: a record withdrawn on the remote was not seen; "git pull" is now refused.
- F7 and F8: test gaps, CODEOWNERS paths, a placeholder warning. Fixed.
- F6 (ADR-0014 TB-3, TD-17): moved to batch item 7.

**Round 2: accept with fixes (Low only).**
- R2-1: bootstrap and migrate refusal tests added.
- R2-2: the hooks test now asserts the exact warning list; the empty dev assertion was removed.
- R2-3: hidden files are named; stderr is used only on failure.
- Kept: the demo-project CODEOWNERS warning. It is true that no code owner is set.

Evidence:
- New tests fail on the parent by assertion.
- 876 tests OK; node 16/16.
- Not verified: GitHub's Code Owners rules (no network).

## Item 6 — F-07 docs, F-13 counts, F-02 owner check in the golden path

Reviewer: `pls-x-reviewer`, sonnet, effort medium (Standard). Working tree against `866153c`. Verdict: accept with
fixes, 2 Low findings, both fixed:
- "KB D16" removed;
- clearer link text to the shared-remote bullet.

Evidence: the new status assertion fails on the parent copy; 876 tests OK; node 16/16. Not verified: a new developer
following the golden path end to end (trial phase 10).

## Item 7 — ADR-0014 accepted for demo, ADR-0008 Accepted, TD-17/29/35

Reviewer: `pls-x-reviewer`, opus, effort high. Working tree against `5e9ad04`.

**Round 1: accept with fixes.**
- H-1: rows read as accepted for `cstg` too. Fixed: "`demo` only, `cstg` not decided", with Nam's words in every row.
- M-1 to M-4: the amendment and TD-17 overstated the controls. Fixed:
  - CODEOWNERS names are placeholders;
  - review happens after the write and is not required;
  - limits for a local-folder remote and a force-pushed branch;
  - the hook fails open;
  - TB-14 quotes Nam only and marks the stg check as not verified.
- M-5: stale references in ADR-0021 and ADR-0024. Fixed.
- L-1 to L-3: fixed or noted. L-2 is for Nam: the amendment form also covers TB-1, TB-12 and TB-14.

**Round 2: accept with fixes.**
- N-1 Medium: the round-1 fix had edited ADR-0008's Decision section, a stop point. Reverted; the pointer to ADR-0024 is
  now on the Related line, so ADR-0008's Decision text is as Nam accepted it.
- N-2 to N-5 Low: fixed.

Evidence: 876 tests OK.
