"""Gate records on the shared remote before a write outside dev (readiness review F-04, ADR-0014 TB-3, TD-17).

A gate or profile record is a plain file under `gates/`; on one machine anyone can write, change or delete it, and a
local history can be rewritten. What makes a forged or changed record visible is that it reaches the project's shared
remote, where the team sees it and the history stays. So before `pls apply`, `bootstrap`, `migrate` or a
record-changing `pls test --release` writes to stg — once, before the person's confirmation — it checks from the
local repository only (no network) that the records it trusts are the ones on the remote:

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

import subprocess
from pathlib import Path

REVIEWED_BRANCH = "main"                 # the branch of the shared remote that a second code owner reviews


def _git(root: Path, *args: str) -> tuple[int, str]:
    try:
        p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError) as ex:
        return 1, str(ex)
    out = (p.stdout or "").strip()
    return p.returncode, out if p.returncode == 0 else (out or (p.stderr or "").strip())   # warnings are not output


def problem(root: Path) -> str | None:
    """Why the gate records are not yet shared, with what to do; None when they match the upstream."""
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


def reviewed_problem(root: Path, upstream: str) -> str | None:
    """Why the gate records are not those of the reviewed `main` on the shared remote, or None."""
    remote = _remote_of(root, upstream)
    code, url = _git(root, "remote", "get-url", remote)
    where = url if not code else remote
    code, out = _git(root, "ls-remote", remote, f"refs/heads/{REVIEWED_BRANCH}")
    if code or not out.split():
        return (f"cannot read {REVIEWED_BRANCH} of the shared remote {where} ({out or 'no such branch'}) — a write "
                f"outside dev needs its gate records reviewed into {REVIEWED_BRANCH} there")
    sha = out.split()[0]
    code, _ = _git(root, "cat-file", "-e", f"{sha}^{{commit}}")
    if code:
        return (f"{REVIEWED_BRANCH} of {where} is at {sha[:10]}, which this copy does not have — git fetch, then run "
                "the command again")
    code, diff = _git(root, "diff", "--name-only", sha, "HEAD", "--", "gates")
    if code:
        return f"git cannot compare gates/ with {REVIEWED_BRANCH} of {where} ({diff})"
    if diff:
        names = diff.splitlines()
        return (f"{len(names)} gate record(s) differ from the reviewed {REVIEWED_BRANCH} of {where} "
                f"({', '.join(names[:3])}{' …' if len(names) > 3 else ''}) — merge them into {REVIEWED_BRANCH} through a "
                "pull request a second code owner approves, git pull, then run the command again "
                "(docs/setup.md, \"The shared remote\")")
    return None


def checked_against(root: Path) -> str:
    """One line naming the remote and the commit of `main` the records were checked against ('' when unknown)."""
    code, upstream = _git(root, "rev-parse", "--symbolic-full-name", "@{u}")
    if code or not upstream.startswith("refs/remotes/"):
        return ""
    remote = _remote_of(root, upstream)
    code, url = _git(root, "remote", "get-url", remote)
    code2, out = _git(root, "ls-remote", remote, f"refs/heads/{REVIEWED_BRANCH}")
    if code or code2 or not out.split():
        return ""
    return f"gate records match {REVIEWED_BRANCH} of {url} at {out.split()[0][:10]} — check that this is your project's remote"
