# Log

2026-12-26 | plan written from the research session's report; no approval assumed from it
2026-12-26 | Nam: "dong y , sua loi restore_readback, roi them ruff di" — A, then B; Q1–Q3 as recommended; local commits, no push
2026-12-26 | A: new test through `pls apply`; with the old line it ends in `NameError: name 'H' is not defined`, with the fix the module passes (30 tests)
2026-12-26 | Ruff 0.17.8 installed in `../_agent-scratch/ruff-venv` only; after A: 22 findings with tests, F821 gone
2026-12-26 | subagent 1/6, review round 1/2: pls-x-reviewer, opus, high — accept with fixes (2 Medium, 2 Low)
2026-12-26 | F1 (other errors of the read-back lose the record too) fixed here: same function, same loss; F3 message and setup.md fixed; F4 true again with F1. F2 (malformed answer during a restore, `pls_http.py`) → TD-80, to be offered to Nam as its own item
2026-12-26 | suites started before the review were stopped (own task): the tree changed
2026-12-26 | on the parent `pls.py` the test fails for all three answers (`NameError`, `Fail`, `Fail`); with the fix it passes; review round 2/2 and the full suites run on this tree, no edits meanwhile
2026-12-26 | review round 2: accept with fixes (1 Medium: text of TD-80, 2 Low), fixed; not reviewed again
2026-12-26 | suites: 3.10 974 OK, node OK, 3.12 one failure: the refusal of `site_data` is run by a test now → its line leaves `refusals_without_a_test.txt`; all suites run again
2026-12-26 | suites on the final tree: Python 3.12 974 OK, Python 3.10 974 OK (one process per file), node OK; A committed locally
