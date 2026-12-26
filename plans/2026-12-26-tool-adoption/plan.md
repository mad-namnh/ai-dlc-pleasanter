# Plan — tool adoption: restore_readback fix, Ruff, Pleasanter on Docker, Playwright

- **Date / branch / parent commit:** 2026-12-26 / `brownfield-adr` / `b1b9e08`
- **Objective:** fix the recovery bug, add a linter that would have found it, and find out whether a disposable Pleasanter helps; then decide on screen tests.
- **State:** A and B approved by Nam 2026-12-26 ("dong y , sua loi restore_readback, roi them ruff di"), Q1–Q3 as recommended. C after the `pls-playboard` release; D waits for C. Progress: `log.md`.
- **Input:** `report.md` (research session). Its recommendations are not approvals.
- **Order:** A → B → C → decision D. One commit per item; A and B never in the same commit.
- **Out of scope (Nam):** anything about Pleasanter 1.5.11.1.

## Checked for this plan

- **A is real:** `restore_readback` (`tools/pls/pls.py`) catches `H.TransportError`; `H` is only a local import of other functions, the module-level name is `HTTP`. In `apply` the call is outside the `try` around `apply_release`, so the `NameError` ends the command before `apply-log.json` and the status are written.
- **The B023 findings outside the tests are not defects** (read, not run): the lambdas in `pls_site_lists.py` and `pls_profile_records.py` are called at once by the function they are passed to; `site_body` and `site_ops` in `kb-verify` are used only inside the iteration that defines them. Test findings and the F findings are read when B is built.
- Docker 29.4.2 with Linux containers runs on Nam's machine (about 16 GB for Docker); no `implem/pleasanter` image is there. Nothing was pulled or started.

## A — `restore_readback` records a failed read-back

- **Tier:** Critical (recovery state). **Files:** `tools/pls/pls.py`, `tests/test_apply_recovery_and_readback.py`.
- **Change:** use `HTTP.TransportError`. After the review: any other error of one site's read-back (malformed answer or file) is recorded the same way, and the message says when every restore was accepted.
- **Acceptance criteria:**
  1. Through `pls apply`: a write fails, the restore runs, the read-back export fails → `plan.json` and `apply-log.json` say `recovery-required`, and the output names the site.
  2. The other touched sites are still read back.
  3. The new test fails on the parent commit with `NameError`.
- **Verification:** both suites; `pls-x-reviewer` (opus, high). **Documents:** HANDOFF line. **Stop points:** none.
- **When:** before `pls-playboard` applies its 18-site release: that is the run where a failed restore would matter.

## B — Ruff in CI, rules `F`, `PLE`, `B023`

- **Tier:** Standard. **Needs:** A, Q1. **Files:** `.github/workflows/framework-ci.yml` (new job), a Ruff configuration limited to these rules, `tests/test_framework_ci_workflow.py`, the files with findings, HANDOFF "How we work", CHANGELOG if the convention asks for it.
- **Steps:** run the pinned version (0.17.8, as tried) on the tree of that day; fix F401 / F541 / F841; B023 gets `# noqa: B023 — <reason>` on the line or a bound default argument, whichever is clearer.
- **Acceptance criteria:**
  1. The job installs one pinned version and checks `tools/pls`, tests included; it fails on a finding.
  2. No finding is left without a fix or a reason on its line; no file-wide or rule-wide ignore.
  3. The CI test fails when the job, its command or the pin is dropped.
  4. No formatter, no style rules; `pls` stays standard library only.
  5. Reverting A makes the job fail (tried once locally, in the log).
- **Watch:** an unused import may be used through the module (`pls.X` in tests, re-exports). Both suites decide.
- **Stop points:** installing Ruff on Nam's machine (in its own virtual environment under `../_agent-scratch/`); the push that runs CI needs Nam's yes.

## C — Pilot: disposable Pleasanter 1.5.2.0 on Docker, localhost only

- **Tier:** Standard, one Critical point: the write target. **Needs:** Q1, Q2. Rests on documentation only.
- **Where:** `../_agent-scratch/pleasanter-docker/`, outside the repository. The repository gets only a sanitized result file in this folder.
- **Not reopened:** ADR-0011 (no instance per developer). This is one temporary test instance.
- **Steps:**
  1. Read the vendor's guide and the image's parameters at tag 1.5.2.0; write down image digests, ports, volumes, how mail is off.
  2. Compose file with `127.0.0.1` bindings only. Passwords are generated into a file outside git that agents do not read back.
  3. Start; check from the host that the port listens on 127.0.0.1 only.
  4. **Person step:** Nam signs in, changes the initial password, creates the API key on the screen, saves it with `pls setup` in a scratch project and creates the probe folder. The agent never sees the key.
  5. Scratch project, role `dev`, `side_effects` off; `pls version`, then `pls kb-verify` (run by Nam, or by the agent if Q2 is yes).
  6. Compare probe by probe with the recorded MADLAB dev results; explain each difference (database engine, server parameters, language).
  7. Destroy and rebuild once from the notes only.
- **Go:** the rebuild works from the notes, and every difference from dev is explained. **No-go:** otherwise; record why and stop.
- **Limit of the evidence:** a pass on Docker is not a pass on MADLAB dev or at the customer; the KB is not changed by the pilot.
- **Also worth measuring there** (generated records, no customer data): the open questions of the `no_conversion` check — is an unchanged record read back identically, is `PageSize` capped, does `TotalCount` count records the key cannot read, is the order stable on Issues sites.
- **Stop points:** pulling images and starting containers (Q2); any change to `pls` that the setup would need; any target other than this instance.

## D — Playwright: decision only

- Taken after C. With C a no-go, D is not proposed: screen tests on shared dev are not planned.
- Before any code: an ADR accepted by Nam (localhost or dev only, test users only, where login state is kept, who may start a run), because ADR-0014 TB-7 is to be revisited with the end-to-end runner.
- What Nam would decide on: the result of C, and one candidate check (the link drop-down after a deploy, KB D40 / TD-50). A first check would be run repeatedly to count false failures before a second one is written.

## Answered by Nam (2026-12-26: as recommended)

| # | Question | Recommendation of the Orchestrator |
|---|---|---|
| Q1 | Which items fit the feature freeze? | A now: a bug fix on a recovery path. B after it: development tooling, no behaviour of `pls` changes. C after the `pls-playboard` release, so the trial is not slowed. D waits |
| Q2 | May an agent start and stop that one instance and run `kb-verify --yes` against it? | Yes, for `127.0.0.1` in the scratch project only. Images and first start announced beforehand; the key stays with Nam |
| Q3 | Does C need an ADR? | Not for the pilot. Yes before it becomes a standard environment or KB evidence |
