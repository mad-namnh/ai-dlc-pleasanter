# Log — G3 binds the build

Counts: subagent calls 0/2 · review rounds 0/2 · fix attempts 0/3

- 2026-12-02 | Nam: "làm như đề xuất" — R-01 accepted (PR review of gates/), TD-71 fix, P5 case 001 2/3 accepted, small items.
- 2026-12-02 | Design: `pls_gate.build_digest` = sha256 over (posix path, sha256 of LF-normalised bytes) of every file under config/ (incl. `_tenant` scheduled scripts); stored as `bound_build` on G3 approvals; `require(G3)` refuses mismatch and missing key (fail closed, as G2's bound_des); dev plans unaffected (no G3).
- 2026-12-02 | Fixtures: test_pls `approve_g3()` (module function, used by classes that borrow PlsTest.setUp); G3 re-recorded after each test builds config/ — the new order the rule requires, no assertion relaxed.
- 2026-12-02 | TD-51 found done in 581bf7d (impact-rules D40 / D41a advice cited by LK rules) — closed in tech-debt; no P2 text change, no eval.
- 2026-12-02 | Parent check (git archive 6b43425 tools → `_agent-scratch/td71-parent-6b43425`): new module 5 of 8 fail (3 are non-regression checks). Suites: py3.12 `Ran 939 … OK` exit 0; py3.10.21 `Ran 939 … OK (skipped=2)` exit 0; node 16/16 exit 0.
- 2026-12-02 | Review round 1 (`pls-x-reviewer`, opus, high; call 1/2): accept with fixes — F1 Medium, F2–F6 Low (`review.md`). git status unchanged by the call.
- 2026-12-02 | Round-1 fixes: F1 tests re-record G3 after each edit and assert their own refusal (no "G3 approval" line); F2 ADR-0020 Consequences amendment; F3 `pls status` names a G3 the build moved past; F4 `bound_build` must be 64 lowercase hex or null; F6 CHANGELOG "outside dev (stg, prod)", golden-path step, dev test asserts rc 0. F5 + skill texts → TD-78.
- 2026-12-02 | Parent check (archive 6b43425 tools+templates+skills): test_g3_binds_the_build 5 of 8 fail; test_status_names_the_next_step only the new test fails (11 others pass). Suites: py3.12 `Ran 940 … OK` exit 0; py3.10.21 `Ran 940 … OK (skipped=2)` exit 0; node 16/16 exit 0.
- 2026-12-02 | Review round 2 (`pls-x-reviewer`, opus, high; call 2/2): accept with fixes — M-1 Medium, L-1..L-3 Low. Fixed after the round (not reviewed again; tests). M-1 test fails on a mutation copy with the round-1 status code.
- 2026-12-02 | Suites: py3.12 `Ran 941 … OK` exit 0; py3.10.21 `Ran 941 … OK (skipped=2)` exit 0; node 16/16 exit 0; check_fix_commits exit 0.
- 2026-12-02 | Nam: "release stg để sau đi, release lên dev không vấn đề gì đã" — trial scope dev only; stg owner steps (release user, stg http-check with a developer key, remote protection, v0.3.2 tag) deferred to before the first stg release. No re-score run for the dev-only scope.
