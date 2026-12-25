# Log

2026-12-25 | D53 passed on dev (../2026-12-25-status-control-principals-probe/evidence-kb-verify-2026-12-25-dev-run-2.md)
2026-12-25 | pls_scope.unverified refuses only Depts; the two new tests fail on `bf4eeaa` (2 failures) and pass here
2026-12-25 | pls-kb-curator (inherit): D53 verified on 1.5.2 within the probe's limits, D42 cross-reference, schema row, index | subagent calls 1/6
2026-12-25 | read-only check of the 23 site.json of pls-playboard: 0 components without evidence (before: 2 status controls)
2026-12-25 | pls-x-reviewer (sonnet, medium): accept, 4 Low | subagent calls 2/6, review rounds 1/2
2026-12-25 | the old test "naming principals stays unverified" is replaced, not relaxed for the suite's sake: the task reverses that rule for Groups / Users on probe evidence; Depts and Users -1 keep a refusal test
2026-12-25 | first full-suite run stopped by the Orchestrator to fix L1 / L2; it gives no result
2026-12-25 | pls-kb-curator resumed: D53 names the Users -1 exception | subagent calls 3/6
2026-12-25 | committed after Python 3.12, Python 3.10 and node suites on the final tree (run in parallel); next: release line v0.3.4, local tag; push is Nam's
2026-12-25 | release line v0.3.4 (README, CHANGELOG, HANDOFF); tag set locally after the suites on that tree
2026-12-25 | CI of PR #4 failed on Linux (3.10 and 3.12): two tests of test_decision_records_need_the_person_at_a_terminal.py compared a file list in the order the file system returned it. Same files, other order; pls itself not affected. Fixed by sorting; shown failing before and passing after with the listing reversed
