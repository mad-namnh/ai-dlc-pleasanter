# Setup — run the AI-DLC framework against your Pleasanter

There are two parts:
- **Once per machine and Pleasanter environment** (about 10 minutes): prepare Pleasanter, then run `pls setup`.
- **For every new app or demo**: one command, `pls init`.

Nothing secret goes into git or into the chat.

A developer joining a shared project follows the one-page [golden path](golden-path.md); this guide holds the details it links to.

## What you need

| Item | Notes |
|---|---|
| Pleasanter **1.5.x**, a **dev** environment | Verified on 1.5.2. Never production: the tool refuses to write to `role: prod`. |
| Your Pleasanter user | It must be able to create sites in one folder. Creating groups is needed later, after the permission design (G2). |
| **Python 3.10+** and **git** | On macOS/Linux use `python3` wherever this guide says `python`. An older Python is refused with a message. `pls` writes its files (JSON, reports, records) with LF line endings on every OS; script bodies keep the line endings Pleasanter stores. |
| **Claude Code** on a machine that can reach Pleasanter over HTTPS | The agent works through `pls` over HTTP. |
| This repository, cloned as `ai-dlc-pleasanter` | `git clone <url> ai-dlc-pleasanter` |

## Once: prepare Pleasanter and this machine

1. **In Pleasanter:**
   - a **folder** for the apps, e.g. `AI-DLC-DEMO`;
   - an **API key** for your user: user menu → API settings.
2. **On this machine**, from the folder that contains `ai-dlc-pleasanter`:

   ```
   python ai-dlc-pleasanter/tools/pls/pls.py setup
   ```

   It asks five things:
   - the Pleasanter URL;
   - the folder: paste its URL from the browser;
   - your API key: typed hidden;
   - your login id;
   - whether `pls` may **write** to this Pleasanter from projects made with the profile (`y`/`n`, default `n`). This is your local opt-in, `allow_write` (ADR-0021): writes then go only to an environment with `role: dev` (stg after G4), never to prod. Answer `y` for a dev server you use for demos.

   It then checks the folder with your key, finds your user id, and saves a **profile**:
   - `~/.pls/profiles/dev.json` holds the URL, the folder and your user id;
   - the key is stored separately in `~/.pls/profiles/dev.admin.key`, outside every repository.

   Run it again whenever something changes; it offers the stored answers as defaults. A profile saved before setup asked about writes counts as `n` until you answer.

## Every demo or new app

```
python ai-dlc-pleasanter/tools/pls/pls.py init demo-equipment --approver "<your name>"
cd demo-equipment
python pls.py http-check --env dev
```

For an app that **already runs** in Pleasanter (takeover, 運用保守), add `--origin existing` (usually with `--stage project --target stg`): the agent then starts with onboarding, not with requirements.

`init` creates a ready project from the profile:
- `CLAUDE.md` with the project profile: stage `demo`, release target `dev`, you as approver, role tests deferred;
- the layout and the launcher `pls.py`;
- the skills, locked in `.claude/framework.lock`;
- `environments.json` and `.pls/connections.json`, filled in;
- the first git commit.

`http-check` must show HTTP 200 and `writes: allowed`. It shows `writes: refused` while `allow_write` is false: answer `y` in `pls setup` for the next projects, or set `"allow_write": true` for this project in `.pls/connections.json` yourself (dev/stg only; never an agent). Then open Claude Code in the folder and give it the spec. For the demo, follow [`demo/README.md`](../demo/README.md).

**Permissions are designed, not set up.** The roles and their groups come out of the design (P2). After G2, on dev, run `python pls.py principals --env dev --create` in your terminal: it lists the groups of the design that do not exist yet, asks you to type `dev`, creates them with you as the only member and binds them (ADR-0017; your dev key must be a tenant administrator). Elsewhere the agent tells you which groups to create in Pleasanter, then binds them with `python pls.py principals --env <env>`.

