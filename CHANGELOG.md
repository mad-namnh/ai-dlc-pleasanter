# Changelog

Releases of the framework that project repositories pin (`.claude/framework.lock`, ADR-0022). A team uses tags only,
never a branch. How to upgrade a project and how a hotfix is made: `docs/setup.md`, "Framework versions".

Each entry: what changes for a project, and what a project must do after `pls skills sync`.

## v0.3.4 — 2026-12-25

Two kinds of site settings that blocked releases of a taken-over app now have evidence. No skill text changes besides
the knowledge base.

- **Sites with editor sections or further tabs can be released:** `Sections`, `SectionLatestId`, `Tabs` and `TabLatestId`
  have round-trip evidence (KB D52, Pleasanter 1.5.2.0), so `pls scope` and `release-plan` no longer refuse them. After
  upgrading: nothing to do; an `--accept-unverified` record that named only these keys is no longer needed.
- **Sites with a status control that names groups or users can be released:** `Groups` and `Users` in `StatusControls`
  have round-trip evidence (KB D53, Pleasanter 1.5.2.0; that the control binds only the named principal was shown for a
  group, `Users` is stored shape only). A status control that names `Depts` or `Users` -1 is still refused.
  After upgrading: the ids must be mapped to `${principal:x}` as before (L-PERM-01); an `--accept-unverified` record
  for such a control is no longer needed.

Skills: knowledge base 0.41.

## v0.3.3 — 2026-12-08

Fixes found on the first change request of the trial (takeover of an existing app, dev only). No skill changes.

- **L-SEC-01 no longer flags key-name maps:** a quoted literal made of letters and `_` only that itself names a
  credential (`PLEASANTER_API_KEY: 'pleasanterApiKey'`) is a key name, not a key, and is no longer reported or refused
  (false alarm on the tenant scripts of a taken-over app, 2026-12-08). A literal with a digit or another character, or
  one that does not hold `api key` / `token` / `secret` / `password`, is still flagged. After upgrading: nothing to do;
  a finding that was only such a map disappears from `pls lint`.
- **Writing the status line after G2 no longer counts as an edit of the design:** the digest a G2 approval binds
  (`bound_des`) leaves out the DES status lines (front matter `status:`, body `- **Status:**`), which the lifecycle
  rewrites after each decision. Before, the documented step "G2 approved (<name>, <date>)" made `pls status` say
  "edited after its G2" and `pls check p3` / G3 refuse until G2 was recorded again (2026-12-08). A G2 record written
  before this change holds the whole-file digest and still matches while the file is unchanged byte for byte.
- **`pls check p3` / G3 compare an adoption baseline only on what it holds:** an adoption record (`pls adopt`) stores
  Title, Body, ReferenceType and SiteSettings, so `meta.SiteName`, `meta.SiteGroupName` and `permissions` in git were
  read as a change on every adopted site ("changed since A-… on dev, but no element of DES-… is on this site"; 23
  false findings on a taken-over app, 2026-12-08). Meta keys a payload never carries are left out for every baseline;
  permissions only against an adoption record (`release-plan` compares git with the fresh export).
- **`pls status` takes the earliest G2 approval of a design**, as `pls check p3` does: a design approved again no
  longer hides the dev release P3 made after its first approval ("nothing applied on dev since").
  After upgrading: nothing to do.

## v0.3.2 — 2026-12-08

Readiness fixes before the trial (`plans/2026-11-21-readiness-to-trial/`). Skills: lifecycle 0.34, onboarding 0.10,
spec-recovery 0.6 (evals 2026-12-01). Re-score 2026-12-02: not ready for stg releases; the trial releases to dev only
until the owner steps of the release user and the protected remote are done (`HANDOFF.md`). After upgrading:
`pls skills sync`, `pls hook check`, commit `.claude/settings.json`.

