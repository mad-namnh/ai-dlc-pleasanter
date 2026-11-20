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

What this gives: the stg write uses records the team can see on the remote. What it does not give: a review before
the write — any pushed branch counts, and the review of `gates/` by a second code owner happens in the pull request
to `main` (docs/setup.md, "The shared remote"). Limits: the upstream is read from the local remote-tracking branch as
the last fetch or push left it (a ref edited by hand is not detected); a remote that is a local folder counts as a
remote; branch protection and CODEOWNERS are settings of the remote, which `pls` cannot read.
"""
from __future__ import annotations

import subprocess
from pathlib import Path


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
    return None
