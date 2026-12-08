"""Gate records on the shared remote before a write outside dev (readiness review F-04, ADR-0014 TB-3, TD-17).

A gate or profile record is a plain file under `gates/`; on one machine anyone can write, change or delete it, and a
local history can be rewritten. What makes a forged or changed record visible is that it reaches the project's shared
remote, where the team sees it and the history stays. So before `pls apply`, `bootstrap`, `migrate` or a
record-changing `pls test --release` writes to stg — once, before the person's confirmation — it checks from the
local repository, and for `main` from the remote itself (one `git ls-remote`), that the records it trusts are the ones on the remote:

- the project is a git work tree;
- `git status` shows no change under `gates/`, ignored files included (new, edited, deleted, or hidden by
  `.gitignore` / `.git/info/exclude`);
- no record under `gates/` is marked `skip-worktree` or `assume-unchanged` (git would not show its edits);
- the branch's upstream is a remote-tracking branch (`refs/remotes/…`; `git push -u origin <branch>` sets it);
- no commit touching `gates/` is ahead of the upstream (`git push`), and none is behind it (`git pull`: a record
  withdrawn or rejected on the remote counts).

- and, since 2026-11-21, that the records equal those on the **reviewed `main` of the shared remote**: the commit
  `main` points to is read from the remote itself (`git ls-remote`, the network; a local `origin/main` edited by hand
  does not count), must be present locally (`git fetch`), and `gates/` of this copy must not differ from it.

What this gives: a record that is not merged into `main` — where branch protection and CODEOWNERS ask a second code
owner to approve the pull request, and GitHub does not let anyone approve their own — is refused before a stg write.
This is a control outside the operator's machine (Nam, 2026-11-21, "Kiểm soát ngoài máy (Recommended)", ADR-0014
amendment): an agent on that machine can write a record, but not get it reviewed into `main`. Limits: branch protection
and CODEOWNERS are settings of the remote that `pls` cannot read (the owner sets them, docs/setup.md); the remote URL
is the one in this copy's git config — `pls` names it in the refusal and before the confirmation so the person sees
which remote was checked; a remote that is a local folder counts as a remote.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

REVIEWED_BRANCH = "main"                 # the branch of the shared remote that a second code owner reviews
# no credential prompt (a hang until the timeout) and no replace refs (`git replace` would show other content)
_ENV = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1")
LAST_CHECK = ""                          # the line of the last passing reviewed-main check, shown to the person


def _git(root: Path, *args: str) -> tuple[int, str]:
    try:
        p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=60, env=_ENV)
    except (OSError, subprocess.SubprocessError) as ex:
        return 1, str(ex)
    out = (p.stdout or "").strip()
    return p.returncode, out if p.returncode == 0 else (out or (p.stderr or "").strip())   # warnings are not output


def _home() -> Path:
    return Path.home()


def _program_folders() -> list[Path]:
    """Windows: the Program Files folders and System32, which a standard user cannot change (other folders under the
    Windows folder, e.g. Temp, can be written). Elsewhere: /usr, /bin, /opt … by prefix only — not an ownership check
    (Homebrew's prefix belongs to the user who installed it; macOS / Linux not verified)."""
    if os.name == "nt":
        out = [Path(os.environ[n]) for n in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432") if os.environ.get(n)]
        return out + ([Path(os.environ["SystemRoot"]) / "System32"] if os.environ.get("SystemRoot") else [])
    return [Path(x) for x in ("/usr", "/bin", "/opt", "/Library", "/System", "/nix/store")]


def _installed_out_of_reach(p: Path) -> bool:
    """The program lies in this user's home or in a program folder (not in a folder another user may write)."""
    if _inside_home(p):
        return True
    try:
        rp = p.resolve()
    except OSError:
        return False
    for base in _program_folders():
        try:
            rp.relative_to(base.resolve())
            return True
        except (ValueError, OSError):
            continue
    return False


def _inside_home(p: Path) -> bool:
    """The folder lies in this OS user's home folder (another standard user cannot change it there)."""
    try:
        p.resolve().relative_to(_home().resolve())
        return True
    except ValueError:
        return False


def agent_session_problem(root: Path, framework: Path | None = None) -> str | None:
    """Why this run is not a run of the release user: a write outside dev runs under a Windows (or OS) user of its
    own that never runs Claude Code, with the framework, the project clone and the stg key in that user's profile
    (Nam, 2026-11-22, "User Windows riêng cho release"). An agent runs as the everyday user; the operating system
    keeps it out of another user's profile, which no check inside `pls` could do (review cycle 2: user-level git
    config, a framework `.pyc` and the Python user site all reach a release clone of the same user).
    Signs checked: `CLAUDECODE` in the environment; a Claude Code configuration of this user (`~/.claude/projects`
    with any project, or `CLAUDE_CONFIG_DIR`); the project or the framework outside this user's home folder."""
    if os.environ.get("CLAUDECODE"):
        return ("pls runs inside Claude Code — a write outside dev runs as the release user, in their own terminal "
                "(docs/setup.md, \"The release user\")")
    home = _home()
    for base in {home / ".claude" / "projects", Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude") / "projects"}:
        if base.is_dir() and any(base.iterdir()):
            return (f"this OS user runs Claude Code ({base} lists projects) — a write outside dev runs as the release "
                    "user, who never runs Claude Code (docs/setup.md, \"The release user\")")
    for what, p in (("the project", root), ("the framework", framework)):
        if p is not None and not _inside_home(p):
            return (f"{what} ({p}) is outside this user's home folder ({home}) — another user may be able to change "
                    "it; the release user keeps the framework and the project clone in their own profile "
                    "(docs/setup.md, \"The release user\")")
    # a virtual environment's python.exe is a launcher: the interpreter and the standard library load from its base
    base = Path(getattr(sys, "_base_executable", "") or sys.executable)
    for what, p in (("python", Path(sys.executable)), ("python (base of the virtual environment)", base),
                    ("python's standard library", Path(sys.base_prefix)), ("git", Path(shutil.which("git") or "git"))):
        if not _installed_out_of_reach(p):
            return (f"{what} runs from {p}, outside this user's home and the system's program folders — another user "
                    "may be able to replace it; install it under Program Files (docs/setup.md, \"The release user\")")
    return None


FRAMEWORK: Path | None = None             # the framework running, set by pls: checked like the project


def problem(root: Path, session: bool = True) -> str | None:
    """Why the gate records are not yet shared, with what to do; None when they match the upstream. `session`: also
    refuse a run that is not the release user's (every write outside dev; not a role lookup)."""
    used = agent_session_problem(root, FRAMEWORK) if session else None
    if used:
        return used
    code, out = _git(root, "rev-parse", "--is-inside-work-tree")
    if code or out != "true":
        return (f"git does not see a work tree here ({out or 'no output'}) — gate records must be committed and pushed "
                "to the shared remote before a write outside dev")
    code, out = _git(root, "status", "--porcelain", "--untracked-files=all", "--ignored", "--", "gates")
    if code:
        return f"git status of gates/ failed ({out or 'no output'})"
    if out:
        lines = out.splitlines()
        named = ", ".join(ln[3:] for ln in lines[:3]) + (" …" if len(lines) > 3 else "")
        return (f"gates/ has {len(lines)} record change(s) not committed or hidden by an ignore rule ({named}) — "
                "commit them (git add gates && git commit; git add -f for an ignored record, or delete it) and push "
                "to the shared remote before a write outside dev")
    code, out = _git(root, "ls-files", "-v", "--", "gates")
    hidden = [ln[2:] for ln in out.splitlines() if ln[:1] == "S" or ln[:1].islower()] if not code else []
    if code or hidden:
        return (f"git is told not to look at {', '.join(hidden[:3]) or 'gates/'} (skip-worktree / assume-unchanged) — "
                "git update-index --no-skip-worktree --no-assume-unchanged on them, then commit and push")
    code, upstream = _git(root, "rev-parse", "--symbolic-full-name", "@{u}")
    if code or not upstream.startswith("refs/remotes/"):
        return ("the branch has no upstream on the shared remote — push it (git push -u origin <branch>) so the gate "
                "records are seen by the team before a write outside dev")
    short = upstream[len("refs/remotes/"):]
    code, ahead = _git(root, "rev-list", "--count", f"{upstream}..HEAD", "--", "gates")
    code2, behind = _git(root, "rev-list", "--count", f"HEAD..{upstream}", "--", "gates")
    if code or code2:
        return f"git cannot compare with {short} ({ahead if code else behind})"
    if ahead != "0":
        return f"{ahead} commit(s) with gate records are not on {short} yet — git push, then run the command again"
    if behind != "0":
        return (f"{short} has {behind} commit(s) with gate records this copy does not have — git pull (a record may "
                "have been withdrawn), then run the command again")
    return reviewed_problem(root, upstream)


def _remote_of(root: Path, upstream: str) -> str:
    """The remote of a remote-tracking upstream (`refs/remotes/<remote>/<branch>`), as git names it."""
    code, names = _git(root, "remote")
    rest = upstream[len("refs/remotes/"):]
    for name in sorted((names.splitlines() if not code else []), key=len, reverse=True):
        if rest.startswith(name + "/"):
            return name
    return rest.split("/", 1)[0]


def _transport_problem(root: Path, remote: str) -> str | None:
    """Local git settings that make `ls-remote` talk to something other than the remote's URL: a configured
    upload-pack program or a URL rewrite. Refused: the person removes them, or releases as the release user without them."""
    code, out = _git(root, "config", "--get-regexp", r"^remote\..*\.(uploadpack|receivepack)$|^url\..*\.insteadof$")
    if not code and out:
        keys = sorted({ln.split()[0] for ln in out.splitlines()})
        return (f"git settings redirect the remote ({', '.join(keys[:3])}) — the reviewed {REVIEWED_BRANCH} cannot be "
                "trusted through them: remove them, or release as the release user (docs/setup.md, \"The release user\")")
    return None


def _main_on_remote(root: Path, remote: str) -> tuple[str, str]:
    """(sha of exactly refs/heads/<REVIEWED_BRANCH> on the remote, '') or ('', why). `ls-remote` matches patterns
    against the end of ref names (`a/refs/heads/main` matches too): only the exact ref counts, once."""
    code, out = _git(root, "ls-remote", remote, f"refs/heads/{REVIEWED_BRANCH}")
    if code:
        return "", out or "ls-remote failed"
    exact = [ln.split()[0] for ln in out.splitlines() if len(ln.split()) == 2 and ln.split()[1] == f"refs/heads/{REVIEWED_BRANCH}"]
    if len(exact) != 1:
        return "", f"{len(exact)} refs named refs/heads/{REVIEWED_BRANCH}"
    return exact[0], ""


def _files_on_disk(root: Path) -> dict[str, Path]:
    """Every file under gates/ as the file system holds it (whatever case git recorded), keyed `gates/<rel>`."""
    base, out = root / "gates", {}
    for d, _dirs, files in os.walk(base):
        for f in files:
            p = Path(d) / f
            out["gates/" + p.relative_to(base).as_posix()] = p
    return out


def reviewed_problem(root: Path, upstream: str) -> str | None:
    """Why the gate records `pls` reads are not exactly those of the reviewed `main` on the shared remote, or None.
    Compared file by file, byte for byte, against the blobs of the commit the remote names — not through `git status`
    or `git diff`, which local settings (filters, case-insensitive paths, replace refs) can make blind."""
    global LAST_CHECK
    LAST_CHECK = ""
    remote = _remote_of(root, upstream)
    code, url = _git(root, "remote", "get-url", remote)
    where = url if not code else remote
    bad = _transport_problem(root, remote)
    if bad:
        return bad
    sha, why = _main_on_remote(root, remote)
    if not sha:
        return (f"cannot read {REVIEWED_BRANCH} of the shared remote {where} ({why}) — a write outside dev needs its "
                f"gate records reviewed into {REVIEWED_BRANCH} there")
    code, _ = _git(root, "cat-file", "-e", f"{sha}^{{commit}}")
    if code:
        return (f"{REVIEWED_BRANCH} of {where} is at {sha[:10]}, which this copy does not have — git fetch, then run "
                "the command again")
    code, tree = _git(root, "ls-tree", "-r", "-z", "--full-tree", sha, "--", "gates")
    if code:
        return f"git cannot list gates/ of {REVIEWED_BRANCH} at {sha[:10]} ({tree})"
    on_main = {}
    for entry in filter(None, tree.split("\0")):
        meta, path = entry.split("\t", 1)
        on_main[path] = meta.split()[2]
    disk = _files_on_disk(root)
    differ = sorted(set(disk) ^ set(on_main))
    for path in sorted(set(disk) & set(on_main)):
        blob = _blob(root, on_main[path])
        # line endings only: git for Windows checks text out with CRLF (core.autocrlf); the records are JSON
        if blob is None or blob.replace(b"\r\n", b"\n") != disk[path].read_bytes().replace(b"\r\n", b"\n"):
            differ.append(path)
    if differ:
        return (f"{len(differ)} gate record(s) differ from the reviewed {REVIEWED_BRANCH} of {where} at {sha[:10]} "
                f"({', '.join(differ[:3])}{' …' if len(differ) > 3 else ''}) — merge them into {REVIEWED_BRANCH} through "
                "a pull request a second code owner approves, git pull, then run the command again "
                "(docs/setup.md, \"The shared remote\")")
    LAST_CHECK = f"gate records match {REVIEWED_BRANCH} of {where} at {sha[:10]} — check that this is your project's remote"
    return None


def _blob(root: Path, oid: str) -> bytes | None:
    """The raw bytes of a blob (no filters, no replace refs), or None."""
    try:
        p = subprocess.run(["git", "-C", str(root), "--no-replace-objects", "cat-file", "blob", oid],
                           capture_output=True, timeout=60, env=_ENV)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout if p.returncode == 0 else None


_ROLES: dict = {}


def reviewed_roles(root: Path) -> dict[str, str] | None:
    """The environment roles recorded on the reviewed main as this clone last fetched it (`origin/main` or the
    upstream's remote `main`), latest record per environment — local git only, no network, read once per process.
    None when there is no such commit (a project without a shared remote: the local records count)."""
    out = None
    code, upstream = _git(root, "rev-parse", "--symbolic-full-name", "@{u}")
    remote = _remote_of(root, upstream) if not code and upstream.startswith("refs/remotes/") else "origin"
    code, sha = _git(root, "rev-parse", "--verify", "-q", f"refs/remotes/{remote}/{REVIEWED_BRANCH}^{{commit}}")
    key = (str(root.resolve()), sha if not code else "")
    if key in _ROLES:                                # parsed once per commit of main
        return _ROLES[key]
    if not code and sha:
        code, tree = _git(root, "ls-tree", "-r", "-z", "--full-tree", sha, "--", "gates/profile")
        if not code:
            import json
            latest: dict[str, tuple[float, str]] = {}
            for entry in filter(None, tree.split("\0")):
                meta, path = entry.split("\t", 1)
                blob = _blob(root, meta.split()[2])
                try:
                    rec = json.loads((blob or b"{}").decode("utf-8-sig"))
                except ValueError:
                    continue
                if isinstance(rec, dict) and rec.get("field") == "role" and rec.get("env"):
                    try:                                 # records carry their instant with its UTC offset
                        at = datetime.fromisoformat(str(rec.get("at"))).timestamp()
                    except ValueError:
                        at = float("-inf")
                    if rec["env"] not in latest or at >= latest[rec["env"]][0]:
                        latest[rec["env"]] = (at, str(rec.get("value")))
            out = {env: v for env, (_at, v) in latest.items()}
    _ROLES[key] = out
    return out


def checked_against(root: Path) -> str:
    """The line naming the remote and the commit of `main` the last passing check compared with ('' when none)."""
    return LAST_CHECK
