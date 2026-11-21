"""The person at a terminal: the one place `pls` reads a typed confirmation (I4).

A decision record (`gate`, `profile set`, `review`, `jobs-verified`, `refs --keep/--ref`) and a write outside dev count
only when a person types the confirmation at an interactive terminal. An agent's shell tool has no terminal on stdin,
and text piped into stdin is not a person, so neither can stand in for the typing — however the command line was
spelled. This is what makes the person's approval independent of the project hook, which matches command text only
and can be got around (readiness re-score 2026-11-21, N-01).

Limit: a program that creates a pseudo-terminal (`script`, `winpty`, `expect`) can still type for an agent; the
project hook asks before such programs, and the person's own permission settings decide the rest.
"""
from __future__ import annotations

import os
import shlex
import subprocess
import sys

# (command, how the person who decides is named on the command line); refs records only with --keep or --ref
DECISION_COMMANDS = {"gate": "approver", "profile": "approver", "review": "approver", "jobs-verified": "by",
                     "refs": "by"}


def typed(prompt: str) -> str | None:
    """What the person typed at an interactive terminal, or None when stdin is not one (piped text, an agent's tool)."""
    if not sys.stdin or not sys.stdin.isatty():
        return None
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


def confirm(token: str, what: str, label: str) -> str:
    """'' when the person typed `token` at a terminal after reading `what`; otherwise why nothing is written."""
    print(what)
    got = typed(f"type {label} to confirm ({token}): ")
    if got is None:
        return "no terminal to type the confirmation"
    return "" if got == token else "not confirmed"


def decision(a) -> str | None:
    """The name of the person a parsed command records a decision for ('' when the option is missing or blank), or
    None when the command records no decision. A blank name is refused by the caller, never passed on unconfirmed."""
    field = DECISION_COMMANDS.get(getattr(a, "cmd", ""))
    if not field or (a.cmd == "refs" and not (a.keep or a.ref)):
        return None
    return (getattr(a, field, None) or "").strip()


def command_line(argv: list[str]) -> str:
    """The command as the person pastes it into their own terminal: double quotes on Windows (cmd, PowerShell and Git
    Bash all read them), POSIX quoting elsewhere."""
    if os.name == "nt":
        return "python pls.py " + subprocess.list2cmdline(argv)
    return "python pls.py " + " ".join(shlex.quote(x) for x in argv)


def summary(a) -> str:
    """What the record will say, shown before the person types."""
    if a.cmd == "gate":
        what = f"{a.gate} {a.decision}" + (f" for {', '.join(a.item + a.release)}" if a.item or a.release else "")
    elif a.cmd == "profile":
        what = f"profile {a.field} = {a.value!r}" + (f" for {a.env}" if a.env else "")
    elif a.cmd == "review":
        what = f"as-is review of {a.site}"
    elif a.cmd == "jobs-verified":
        what = f"scheduled scripts of {a.release} deployed and checked"
    else:
        what = f"site id in {a.site} scripts " + (f"kept as a number: {a.keep!r}" if a.keep else f"marked as a reference: {a.ref!r}")
    return f"records a decision of {decision(a)}: {what}\n  their words: {(a.quote or '').strip()!r}"
