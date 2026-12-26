# Review of item A (`restore_readback`), working tree against `b1b9e08`

Reviewer: `pls-x-reviewer`, opus, high; condensed from its report. **Round 1: accept with fixes.** Criteria 2–4 met, criterion 1 met for transport errors only (F1); no Critical or High.

| # | Severity | Finding | Disposition |
|---|---|---|---|
| F1 | Medium | A 200 answer that is not a getsite response (`Fail`), or a rollback file without `SiteSettings` (`KeyError`), still ended the command before `apply-log.json`; the release stayed `applying`. Shown with the fake server | Fixed: every error of one site's read-back is recorded, the other sites are still read; test with two such answers |
| F2 | Medium | `Client.apply` raises `AttributeError` on `Data: null`, `rollback` catches only `TransportError`: the remaining restores are not sent. The preflight has the same weakness, before any write. Existed before, outside the diff | TD-80 |
| F3 | Low | The message said "the restore did not complete" when only the check failed; `docs/setup.md` did not name the case | Fixed |
| F4 | Low | The HANDOFF line was broader than the fix | True with F1 fixed |

Also checked by the reviewer: no other undefined name in `tools/pls` (Ruff F821, F823, F811, PLE); `assert_writable`, the write guard, gates and confirmation untouched. Not verified: whether Pleasanter 1.5.2 ever answers getsite with 200 and an unexpected body.

**Round 2 (last): accept with fixes; code can be committed.** F1, F3, F4 closed, F2 deferred.

| # | Severity | Finding | Disposition |
|---|---|---|---|
| N1 | Medium | TD-80 left out the read right before each write in `apply_release`: a malformed 200 there means no restore at all for the sites already written | TD-80 names all three places; whether to fix it before the 18-site release is asked of Nam |
| N2 | Low | `pls status` and `docs/setup.md` still said "restore first" | Texts fixed; `skills/pls-p5-release-manager` with its next change (eval) |
| N3 | Low | Unreachable fallback in the last message | Removed |

The fixes of N1–N3 were made after round 2 and not reviewed again.

# Review of item B (Ruff in CI), working tree against `ade6284`

Reviewer: `pls-x-reviewer`, sonnet, medium; condensed. **Round 1: accept with fixes.** All six criteria met; every edited line of `tools/pls` found equivalent.

| # | Severity | Finding | Disposition |
|---|---|---|---|
| F1 | Medium | `docs/architecture.md` and `docs/setup.md` did not know the new CI job; `main` may still accept a pull request whose `ruff` job is red | Documents fixed; the required check is a GitHub setting, open for Nam |
| F2 | Low | The CI test did not notice an `include` that narrows the check, `if: false` on a job (all jobs), or a nested Ruff configuration | `include` now fails the test; the others left: they need a deliberate edit that a review sees |

Not verified: the job on GitHub (needs a push).

# Review of TD-80, working tree against `b63766b`

Reviewer: `pls-x-reviewer`, opus, high; condensed. **Round 1: accept with fixes.** The three places in `apply` are fixed, the new tests fail on `b63766b`; no Critical or High.

| # | Severity | Finding | Disposition |
|---|---|---|---|
| F1 | Medium | `pls harvest` showed a malformed 200 as "unexpected error … a defect in pls" (exit 3; before: a refusal, exit 2). Other transport errors of `harvest` and `sandbox` did so already | Fixed once in `cli()`: a `TransportError` is one line, exit 2; test with two malformed answers and a 503 |
| F2 | Low | A site without `SiteSettings` ends `pls test` in a `KeyError` (older) | TD-81 |
| F3 | Medium | `create_site` has the same defect: after a malformed createsite answer a second `bootstrap` can create a site twice (older, outside this change) | TD-81, with what the person does until then |
| F4 | Low | An `updatesite` answered 200 with no object had no test | Test added: the read-back decides, never `applied` |

The fixes after this round were not reviewed again.
