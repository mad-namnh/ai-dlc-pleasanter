# ADR-0004: Data-impacting changes and a dedicated gate

- **Status:** Accepted (2026-11-05) — Option A; Option B when a customer-side runner exists. Amended 2026-11-15 (nothing to convert) and 2026-12-26 (records, but no conversion; Nam)
- **Date:** 2026-11-04
- **Related:** review-findings A1, D4, ADR-0001, ADR-0002

## Context

On sites that already hold data, some configuration changes are effectively schema changes. Configuration can be rolled back from a snapshot; data cannot. Changes need automatic classification and a dedicated gate for the risky kind.

Spike round 1: omitting a column definition in an `updatesite` payload removes the definition (the column falls back to defaults). The effect on existing cell data has **not** been verified on a site with data yet.

## Open questions

- [x] Does removing a column definition via `updatesite` affect stored values? — **No** (1.5.2, probe 2026-11-05, D12): the value is hidden, survives API updates, and **reappears** when the slot is defined again.
- [x] Removing a choice / status in use — value stays on the record; the edit screen offers it as an orphan option (D12).
- [x] Bulk upsert — works with `Keys` (update matched, create others, D13). API updates create **no record versions** (D14) → a backup is the only way back.
- [ ] Effect of formula / display-type / validation changes on stored values — *later probe, when a slice needs it*
- [ ] Multiple selection and choice control (settings coverage WS3b): is a multi-select value stored as a JSON array, and what does a save through radio buttons store on a multi-select column? `classify` treats both changes as data-impacting until a probe shows it (source-derived, 2026-11-16)
- [ ] Bulk upsert volume limits and performance — *first real migration*
- [ ] Does the items API `get` return a record unchanged when nobody changed it (no volatile field, same order of a stored list)? The no-conversion check compares whole records; a volatile field would make it refuse always, never pass wrongly — *first no-conversion release on dev*
- [ ] Does the customer require a DB backup before such changes? — *Customer IT (TD-02)*
- [ ] Does an administrator / site-manager key see every record of a site through the items API `get` (record permissions, default view filters)? The nothing-to-convert check counts what the key sees — *kb-verify probe (TD-53)*

## Proposed classification

| Class | Examples | Gate |
|---|---|---|
| **Config-only** | Labels, ordering, views, notifications, styles | Standard gate |
| **Data-impacting** | Reusing / repurposing a column slot, removing a column that holds data, changing choices in use, changing formulas that recompute values, changing workflow so old statuses become invalid | Dedicated gate: migration script + dry run on a copy of the data + rollback plan + business approver on the customer side |
| **Permission-impacting** | Site/record/column permission changes | Dedicated gate: permission matrix before/after |

## Options

### Option A — Classify with static rules on the diff
- Pros: deterministic, explainable
- Cons: the rule list must be maintained

### Option B — Static rules + query production for whether a slot holds data
- Pros: more accurate (removing an empty column ≠ removing a column with data)
- Cons: needs read access to production (via runner/operator)

## Decision

**Option A now, Option B once a customer-side runner exists (ADR-0003).**

Probes changed the meaning of "data-impacting": on 1.5.2 configuration changes do not *destroy* stored values (D12), they *hide or orphan* them, and a later reuse of the slot makes them visible again. The risk is wrong meaning, not lost bytes. So:

1. `pls classify` marks as data-impacting: column definition removed, choices/statuses removed, formula/default changed (static rules, D11/D12).
2. `pls plan` / `pls release-plan` **refuse** a data-impacting change unless `--migration DIR` holds:
   - `migration.json` — `site`, `keys` (business identifier columns for `bulkupsert`), the conversion (mapping or data), `rollback`; `pls migrate` sends only explicit `data` (the result of a mapping, as checked in the dry run) and, with `--rollback`, only `rollback.data` that a person prepared from `backup/`;
   - `backup/` — every record of the affected site exported **before** the change (`pls backup` over HTTP; needed because of D14);
   - `dry-run.md` — log of the conversion run on a copy of the site with a copy of the data.

   **Nothing to convert.** When the affected site holds no records, `migration.json` may say `"nothing_to_convert": true` with `"data": []` instead of `keys`, the conversion and `rollback` (an explicit flag; empty data alone is still refused). `backup/` and `dry-run.md` stay required as for any migration. The folder's `site` must be a site of the release with a data-impacting change. It is not allowed for production: `pls package` and a plan for a `role: prod` environment refuse it, because its check runs only through `pls migrate` and `pls apply`. `pls migrate` sends nothing: it reads the site live and records the folder as migrated only when the operator's key sees 0 records there (the API lists only records the key may read — KB D36), otherwise it refuses. `pls apply` reads each such site again after the confirmation, right before the first configuration write, and refuses the whole release, writing nothing, if any record is visible by then; a record created after that read and before `updatesite` is not caught (Pleasanter has no conditional write). `--rollback` skips such a folder (it sent nothing) and rolls back the others.

   **Records, but no conversion.** When the site holds records and the approved design converts none of their values (e.g. a removed column whose values stay hidden in the slot, D12), `migration.json` may say `"no_conversion": {"design": "DES-…", "reason": "…"}` with `"data": []`, and nothing else besides `site`. No value is sent: an identity `bulkupsert` only to satisfy the check would write customer data for no reason (D14: without a version). What stands in for the conversion:
   - **the decision** — the DES named must be classified data-impacting, have an element for the site, hold a standing G2 approval by an approver of the profile and be unchanged since. Who decided is read from the gate record, not from the folder. `pls` does not read the prose of the DES: that it converts no value is the folder's claim, shown with its reason at the confirmation of `pls migrate` and kept in `plan.json` (TD-79). It replaces `dry-run.md`, `keys` and `rollback`: there is no conversion to try or to undo;
   - **the backup** — still required. `pls migrate` reads the site live and records the folder as migrated only when one backup in `backup/` equals the records the operator's key sees now, record by record. `pls apply` repeats this, and the check of the design, after the confirmation and right before the first configuration write; on a difference it writes nothing. A new backup in the same folder and a second `pls migrate` settle it, as long as the release is planned. A record changed after that last read is not caught (as above).

   A release that uses this kind needs a migration folder for **every** data-impacting site (checked by the plan and again by `migrate` and `apply`), so one declaration never stands for a site nobody decided about. Not for production, for the same reason as nothing-to-convert. `--rollback` skips such a folder: the way back is the configuration rollback, which defines the columns again (D12).
