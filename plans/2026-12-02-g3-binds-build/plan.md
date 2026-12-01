# Plan — G3 binds the build; re-score follow-ups

- **Date / branch / parent commit:** 2026-12-02 / `brownfield-adr` / `6b43425`
- **Origin:** re-score at `ddd2ffa` (`../2026-11-21-readiness-to-trial/rescore-2026-12-02.md`): not ready, B = 3.
- **Nam (2026-12-02, "làm như đề xuất"):** R-01 accepted for the trial with PR review of every `gates/` diff;
  TD-71 fixed (not re-deadlined); P5 case 001 at 2/3 accepted for readiness (deterministic ADR-0010 guard);
  small code / doc items done in one task.
- **Tier:** Critical (gate records, release-plan guard).

## Items (one per commit)

| # | Item | Finding |
|---|---|---|
| 1 | G3 approval stores `bound_build` (sha256 of `config/`, LF); `release-plan` outside dev refuses a later change or an unbound G3; tests; ADR-0029 As built, CHANGELOG, TD-71 closed | R-05, TD-71 |
| 2 | Docs: README §8 release-user checks are detection, not a boundary; README §15 skill versions; TD-51 closed (found done in `581bf7d`) | R-02, R-06, TD-51 |

- **Not in this task:** tag v0.3.2 and README release line (owner, after merge); R-03 hook spellings, F-08 path forms
  (optional, not requested); owner steps of the re-score (release user, stg http-check, remote protection).
- **Verification:** new tests failing on the parent; py3.12, py3.10, node suites; independent review (`pls-x-reviewer`,
  opus, high; ≤ 2 rounds).
- **Subagent budget:** 2 (review rounds).
