# Log

2026-12-25 | Nam approved the probe before the v0.3.4 tag
2026-12-25 | source read at Pleasanter_1.5.2.0: StatusControl.cs, IssueModel.cs l.3627-3652 (ResultModel l.3309 the same), Context.cs HasPrivilege
2026-12-25 | pls-kb-curator (inherit): D53 probe, index, behaviours.md, schema.md; it corrected the brief: a privileged user is always covered by a control (Accessable is true), not exempt — confirmed in the source | subagent calls 1/6
2026-12-25 | pls-x-reviewer (sonnet, medium): accept with fixes, 4 Low, all fixed; curator resumed | subagent calls 3/6, review rounds 1/2
2026-12-25 | final tree: Python 3.12 full suite exit 0, node exit 0 (no Python file changed, 3.10 not run); committed locally; open: Nam runs pls kb-verify --env dev, then pls_scope.py
2026-12-25 | Nam ran kb-verify: D53 error — stored shape ok, the administrator's create into 100 refused (403). Probe design fault: the creator is itself covered by control 1; D42's row already expected a create into a read-only status to be refused, missed by author and review
2026-12-25 | decision: the administrator creates in 900, accounting (not named) moves the record to 100, the rest unchanged; entry stays unverified until the rerun
2026-12-25 | pls-kb-curator (inherit): probe steps, D53 row, schema row; pls-x-reviewer (sonnet, medium): accept with fixes, 3 Low, all fixed in wording | subagent calls 5/6, review rounds 2/2
2026-12-25 | committed after both suites on the final tree (no Python file changed, 3.10 not run); open: Nam reruns pls kb-verify --env dev, then pls_scope.py
2026-12-25 | Nam reran kb-verify: D53 pass (evidence run 2). Closed; the scope change is its own task: plans/2026-12-25-status-control-principals-scope/