**Role tests.** With role tests `deferred` (the demo default) the agent works with your key only and proves the restrictions of the other roles in the configuration. With `per-role keys`, run `python pls.py test-users --env dev` in your terminal after `principals` and type `dev`: it creates one test user per role (`zz_test_<project>_<role>`), issues its API key into `.pls/test-users/`, adds `keys.<role>` to `.pls/connections.json` and adds the user to the role's group (ADR-0018, ADR-0019; your dev key must be a tenant administrator). If it ends with PERSON STEP, log in as that user, create its key under User > API settings, save it in the file it names and run it again. To remove them again, run `python pls.py test-users --env dev --remove` and type `dev`: it deletes only the test users your machine proves `pls` created there (their password file and a key file the API still accepts), checks they are gone, then removes their key and password files and `keys.<role>`; any other user with that name is left for you to check and delete in Pleasanter (TD-24).

**Pleasanter version (ADR-0009).** Run `python pls.py version --env dev` once. It detects the build and the settings schema by itself. The application version is only shown to a logged-in user, so open `<url>/versions` in your browser and record what it says: `python pls.py version --env dev --app 1.5.2.0`. When the server is upgraded, `http-check` warns that the build changed; run `version` again.

**KB verification (optional, ADR-0009).** To re-check the knowledge base on your Pleasanter version: create a folder for probe sites, put its id in `environments.json` → `envs.dev.values.kb_probe_parent`, then `python pls.py kb-verify --env dev`. It creates one small probe site per probe once and reuses them.

**Mail and scheduled jobs (ADR-0010).** Notifications and reminders send mail when tests change records on dev. `environments.json` therefore says what each environment does with mail and jobs: `"side_effects": {"mail": "unknown", "jobs": "unknown"}`. While mail is `unknown`, `pls test` refuses tests that change records on a site with notifications or reminders, and `pls apply` refuses a release that adds or changes them. Ask whoever runs the Pleasanter server whether SMTP is configured, then set the value yourself:

| `mail` | Meaning |
|---|---|
| `unknown` | not checked yet (default) |
| `sink` | mail goes to a test mailbox (smtp4dev, MailHog, …), never to people |
| `disabled` | the server sends no mail |
| `live` | real mail is sent — tests on sites with notifications stay refused; releases show a warning |

`jobs` (`unknown`, `disabled`, `live`) is recorded the same way for scheduled server scripts (ADR-0012). The project declares them in `config/_tenant/scheduled-scripts/` (`<name>.js` + `_index.json`, a list of `{"name", "schedule", "enabled"}`). While the project declares any and `jobs` is `unknown`, `pls test` refuses tests that change records and `pls apply` refuses a release that changes a scheduled script; `live` gives a warning. Every release plan lists changed scheduled scripts with a manual deploy step (files resolved for the environment in `releases/<R>/scheduled-scripts/`); after copying them into tenant management, the person records the check with `pls jobs-verified <R> --by <name> --quote "…"` (an operator of that environment from the profile row `Operators`, or a G4 approver). A sandbox uses the riskier of its own and dev's values and never deploys scheduled scripts. The agent never changes these values. The demo app has no notifications, so the demo is not affected.

**Several developers (optional, ADR-0011).** Once per clone: `python pls.py merge-install` (semantic merge of `config/*/site.json`). Per developer: create a folder in Pleasanter, then `python pls.py sandbox create --name <you> --sites <a,b> --parent <folder id>`, `python pls.py bootstrap <B-…>`, then `python pls.py sandbox sync --name <you>` whenever the sandbox should take the current git configuration (refresh + apply; refused while your UI edits are not harvested — run `python pls.py harvest --env dev-<you> --site <s>` and commit first). A sandbox's releases stay on your machine (gitignored); the shared dev receives only releases of merged git, one person at a time — a release plan made before you pulled a teammate's release is refused as drift: pull, then plan again.

## Environment variables

| Variable | What it changes |
|---|---|
| `PLS_HOME` | where the project launcher `pls.py` finds the framework (instead of `path` in `.claude/framework.lock`) |
| `PLS_CONNECTIONS` | another connection file instead of `.pls/connections.json`; the same role and `allow_write` rules apply to it (ADR-0021). Its `file:` keys must still lie in the project's `.pls/` or your profile folder |
| `PLS_PROFILE_DIR` | where `pls setup` keeps machine profiles (default `~/.pls/profiles`) — and where key files may be read from besides `.pls/`: set it the same way in every shell that runs `pls`, or a profile key written under it is refused |
| `PLS_ACTOR` | the name written into the run log as the actor (default: `git config user.name`); self-asserted, not an identity check |
| `PLS_DEBUG` | `1` prints the Python trace of an unexpected error (exit 3) |
| key references `env:NAME` | an API key read from the environment variable `NAME` (`.pls/connections.json` → `keys`) |

