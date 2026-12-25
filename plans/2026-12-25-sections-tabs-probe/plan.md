# Plan — round-trip probe D52: editor sections and tabs

- **Date / branch / parent commit:** 2026-12-25 / `brownfield-adr` / `ec3cbbd`
- **Objective:** evidence that `Sections`, `SectionLatestId`, `Tabs`, `TabLatestId` survive `updatesite` → export, so they can enter `VERIFIED_KEYS` (ADR-0023). They block most site releases of the trial project.
- **Tier:** Standard (one probe definition and an unverified KB row; no `pls` code).
- **Scope:** probe `D52-editor-sections-and-tabs`, its index entry (`verified_on: []`), rows in `behaviours.md` / `schema.md`, KB version.
- **Out of scope:** `VERIFIED_KEYS` (only after the probe passes on dev); status controls naming principals (own probe); screen behaviour.
- **Files:** `skills/pls-kb-pleasanter/**`, `skills/README.md`, `HANDOFF.md`, this folder.
- **Invariants and ADRs touched:** I9, ADR-0001, ADR-0009, ADR-0023.
- **Stop points expected:** 5 — `pls kb-verify --env dev` writes to dev: Nam runs it.
- **Acceptance criteria:**
  1. The probe loads and passes `check_probe`; it sends no mail, script or principal.
  2. It checks the four keys and the `_Section-n` / `_Tab-n` layout as whole values, not only single fields.
  3. The KB says source-derived / not verified, what the probe contained and what it does not cover.
  4. `VERIFIED_KEYS` is unchanged.
  5. Both suites green; review without open Critical / High.
- **Tests:** existing suites (probe loading, KB row and index rules).
- **Subagents planned:** `pls-kb-curator` (writes the KB), `pls-x-reviewer` (sonnet, medium).
- **Documents in the same commit:** `skills/README.md` (KB 0.37), `HANDOFF.md`.
