# Plan — readiness to the trial: close the re-score gaps (B to 4, E to 3 on the trial path)

- **Date / branch / parent commit:** 2026-11-21 / `brownfield-adr` / `5b01a00`
- **Objective:** close the gaps of the independent re-score of 2026-11-21 (`../2026-11-20-readiness-review/rescore-2026-11-21.md`)
  until an independent reviewer gives the verdict "ready for the trial" with evidence. No threshold is lowered.
- **Tier:** Critical — approver rules, write confirmation on stg, hooks, permission rules.
- **Stop condition (Nam, 2026-11-21, AskUserQuestion: "Sẵn sàng cho trial (Recommended)"):** B = 4; A, D, F, G, H at
  their thresholds; I nothing blocks the trial; E ≥ 3 for the skills on the trial path. C stays 2 until the trial
  itself measures it (a real developer is the evidence; it cannot be produced by code).

## Decisions (Nam, 2026-11-21, AskUserQuestion)

- N-01: "Bắt gõ ở terminal (Recommended)" — `gate`, `profile set`, `review`, `jobs-verified`, `refs --keep/--ref`
  record only after the person types a confirmation at a real terminal; the agent hands over the exact command.
- N-05: "Cấm --yes trên stg (Recommended)" — `--yes` only for dev; stg always typed at a terminal.
- Target: "Sẵn sàng cho trial (Recommended)".
- Evals: "Chạy hết (Recommended)" — P3 config k = 3, P5 k = 3, P4 case 001 re-graded under the patched rubric, one
  baseline run for P1.

## Items (one per commit)

| # | Item | Finding |
|---|---|---|
| 1 | Decision records need the person at a terminal (`pls_person.py`; gate, profile set, review, jobs-verified, refs --keep/--ref); refusal prints the exact command | N-01, F-01 |
| 2 | `--yes` refused outside dev (apply, bootstrap, migrate, test); stg typed at a terminal | N-05 |
| 3 | Hook matcher covers Grep, Glob, PowerShell; `~/.pls` and paths outside the project | N-02 |
| 4 | `hook install` merges the template's deny / ask rules; `problems()` reports missing ones | N-03 |
| 5 | `status` warns when `.github/CODEOWNERS` is missing | N-06 |
| 6 | Skill texts (lifecycle, P1, P3 config, P5, onboarding, spec-recovery), README, golden path, ADR amendments, CHANGELOG for v0.3.2 | N-01, N-04, N-05 |
| 7 | Independent code review of 1–6 (`pls-x-reviewer`, opus, high) | — |
| 8 | Evals: approved batch + re-evaluation of skills whose text changed in 6 (ask Nam for the extra batch) | E |
| 9 | Independent re-score (`tool-system-evaluator`, opus, high); repeat 1–8 for what fails | all |

- **Out of scope:** TD-76 sandbox, TD-17 review before a stg write, F-05, F-08, F-09, F-12 (not trial blockers per the
  re-score); a real-project verdict.
- **Owner steps (Nam, not code):** stg key only in his own terminal environment (not readable by an agent session);
  stg http-check with a developer key, recorded; his sessions without a `python pls.py *` allow rule; tag `v0.3.2`.
- **Invariants / ADRs:** I4 (decisions are the person's), ADR-0014 TB rows, ADR-0024 (standing permission, dev only —
  unchanged), ADR-0008.
- **Stop points expected:** item 1 of section 1 (ADR Decision text) → amendments with Nam's words; protected paths
  (`templates/project/CLAUDE.md`, `evals/**/expected.md`) → patches for Nam.
- **Tests:** each item: new tests failing on the parent commit; both suites green before every commit.
- **Subagents planned:** reviewer ×1–2, re-score ×1 (budget 6), eval runs as approved.
