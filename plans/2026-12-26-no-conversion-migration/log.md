# Log

2026-12-26 | Nam: "dong y, sua framework di" — ADR-0004 amended (stop point 1 settled)
2026-12-26 | decision: the DES approved at G2 is the recorded decision (approver read from the gate record), not a typed name in the folder
2026-12-26 | decision: whole records compared, by record id; a volatile field would refuse always, never pass wrongly
2026-12-26 | decision: a release that uses the kind must cover every data-impacting site (TD-54 stays for the other kinds)
2026-12-26 | decision: skill texts unchanged (TD-52, with their eval)
2026-12-26 | the 18 new tests pass; on the parent commit they cannot import `pls_no_conversion` (module new in this change)
2026-12-26 | subagent 1/6, review round 1/2: pls-x-reviewer, opus, high
2026-12-26 | review round 1: accept with fixes (1 High, 4 Medium, 4 Low); all fixed, F5 by its minimum fix + TD-79
2026-12-26 | subagent 1/6 continued, review round 2/2 on the fixed tree; full suites run at the same time, no edits meanwhile
2026-12-26 | review round 2: accept, 3 Low, fixed; full suites started again on the final tree
2026-12-26 | suites on the final tree: Python 3.12 973 OK (one process); Python 3.10 973 OK, 2 skipped (one process per file; 9 files that rely on an earlier module's sys.path run again with PYTHONPATH); node OK
2026-12-26 | committed locally; REPORT SENT
