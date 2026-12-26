# Plan — migration folder for a data-impacting release that converts no value

- **Date / branch / parent commit:** 2026-12-26 / `brownfield-adr` / `0c02d56`
- **Objective:** `pls` accepts a data-impacting release on sites that hold records when the approved design converts no value, without sending data and without weakening the other migration rules.
- **Tier:** Critical — migration guard, gate records, data integrity
- **Scope:** a third kind of migration folder, `no_conversion`, in `plan`, `release-plan`, `migrate`, `apply`, `package`
- **Out of scope:** skill texts (TD-52 covers them, with their eval); TD-54 and TD-55 for the existing kinds; the browser runner (TD-56)
- **Files:** `tools/pls/pls_no_conversion.py` (new), `pls_migrate.py`, `pls.py`, `pls_package.py`, tests, ADR-0004, architecture, tech debt, HANDOFF
- **Invariants and ADRs touched:** I2, I4, I7; ADR-0004 (amended; Nam 2026-12-26: "dong y, sua framework di")
- **Stop points expected:** 1 (ADR Decision) — settled by that answer
- **Acceptance criteria:**
  1. The folder names a reason and a DES; the DES must be data-impacting, name the site, hold a standing G2 approval and be unchanged since. Otherwise refused at plan and at migrate.
  2. A backup stays required. `migrate` sends nothing and passes only when a backup in the folder equals the records of the site read live; `apply` repeats this after the confirmation and before the first write.
  3. A stale backup is no dead end: a new backup in the same folder and a second `migrate` pass while the release is planned.
  4. Refused for production (`release-plan`, `plan`, `package`).
  5. When a release uses this kind, every data-impacting site of it needs a migration folder.
  6. Malformed or mixed declarations are refused, never read as another kind.
  7. The other two kinds behave as before; messages show record ids and field names, never values.
- **Tests:** new `test_no_conversion_migration.py`; suites on Python 3.12, 3.10 and node
- **Subagents planned:** `pls-x-reviewer`, opus, effort high
- **Documents to update in the same commit:** ADR-0004, `docs/architecture.md`, `docs/tech-debt.md`, `HANDOFF.md`