- **G3 binds the build it approved (TD-71):** a G3 approval stores the digest of `config/`; `release-plan` outside dev (stg, prod) refuses when `config/` changed after G3, and a G3 recorded by an earlier `pls` (no binding) is asked again. After upgrading: for a release planned for stg after this version, run `pls check p3 --env stg --des DES-…` and let the approver record G3 again (`pls gate G3 … --env stg`) once the build is final.
- **Decisions are typed by the person (breaking for the agent's workflow):** `pls gate`, `profile set`, `review`,
  `jobs-verified` and `refs --keep/--ref` record only when the person named in the command types their name at an
  interactive terminal; from a pipe or an agent's shell they are refused with the command to hand over. The agent now
  fills in the command and the person runs it. The pre hook also asks before programs that run another in a
  pseudo-terminal or send keys (`script`, `winpty`, `expect`, `pty`, `SendKeys`, console input) and before a direct
  import of the record modules. Neither is a security boundary against a program the agent writes (ADR-0014
  amendment 2026-11-21).
- **The hook covers Grep, Glob and PowerShell:** a search into `.pls/` (other than `.pls/exports/`) or into the key
  folders outside the project (`~/.pls`, `PLS_PROFILE_DIR`, the folder of `PLS_CONNECTIONS`) is denied, as is any file
  tool there; a PowerShell command follows the shell rules (keys never read; protected paths not changed). After
  upgrading: `pls skills sync` (or `pls hook install`) and commit `.claude/settings.json`.
- **Permission rules reach existing projects:** `pls hook install` (and so `pls skills sync`) adds the template's
  deny / ask rules (`templates/project/.claude/settings.json`) that a project's `.claude/settings.json` lacks, keeping
  the person's own rules; `pls status` and `pls skills check` report missing ones. After upgrading: `pls skills sync`,
  commit `.claude/settings.json`.
- **`pls status` names a missing `.github/CODEOWNERS`** (not only one that still names `@OWNER` / `@SECOND`).
- **stg writes need the records reviewed into `main`:** `apply`, `bootstrap`, `migrate` and a record-changing
  `test --release` on stg refuse while `gates/` differs from `main` as the shared remote has it (`git ls-remote`).
  Merge the G3 / G4 records through a pull request a second code owner approves, `git pull`, then apply. Before the
  confirmation `pls` prints the remote and commit it checked.
- **The hook covers more spellings:** pseudo-terminal and key-sending programs in any position or path, Python `pty`,
  console input APIs, direct imports of the record modules; PowerShell gets the Bash rules' destructive commands
  (`git clean`, `git reset --hard`, …) and more writers (`robocopy`, `xcopy`, `-OutFile`, …); any project's `.pls/`
  and globs that match `.pls` are denied; `design/refs-literal.json` is written only by `pls refs` (hook and template
  deny rule). Text rules — a guardrail, not a boundary.
- **Release user for stg:** a write outside dev is refused inside Claude Code, for an OS user whose Claude Code
  configuration lists projects, and when the project or framework lies outside the user's home; the owner releases as
  a separate non-administrator user that never runs Claude Code, signed in to a session of its own (not `runas`),
  while the everyday user is a standard user (docs/setup.md, "The release user"). A write outside dev also refuses
  when `python` (or its virtual environment's base) or `git` runs from a folder outside the user's home and Program
  Files — a Python in `C:\Python312` is refused; and a sandbox alias of an environment recorded as stg / prod. The
  reviewed-main check takes only the exact `refs/heads/main`, compares the files under `gates/` (line endings aside),
  and refuses redirected `upload-pack` / `insteadOf`; a stg role shown as dev here counts only when the reviewed main
  says so. `pls test --env stg` without `--release` gets the same checks. After upgrading: add `gates/** -text` to
  the project's `.gitattributes` (the template has it), commit it, and in every existing clone check `gates/` out
  again (`git rm -r -q --cached gates` then `git reset -q --hard`, with nothing uncommitted) or clone afresh.
- **Hook:** more spellings of pseudo-terminal programs and direct imports of pls are asked; PowerShell near protected
  paths runs only reading commands; the `design/` folder itself is protected; more glob spellings and key file names
  are denied. The command handed to the person is quoted for PowerShell on Windows.
- **No `--yes` outside dev:** `apply`, `bootstrap`, `migrate` and `pls test` (without `--release`) refuse `--yes` on
  stg; the person types the release id (or the environment name). Skills updated: `pls-x-lifecycle` 0.34,
  `pls-p5-release-manager` 0.14, `pls-p3-config-builder` 0.13, `pls-x-onboarding` 0.10, `pls-x-spec-recovery` 0.6.
- **Recorded decisions ask the person:** the project's pre hook now asks before `pls gate`, `profile set`,
  `review`, `jobs-verified`, `refs --keep/--ref` and any command with `--quote`, and denies them when permissions are
  bypassed.
- **Shell commands near records are an allow-list:** a Bash command that names `releases/`, `gates/`, `ops/log/`,
  `.pls/`, the hook settings or `pls.py` runs only when it is read-only (`cat`, `ls`, `grep`, `jq`, `git add /
  commit / log` …); `git reset --hard`, `git clean -f` and `git stash -u` are denied; a command that names keys in `.pls/` is denied
  (`.pls/exports/` may be read). A guardrail against mistakes, not a security boundary (TD-76).
- **The agent's release files are writable again:** `releases/<R>/diff-report.md`, `approvals.md` and
  `g3-verification.md` (and `mkdir releases/<R>`); the hook had denied them since v0.3.0, which blocked G3 / G4
  evidence inside Claude Code.
- **stg writes need shared records:** `pls apply`, `bootstrap`, `migrate` and a record-changing `pls test
  --release` outside dev refuse, before the confirmation, while the records under `gates/` differ from the branch's
  upstream (not committed, hidden from git, not pushed, not pulled). Any pushed branch counts: the review of the
  records happens afterwards, in the pull request to `main`. New template file `.github/CODEOWNERS` (two code owners);
  `pls status` warns while it still names `@OWNER` / `@SECOND`. After upgrading: put each project on a shared remote
  with a protected `main` (`docs/setup.md`, "The shared remote"); copy `.github/CODEOWNERS` from the template.
- **Hooks are checked:** `pls status` and `pls skills check` warn when the hooks are missing or outdated (and when
  `CLAUDE.md` or the launcher is missing); `pls skills sync` installs the hooks; `pls hook check` runs the installed
  hook once. After upgrading: `pls skills sync`, then `pls hook check`, and commit `.claude/settings.json`.

## v0.3.1 — 2026-11-20

Team rollout phases 7–9 and the phase 8 eval fixes (`plans/2026-11-18-team-rollout-after-freeze/`). CI green on
GitHub Actions (Ubuntu 3.10 / 3.12, Windows 3.12, node, impact rules).

- **Fixes:** `pls check p1` accepts interview sources written as the REQ template shows (`sources/<interview>.md — A3, A7`; TD-75), so G1 no longer refuses them; `pls refs` lists site ids still written as numbers (RAW, the same as lint L-REF-01). Skills: P1 0.9, onboarding 0.9, P5 0.13, script-engineer 0.8 (evals 2026-11-20). After upgrading: `pls skills sync`.

- **`pls drift-watch`** (read only): a scheduled check on the person's own machine that exports the project's dev /
  sandbox / stg sites and reports UI edits against the last release, with the two ways on; Windows balloon and the
  session-start hook. After upgrading: `pls skills sync`, then once per clone `python pls.py drift-watch install
  --env dev --env dev-<you>` (the owner adds `--env stg`); `docs/setup.md`, "Drift job".

- **`pls status`** (read only): the open items of the project and the next command, from the profile, REQ / DES,
  gate records and releases. The lifecycle skill (0.33) starts from it. After upgrading: `pls skills sync`. A one-page
  team guide: `docs/golden-path.md` in the framework.
- **One model per project (ADR-0031):** `pls init` / `pls hook install` write `"model": "opus"` into the project's
  `.claude/settings.json` when it names none, and a PreModelSwitch hook denies a switch to any other model. After
  upgrading: `pls hook install` in each project (needs Claude Code v2.1.251 or later for the switch check).

## v0.3.0 — 2026-11-18

First release for the team (team rollout, `plans/2026-11-18-team-rollout-after-freeze/`).

- **Gates for a team (ADR-0020 accepted):** every dev approves G1–G3, their own tasks included; G4 has one owner who
  delegates it only with a last day (`G4 until YYYY-MM-DD: <name>`); only the owner changes Approvers, Operators and an
  environment's role; approvals are judged by the profile in force when they were made; the customer approves no gate.
  Fixed: `G1–G3: A, B` used to give A and B all four gates.
- **A role edited by hand** in `environments.json` (differing from its record) refuses the commands that read it.
- **Shared project repository:** the template `.gitignore` leaves out only `ops/xref/`, `ops/adopt/`, `ops/triage/`,
  `ops/env-compare/` and a sandbox's releases; everything `pls` or a gate reads stays in git.
- **Sandboxes (ADR-0011 accepted):** `pls sandbox sync` (refresh + apply, refused while UI edits are not harvested).
- **Pinned framework (ADR-0022):** writes outside dev refuse when the framework running is not the commit the project
  pinned, or has uncommitted changes, or the lock cannot say (resync from this tag); `apply` / `bootstrap` / `migrate` on dev warn; `pls http-check` shows it; a session-start hook tells the
  session about it and about a newer release.

After `pls skills sync` in an existing project:
- `pls hook install` (adds the session-start hook);
- `pls skills check` lists the template files that changed: merge `.gitignore` (and `git rm -r --cached` the four
  folders) and the `CLAUDE.md` profile rows (Approvers, Operators, Stage) by hand;
- the G4 owner records the team's Approvers row: `pls profile set Approvers "G1–G3: …; G4: <owner>" …`.
