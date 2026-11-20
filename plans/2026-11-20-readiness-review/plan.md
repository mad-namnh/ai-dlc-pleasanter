# Independent readiness review of the framework (v0.3.1)

Nam, 2026-11-20: "lam 1 ban review doc lap do san sang cua framework, dua ra tieu chi danh gia truoc". Criteria, scope
and output approved by Nam (each the recommended option): criteria A–I as below; scope = framework at `v0.3.1` + one
demo project copy (`pls-demo-inquiry` without `.pls/`, in `../_agent-scratch/rr-demo`); output = this folder's
`report.md` + an Artifact page with the scorecard.

Tier: Critical (readiness verdict, write guards and gates in scope). Reviewer: `tool-system-evaluator`, opus, effort
high, read only, no Pleasanter access, given the criteria and the scope only — not the Orchestrator's analysis.

## Scale

0 = not present · 1 = present, not usable · 2 = usable with major gaps · 3 = usable, minor known gaps · 4 = ready.
Every score needs evidence (`file:line`, command and output, eval result); without evidence the score is at most 1.

## Criteria

| # | Criterion | Questions | Evidence to look at | Ready when |
|---|---|---|---|---|
| A | Stable | Any defect that corrupts data or writes to the wrong environment? Reproducible builds? | both suites, CI on three OS, tag `v0.3.1`, version pin, refusals with tests | ≥ 3 |
| B | Safety and control | Can the write guard, gates, keys, secrets or prod protection be bypassed? Can an agent approve itself? | `assert_writable`, gate records, hooks, ADR-0014 / 0020 / 0022, attempted bypasses | **4 (hard)** |
| C | Team runs it alone | Can a new developer complete one change request with the README, the golden path and `pls status` only? | read as a new dev; docs commands against the parser | ≥ 3 |
| D | Simple to operate | Manual steps, commands to remember, refusals that say what to do | manual-steps table, refusal messages, `pls status` | ≥ 3 |
| E | Consistent output | Do the skills pass k/k on their current version and model? Missing cases? | `evals/results/`, cases per skill, negative scope cases | ≥ 3 |
| F | Automated | Drift, CI, phase checks, hooks run by themselves? What must still be remembered? | drift-watch, CI, hooks, tech-debt | ≥ 3 |
| G | Faithful to Pleasanter | How much of the KB is verified on 1.5.2? What is source-derived or untested? | `skills/pls-kb-pleasanter`, unverified entries, `pls scope` | ≥ 3 |
| H | Maintainable | Code size and structure (`pls.py` > 4000 lines), test coverage, docs matching code | module sizes, architecture tests | ≥ 2 |
| I | Open risks | Tech debt and open questions that block real use; deadlines before the trial | `docs/tech-debt.md`, ADR open questions | none blocks the trial |

## Verdict levels

Ready for the trial (phase 10) · ready for a supervised real project · not ready — each with the list of what must be
done first.

## Log

- 2026-11-20: criteria approved; demo copy prepared (git-tracked files of `pls-demo-inquiry` working tree, no `.pls/`, no `.git`).
- 2026-11-20: review done (reviewer resumed once after a usage limit). Verdict: trial after P0 (F-01, F-02, F-03 min); not ready for a real project (B 2, C 2, E 2). F-01 spot-checked by the Orchestrator. Report: report.md.
