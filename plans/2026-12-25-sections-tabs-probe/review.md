# Review — round 1 (pls-x-reviewer, sonnet, medium), 2026-12-25

Working tree against `ec3cbbd`. **Verdict: accept.** No Critical, High or Medium finding. Criteria 1-4 met; 5 (full suites) run by the Orchestrator.

| ID | Severity | Finding | Disposition |
|---|---|---|---|
| L1 | Low | KB row did not say that saving the editor columns on the screen rebuilds `Sections` from the placed `_Section-n` names, so an unplaced section is dropped (SiteSettings.cs l.4228-4256) → drift | Fixed: behaviour, consequence and control added to D52 |
| L2 | Low | The API part had no negative control | Fixed: `ClassC` on no list, expected absent from the get (D22) |
| L3 | Low | Missing limits: latest id 0, `GeneralTabLabelText` with tabs, status controls | Fixed: listed under "Not covered" |

Not verifiable without a server: that the values are stored as sent, that the export adds no keys, the API part, the screen.
Round 2 not run (Low fixes only).

# Review — recording the result and admitting the keys (pls-x-reviewer, sonnet, medium), 2026-12-25

Working tree against `f16e621`. **Verdict: accept with fixes.** The guard change is exactly the four keys.

| ID | Severity | Finding | Disposition |
|---|---|---|---|
| F1 | High | `test_adopt.py:80` used `Tabs` as its example of a component without evidence and now fails | Fixed: the fixture also holds `PermissionForUpdating` (still without evidence), which must be reported; `Tabs` must not be. The check is not weaker |
| F2 | Medium | HANDOFF: "2 sites" with status controls naming principals; it is 2 controls on one site | Fixed |
| F3 | Low | HANDOFF "Still open in that project" still named Sections / Tabs | Fixed, with the pin to `v0.3.3` |
| F4 | Low | Evidence file: framework commit not in the raw report, version recorded earlier, a site id | Fixed |

The High fix is a test fixture change shown by the suites below; no further review round.