## When a release does not end applied

`pls apply` writes the state into `releases/<R>/plan.json` (`status`) and `apply-log.json`. Only `planned` can be applied; never run `apply` again for the others.

| Status | What happened | What you do |
|---|---|---|
| `refused` (back to `planned`) | nothing was written | fix what the message says, then run `apply` again |
| `rolled-back` | a site failed; every site already written was restored and read back equal to its rollback file | fix the cause; make a new release plan with a new id |
| `uncertain` | a write got no answer: the site may or may not hold the new configuration; nothing was restored | export every site of the release (`pls export`), then `pls mark-applied <R> --export <site>=<file> …` records what is there |
| `recovery-required` | a restore failed, did not read back equal or could not be read back, or the write guard (role, `allow_write`, G4 outside dev, a readable `environments.json`) stopped holding after some sites were written — then nothing more was written and nothing restored | as the message says: a person restores the sites whose restore failed or that differ from `releases/<R>/rollback-<site>.json` in Pleasanter, then exports every site and runs `pls mark-applied` (the message prints the exact command) |
| `applying` | the process stopped during the writes (crash, closed terminal) | as for `uncertain` |
| `applied-unverified` | written, read-back not finished | export every site and run `pls mark-applied` |

`role`, `allow_write` and (outside dev) the G4 record are read again before every site of a release and before restoring: switching `allow_write` to false while a release runs stops it before the next write. A site changed by someone else mid-release ends `rolled-back` when the restores read back equal. `bootstrap` reads it again before every site it creates, and `migrate` before every migration folder: a stop leaves what was done recorded (created sites bound, finished migrations in `plan.json`), and running the command again does only the rest. Only the browser runner still checks once per command (TD-39).

## Commands that need you

`python pls.py bootstrap B-…` (creates sites), `python pls.py apply R-…` (applies a release) and `python pls.py migrate R-…` ask you to type the release id, and the agent cannot type it. You have three options:
- run the command yourself;
- tell the agent once: *"you may use --yes for dev in this session"*;
- **for dev only, once per project:** tell the agent that it may write to dev without asking each time. It hands you `python pls.py profile set dev-writes on --env dev --approver <you> --quote "<your words>"`, which you run in your terminal (you type your name), and from then on these three commands on that dev environment run without the question; each release names the record (`apply-log.json` → `confirmed`). A sandbox needs its own record; stg and prod always ask (`pls` refuses `--yes` outside dev). Withdraw it with `python pls.py profile set dev-writes off --env dev --approver <you> --quote "…"` (ADR-0024).

## A team on one project: approvers, delegation, the stg key