3. Order at release time: backup → conversion (`bulkupsert`) → configuration change → verification; rollback = configuration rollback + `bulkupsert` of the backup. Enforced by `pls migrate` (HTTP, guarded like `apply`; each run recorded in `plan.json` `migrations_run` before the call, `uncertain` when no answer arrives) and by `apply`, which refuses a release whose migrations have not run. Open question: whether records read back by `get` (with ids, timestamps) can be sent to `bulkupsert` unchanged on 1.5.x is not verified, so pls does not build a rollback from `backup/` itself. For a nothing-to-convert folder the conversion step is the live emptiness check, repeated by `apply`.
4. The slot ledger never re-allocates a slot that held data (D12 makes old values resurface).
5. Business approver on the customer side signs the migration at G4.

## Consequences

- The CLI needs a change-classification command, run in CI, with the result shown in the diff report.
- Each data-impacting change has a migration folder: script, dry-run log, rollback.
- As built (2026-11-15, settings coverage `plans/2026-11-15-settings-coverage/`): Pleasanter 1.5.2 records calculations in `SiteSettings.Formulas[]`, not in a column, so Decision 1's "formula changed" covers `Formulas[]` added / changed / removed (data-impacting; whether existing records are recomputed is source-derived only — the screen has 同期 / `SynchronizeFormulas`, no API route). Permission-impacting also covers `StatusControls[]` and the `Groups` / `Users` / `Depts` access lists of views, exports and dashboard parts.
- As built (2026-11-16, settings coverage WS2.3): `Columns[x].MultipleSelections` switched on, off, added or removed is data-impacting — a multi-select column's stored values are read as a JSON array of choices and a single-select one's as the value itself (Pleasanter_1.5.2.0 `ToExportExtensions.cs`, `ToDisplayExtensions.cs`; source-derived, not probed). An explicit `false` added or removed changes nothing (Pleasanter records only `true`) and stays config-only. `ChoicesControlType` (drop-down or radio buttons) changed is data-impacting too, not verified: radio buttons ignore multiple selection and show a stored JSON array as nothing selected (`HtmlFields.cs`, `HtmlControls.cs`), and the save path was not read. A whole column definition added is classified like any added column; reuse of a slot that already holds data is the slot ledger's concern, not `classify`'s.
- As built (2026-11-18, settings coverage WS2, TD-63; classes chosen by Nam 2026-11-18): six site switches whose stored shape is verified (KB D44, D46, D47) have rules of their own; what they do is read from the Pleasanter_1.5.2.0 source, not probed. **Permission-impacting:** `ServerScriptsAllDisabled` (every server script of the site stops, including guards written as scripts — D25, D42), `AllowMigrationMode` (an API create / update or an import with MigrationMode may then set Creator, Updator, CreatedTime, UpdatedTime), `AllowPhysicalDeleteHistories` (history versions may be removed for good where the server parameter History.PhysicalDelete allows it). **Config-only, named:** `ScriptsAllDisabled` and `HtmlsAllDisabled` (client scripts / HTML parts off), `ExtendedHeader` (free HTML in the page head; the message says when it holds a script or an event handler, which no lint checks). The six keys joined `VERIFIED_KEYS` with these rules.
- As built (2026-11-15, from the store-promo trial: a first master load was dropped from a config-only plan): a `--migration` folder given for a release that is **not** data-impacting — a data load such as a first master load — gets the same folder checks, is kept in `plan.json` and gets the same order (`pls migrate` before `apply`, `apply` refuses until it has run). Because the load runs before the configuration, it goes in a release of its own, **after** the release that defines the site's columns and keys: how `bulkupsert` behaves on columns or keys the site does not define yet is not verified on 1.5.x. The P5 skill text does not say this yet (tech debt).
