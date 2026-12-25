# Review — round 1 (pls-x-reviewer, sonnet, medium), 2026-12-25

Working tree against `ec3cbbd`. **Verdict: accept.** No Critical, High or Medium finding. Criteria 1-4 met; 5 (full suites) run by the Orchestrator.

| ID | Severity | Finding | Disposition |
|---|---|---|---|
| L1 | Low | KB row did not say that saving the editor columns on the screen rebuilds `Sections` from the placed `_Section-n` names, so an unplaced section is dropped (SiteSettings.cs l.4228-4256) → drift | Fixed: behaviour, consequence and control added to D52 |
| L2 | Low | The API part had no negative control | Fixed: `ClassC` on no list, expected absent from the get (D22) |
| L3 | Low | Missing limits: latest id 0, `GeneralTabLabelText` with tabs, status controls | Fixed: listed under "Not covered" |

Not verifiable without a server: that the values are stored as sent, that the export adds no keys, the API part, the screen.
Round 2 not run (Low fixes only).
