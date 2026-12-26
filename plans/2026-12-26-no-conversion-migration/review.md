# Review — `no_conversion` migration folder

Round 1, `pls-x-reviewer` (opus, high), working tree against `0c02d56`. Verdict: **accept with fixes**. F1–F4 reproduced by the reviewer on the fake server.

| Id | Severity | Finding | Disposition |
|---|---|---|---|
| F1 | High | a G2 record by someone who is not an approver of the profile was accepted as the decision | fixed: judged as `GT.require` does; test |
| F2 | Medium | a design rejected or edited later blocked `migrate --rollback` of the other folders | fixed: folders that sent nothing are left out of the rollback's folder checks; test |
| F3 | Medium | `Client.backup_records` stopped at a short page although `TotalCount` said more, so two equally cut reads compared equal | fixed: pages follow the rows received, a read below `TotalCount` raises; test. Whether Pleasanter caps `PageSize` is not verified |
| F4 | Medium | coverage of the data-impacting sites was checked by the plan only | fixed: checked again by `migrate` and `apply`; test |
| F5 | Medium | nothing checks that the DES itself says "no conversion"; the folder's reason was not shown | minimum fix: reason shown at the confirmation and kept in `plan.json`, worded as the folder's claim; the front matter field is TD-79 (Nam's design choice) |
| F6 | Low | unknown extra keys were ignored although the ADR says "nothing else" | fixed: allow list; test |
| F7 | Low | "fix the data and run again" after a stale backup | fixed: "nothing was sent" |
| F8 | Low | TD-53 deadline and the checks line of the architecture did not name the new kind | fixed |
| F9 | Low | production refusal tested through the helper only; no stg test of a new backup after G4 | tests added for `plan`, `release-plan` and stg |

Not verified: real Pleasanter 1.5.x — whether `get` returns an unchanged record identically (ADR-0004 open question) and in a stable order on Issues sites. Both can only make the check refuse, not pass.

## Round 2 (last) — verdict: accept

F1–F9 checked again in the code and by reproduction: resolved, or recorded (F5, TD-79). Three new Low findings, all fixed after the round and not reviewed again:

| Id | Finding | Disposition |
|---|---|---|
| R2-1 | an empty last page without a total hid a short read | the highest total any page reported counts; test |
| R2-2 | with `--yes` the reason was not shown before the run | printed; test |
| R2-3 | the architecture's checks line could be read as "nothing_to_convert needs no dry-run" | reworded |

Not verified on a real server: whether `TotalCount` counts records the key cannot read. If it does, `pls backup` and both read-only checks refuse for such a key (safe, but surprising).