- **Approvers.** Every dev approves G1–G3 (their own tasks included); G4 stays with its owner. The owner records it once: `python pls.py profile set Approvers "G1–G3: Nam, Taro, Hana; G4: Nam" --approver Nam --quote "<their words>"`.
- **Delegating G4** while the owner is away, always with a last day: the owner adds `; G4 until 2026-12-05: Taro` with the same command. After that day Taro's G4 is gone by itself; a release Taro approved during the delegation stays approved, also after the owner removes the delegation from the row. To end it early, the owner records the row without it; to undo one of Taro's approvals, the owner records a later G4 decision (`rejected` or `changes-requested`) for that release.
- **Only the owner** changes Approvers, Operators or an environment's `role` (a dev or a delegate is refused), and only the owner can delegate.
- **The stg key is the real control.** Only the owner (or the delegate, for the delegation) has a stg key with `allow_write` in their own `.pls/connections.json`; devs have no stg key at all, so `http-check --env stg` on a dev's machine has nothing to connect with. MADLAB stg is its own Pleasanter server (Nam, 2026-11-20); before the trial, the owner checks with a dev account's key that `http-check --env stg` cannot read the stg sites.
- **The shared remote.** `pls apply`, `bootstrap`, `migrate` and a record-changing `pls test --release` outside dev refuse, before the confirmation, while the records under `gates/` differ from the branch's upstream on the remote: a record not committed (or hidden by an ignore rule, `skip-worktree`, `assume-unchanged`), a commit with records not pushed, or one on the remote not pulled (ADR-0014 TB-3; checked in the local repository, and `main` read from the remote with one `git ls-remote`; every file under `gates/` compared with it, line endings aside). What this gives: the stg write uses records the team can see on the remote, and their history stays there. Since 2026-11-21 the records must also equal those of `main` **as the remote has it** (`git ls-remote`, so a local `origin/main` moved by hand does not count; `git fetch` when `pls` asks): a G3 or G4 that is pushed on a branch but not merged into `main` is refused. With branch protection and CODEOWNERS this is a review by a second person before the write, outside the operator's machine. Set it up once per project: create the repository on GitHub, `git push -u origin main`, replace `OWNER` and `SECOND` in `.github/CODEOWNERS` with the G4 owner and a second approver (nobody can approve their own pull request), and protect `main` (Settings → Branches: require a pull request, require review from Code Owners). The flow for a stg release: record G4 on the release branch, commit and push it, open a pull request into `main`, the other code owner approves and merges it, `git pull`, then apply — the review of the records happens before the write. `pls` names the remote URL and the commit of `main` it checked: make sure it is your project's remote. Limits: the upstream is read from the local remote-tracking branch as the last fetch or push left it; a remote that is a local folder counts; branch protection and CODEOWNERS are remote settings `pls` cannot read (`pls status` only reports CODEOWNERS still naming the template's `@OWNER` / `@SECOND`). Gate records in git are evidence, not a lock: the stg key stays the control — keep it in an environment variable set only in your own terminal, never in a file or in the environment Claude Code runs in (the agent runs as your OS user, so the hook and `pls`'s typed confirmation do not stop a program it writes; ADR-0014 amendment 2026-11-21).

- **The release user.** The owner writes to stg only as a separate operating-system user kept for releases (on Windows: a standard, non-administrator local account, e.g. `pls-release`), who never runs Claude Code. In that user's profile: a clone of the framework at the project's pinned tag, a clone of the project (`git clone <project remote>`), `.pls/connections.json` with the stg key as an `env:` key whose variable is set only in that user's terminal. Releases: sign in as that user in a **session of its own** (Switch user, or a separate logon) — never `runas` into your everyday desktop, where your everyday programs can type into that console, read what is typed there and read the clipboard — then `git pull`, `python pls.py export …`, `release-plan`, `apply`. Type or paste the stg key only inside that session. `pls` refuses a write outside dev when it runs inside Claude Code (`CLAUDECODE`), when this user has a Claude Code configuration with projects (`~/.claude/projects` and `CLAUDE_CONFIG_DIR` are both checked), when the project or the framework lies outside this user's home folder, or when `python` or `git` runs from a folder outside this user's home and the system's program folders; and it compares every file under `gates/` with `main` as the remote has it. Why: an agent runs as your everyday user and can change anything that user can — git and ssh settings, the framework's bytecode, Python's user site, a release clone in the same profile (review 2026-11-22); the operating system keeps it out of another user's profile, which no check in `pls` can. **Conditions the owner keeps** (Nam, 2026-11-22, "Điều kiện chặt"): the everyday user (where Claude Code runs) is a standard user, and administration needs another account's credentials — UAC alone is not a boundary; the release user is a standard user too; Python and git are installed under Program Files (not in a folder the everyday user can write, nor ahead of them on the release user's PATH). These are checked by traces, not proven by `pls`. Not verified: macOS / Linux accounts.
- **What the shared repository keeps.** Everything `pls` or a gate reads on someone else's machine is committed — `tests/results/` (coverage for G3), `requirements/sources/` (`pls check p1`), `gates/`, `releases/`, `ops/onboarding/`, `ops/log/`, `ops/usage/`, `design/probes/`. Only `ops/xref/`, `ops/adopt/`, `ops/triage/` and `ops/env-compare/` stay on your machine (gitignored); after a fresh clone run `pls xref --site <site>` when a skill needs it. A project made before this: `pls skills check` reports that the template `.gitignore` changed — copy its last block into the project's `.gitignore`, then `git rm -r --cached --ignore-unmatch ops/xref ops/adopt ops/triage ops/env-compare` and commit.

## Drift job

A UI edit on a project site is reported to the person working on the project without them asking (team rollout A1). Read only; the results stay on your machine in `.pls/drift-watch/`.

- **Install once per project clone (Windows):** `python pls.py drift-watch install --env dev --env dev-<you>` — a dev names the shared dev environment and their own sandbox; the owner adds `--env stg` (only the owner's machine has the stg key). Without `--env` the job checks the dev and stg environments your `.pls/connections.json` names. If `origin/HEAD` is not set in the clone, add `--shared-branch origin/<branch>`. The job is a Task Scheduler task under your account: Monday to Friday from 09:00, every 2 hours, only while you are logged on. Remove it with `python pls.py drift-watch remove`. Other systems: run `python pls.py drift-watch run --quiet` from cron.
- **What you see:** a Windows balloon when the findings change, and at the start of each Claude Code session the last result (a result older than 2 hours starts a new check in the background). `python pls.py drift-watch show` prints the report: per drifted site the differences, how reverting them is classified, and the two ways on — keep the change (`pls harvest`, then a change request through the gates) or revert it in the next release (`--accept-drift`). Write your decision into `ops/drift/<date>-<env>-<site>.md` and commit it.
- **Not reported** while your folder lacks a release of that environment that the shared branch has (`git pull` first — another person's release would look like a UI edit), or when `git fetch` fails. prod is never checked by the job. A teammate's release that is applied but not pushed yet still shows as drift until its record reaches the shared branch — ask before you act on it.
- **What a run changes on your machine:** `.pls/drift-watch/` and, through `git fetch`, the clone's remote-tracking branches; never a tracked file, the run log or a commit.

## The project's model

Every phase of a project runs on the model its skills were evaluated on (ADR-0031): `.claude/settings.json` names it (`"model": "opus"`, written by `pls init` and `pls hook install`), and switching to another model in a session (`/model`, the picker, `/config`) is denied with the reason. The project changes its model by a commit to that file, decided by the G4 owner. Requires Claude Code v2.1.251 or later for the switch check.

## Framework versions

- **The team uses release tags only.** Clone the framework once and check out a tag: `git -C ai-dlc-pleasanter fetch --tags` then `git -C ai-dlc-pleasanter checkout v0.3.0`. Never work from a branch of the framework in a project.
- **A project pins the framework** in `.claude/framework.lock` (commit and tag), written by `pls init` and `pls skills sync`. When the framework running is another commit or has uncommitted changes, `pls` refuses writes to stg (and `apply` / `bootstrap` / `migrate` warn on dev); `http-check` and the session-start hook say so.
- **Upgrading a project:** read the new version's entry in `CHANGELOG.md`, check out that tag in the framework, then in the project `python pls.py skills sync` (it also brings the hooks and the project model) and `python pls.py hook check`, do what the entry says, and commit `.claude/` with the rest.
- **A fix during the freeze (the framework owner):** branch `fix/<slug>` from the tag, fix with its regression test, both suites green, add the `CHANGELOG.md` entry, open a pull request into `main` (required checks: the five CI jobs of 2026-11-20 must pass; the job `ruff`, added 2026-12-26, is not required until the owner adds it in the GitHub setting — check it by eye until then), merge it, tag the merge commit `v0.3.<n+1>` (annotated) and push the tag; the team then upgrades as above. Developers report framework bugs to the owner instead of editing the framework.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `setup`: `folder …: HTTP 401` | Wrong or expired key: create a new one and run `setup` again. |
| `setup`: `HTTP 404` or `not a folder` | The URL or folder id is wrong, or your user cannot see that folder. |
| `setup` asks for your user id | It was not found by login id; type the id from the user management list. |
| `principals`: `MISSING …` | On dev: `python pls.py principals --env dev --create`. Elsewhere: create that group in Pleasanter (name exactly as listed), then run it again. |
| `principals`: `matches N groups` | Pleasanter allows two groups with the same name. Delete or rename the extra ones in Pleasanter, then run it again. |
| `principals`: `lookup of group … failed` | The lookup did not return a complete answer (connection, rights, or more than one page). Nothing was created; check `http-check` and run it again. |
| `principals --create`: `principals.admin is …` | Your own user is not bound. Create the project with a profile (`pls setup`, `pls init`) or add `"admin": "User,<your id>"` to the env's `principals`. |
| `principals --create`: `not a group with a final name` | `design/roles.json` has a role that is not `principal: "Group"` or still has a placeholder `group_name`. The design is fixed first (P2). |
| `principals --create`: `answered HTTP 403` | Your key is not a tenant administrator. Create the groups in Pleasanter instead. |
| `REFUSED: the framework … — writes to stg run only the framework version the project pinned` | Check out the pinned tag in the framework (`git -C <framework> checkout <tag>`), or upgrade the project (Framework versions). Uncommitted changes in the framework's `tools/`, `skills/` or `templates/` also count. |
| `REFUSED: the project's framework.lock …` | The lock does not name a clean framework commit (made by an older `pls`, or synced while git could not read the framework or it had changes). Check out the release tag in the framework, then `python pls.py skills sync` and commit `.claude/`. |
| `pls not found at …` | The launcher cannot find the framework. Fix `path` in `.claude/framework.lock`, or set `PLS_HOME` to the `ai-dlc-pleasanter` folder. |
| `envs.<env>.role is … but its record says …` | `environments.json` was edited by hand (e.g. stg turned into dev, which would drop G4). Restore the file from git, or the G4 owner records the role: `python pls.py profile set role <role> --env <env> --approver <owner> --quote "…"`. |
| `L-ENV-01` from `lint` | The project was made without a profile. Run `pls setup`, then create the project again (or fill `environments.json` by hand). |
| `L-REF-04` from `lint` | An environment value that is a number or shorter than 6 characters is used inside longer text. Use it as the whole value of its field, or put the surrounding text into the value (`values` in `environments.json`). |
| `L-REF-02` from `lint` | A role used in the configuration has no group id yet. Create the group and run `python pls.py principals --env dev`. |
| `REFUSED (ADR-0010)` from `test` or `apply` | The site sends mail and `side_effects.mail` is not safe. Check SMTP with the server operator and set `mail` in `environments.json` (see above). |
| `L-MAIL-01` from `lint` | A notification or reminder holds a literal mail address. Put it in `values` and use `${env:NAME}`, or use a principal. |
| `pls: unexpected error (…)` (exit 3) | `pls` stopped on something it did not expect; nothing after that point ran. If the message names a file, the disk or the network, fix that and run again. Otherwise run the same command with `PLS_DEBUG=1` set and report the trace. A refusal is exit 2 and says what to do next. |
| `… has status '…', not 'planned'` | A release plan is used once. If it already wrote (`applying`, `applied-unverified`, `uncertain`, `recovery-required`): export the sites and run `pls mark-applied` as the message says. Otherwise make a new release plan with a new id. |
| `… is not a site this release may write …` | The plan names a site id that is not this environment's own (stale plan, or a shared site). Check `envs.<env>.sites`, then make a new release plan. |
| `pls skills check` differs | `project copy was edited`: change skills only in the framework, then run `python pls.py skills sync`. `framework has a newer version`: run `skills sync`. `framework has an older version`: update the framework checkout first (a sync would downgrade). `differs at the same version`: the framework changed a skill without a new version; sync takes it. `no longer in the framework`: sync removes it. `not installed by pls`: a folder of your own under `.claude/skills` — sync leaves it alone; project solutions belong in `patterns/`. `pls.py: the launcher differs`: sync rewrites it. `templates/project/<file>: changed` (or `added`): your project's copy is yours (profile, environments), so nothing copies it over — compare and merge by hand; the next sync stops reporting it. |
| `WARNING: session … did P… work after a G4` from `usage report` | One Claude Code session held two change requests. Start a new session for each change request (lifecycle §2); the numbers are still counted. |
| `WARNING: project copies of … were edited` from `step` / `gate` | The command ran. Tell the person; change skills in the framework and run `skills sync`. |

**Without a profile:** `init` still works without `pls setup`. You then fill in `environments.json` (`parent_id`, `principals.admin`) and `.pls/connections.json` yourself. Keys go there as `env:NAME` or `file:PATH`, never the literal key; a key file must lie in `.pls/` (next to the connection file) or in your machine-profile folder — any other path is refused.

## Clean up after a demo

Delete the sites inside the Pleasanter folder; agents never delete. Delete the project folder. The profile stays for the next run.
