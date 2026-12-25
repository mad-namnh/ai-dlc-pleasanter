# Plan — admit status controls naming Groups / Users

- **Date / branch / parent commit:** 2026-12-25 / `brownfield-adr` / `bf4eeaa`
- **Objective:** `pls scope` / `release-plan` stop refusing a status control that names `Groups` or `Users`; then the local tag `v0.3.4`. Announced to Nam with its limits before the rerun; Nam ran the probe.
- **Tier:** Standard.
- **Scope:** `tools/pls/pls_scope.py` `unverified()`, its test, KB D53 (verified), ADR-0006, ADR-0023, CHANGELOG, HANDOFF; a second commit for the release line.
- **Out of scope:** `Depts` (no evidence, stays refused); principal mapping (unchanged, ADR-0006); push and merge (Nam).
- **Acceptance criteria:**
  1. A status control naming only `Groups` / `Users` is no finding; one naming `Depts`, alone or with others, still is.
  2. The new test fails on `bf4eeaa`; Python 3.12, 3.10 and node suites green.
  3. Raw ids in these lists are still refused by the existing mapping rules (no change there).
  4. Documents say what the evidence shows: `Groups` enforced, `Users` stored shape only.
- **Subagents planned:** `pls-kb-curator`, `pls-x-reviewer` (sonnet, medium).
