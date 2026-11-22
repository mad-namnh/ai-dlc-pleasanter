"""Claude Code hooks of a project repository (ADR-0029 C1): rules applied by the machine, not remembered by the model.

`pls init` writes them into `<project>/.claude/settings.json`; `pls hook install` adds them to an existing one. Each
hook runs `python "$CLAUDE_PROJECT_DIR/pls.py" hook <pre|post|stop|start|model>` with the event's JSON on stdin (contract read in
the Claude Code documentation, code.claude.com/docs/en/hooks, 2026-11-16 — see the plan folder of ADR-0029):

- pre (PreToolUse, Read|Edit|Write|NotebookEdit|MultiEdit|Bash|Grep|Glob|PowerShell): denies a file tool, a Grep or a
  Glob that reaches a key folder — `.pls/` other than `.pls/exports/`, and outside the project `~/.pls`,
  `PLS_PROFILE_DIR` and the folder of `PLS_CONNECTIONS`; a PowerShell command that names keys, or a protected path
  together with a cmdlet, alias or redirection that changes files (text rules, `_powershell_problem`; the tool name
  `PowerShell` is taken from the re-score of 2026-11-21, not verified in a live session); denies a file edit under the paths only `pls` writes
  (`releases/`, `gates/`, `ops/log/`, `.pls/`, `design/refs-literal.json`; the agent's own `releases/<R>/diff-report.md`, `approvals.md` and
  `g3-verification.md` excepted), an edit of the hooks' own settings (`.claude/settings*.json`) and of the launcher
  `pls.py`, and a Read under `.pls/` (agents never read keys, CLAUDE.md); in the shell, a command that names those
  paths runs only when it is read-only, and a read of `.pls/` other than `.pls/exports/` is denied (an allow-list,
  `pls_hooks_shell`, every permission mode); for a Bash command that runs
  `pls` with `--yes` (or an abbreviation argparse accepts: `--y`, `--ye`) it answers `"ask"`, so Claude Code asks the
  person, who allows it only when they told the agent to use `--yes` for that target (CLAUDE.md Mandatory 1); for a
  Bash command that records a person's decision (`pls gate`, `profile set`, `review`, `jobs-verified`, `refs --keep /
  --ref`, any `--quote`) it also answers `"ask"`, so the person sees the name and the words before the record exists
  (I4, ADR-0014 TB-2); a command that gives a program a pseudo-terminal (`script`, `winpty`, `expect`, `pty.spawn`)
  is asked too, since `pls` takes a typed confirmation only from a terminal (`pls_person`); all three are denied when
  permissions are bypassed (nobody would be asked). Since 2026-11-21 `pls` itself also refuses a decision record
  unless the person types their name at a terminal; neither is a boundary against a program the agent writes
  (ADR-0014 amendment 2026-11-21);
- post (PostToolUse, Edit|Write): after an edit under `config/<site>/`, runs `pls lint` and returns the issues of that
  site next to the tool result (`decision: "block"` + `reason`; the edit itself stays);
- stop (Stop): runs `pls check p1` and `p2` and shows the findings to the person (`systemMessage`); it never keeps the
  agent going (advisory, ADR-0029; the gates decide);
- model (PreModelSwitch): denies a switch to a model other than the project's `model` setting (ADR-0031; contract read
  in the Claude Code documentation, code.claude.com/docs/en/hooks, 2026-11-18: `to_model` is the target model ID, a
  `permissionDecision: "deny"` cancels the switch and its reason is shown to the person; a timeout blocks the switch;
  automatic fallbacks and a session resume do not fire it);
- start (SessionStart, startup|resume): prints, as plain text that Claude Code adds to the session's context, when the
  framework running is not the version the project pinned or a newer release tag exists (ADR-0022; contract read in
  the Claude Code documentation, code.claude.com/docs/en/hooks, 2026-11-18). Advisory: writes outside dev are refused
  by `pls` itself.

A hook that cannot decide (unreadable input, an error inside pls, the launcher missing, python not found, the
variable not set) allows and stays silent — it fails open: the command ends in `|| true`, so it never exits 2, which
would block every tool call or keep a Stop going. These are guardrails inside Claude Code; writes to Pleasanter, gates
and secrets are enforced by `pls` itself (agent-rules, ADR-0014). Limits: the command needs bash (Git Bash on
Windows); a Bash command that names no protected path is not looked at by the allow-list (a script file that
writes, a path built from variables — `pls_hooks_shell`); Bash is matched by its text only (`pls … --yes` and the
recording commands — an indirection such as `$X` is not seen, and a commit message or `echo` that names `pls gate`
asks too, which fails safe); a person's own `!` command is not seen by these hooks.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pls_hooks_shell as SH

PLS_ONLY = ("releases/", "gates/", "ops/log/", ".pls/", "design/refs-literal.json")   # the last: refs decisions
# the files of a release the agent writes: the G3 evidence (pls-p4-test-writer) and, for G4, the Japanese summary and
# the approvals page (pls-p5-release-manager); every other file of a release is written by pls (Nam, 2026-11-20)
AGENT_WRITES = re.compile(r"^releases/[^/]+/(?:diff-report|approvals|g3-verification)\.md$")
SELF = (".claude/settings.json", ".claude/settings.local.json", "pls.py")      # the hooks and their launcher
EDIT_TOOLS = ("Edit", "Write", "NotebookEdit", "MultiEdit")
RUNS_PLS = re.compile(r"(?:^|[\s;&|(/\\])(?:pls\.py|pls)(?=$|[\s\"'])", re.IGNORECASE)   # PLS.py runs it too
YES = re.compile(r"""(?:^|\s)["']?--y(?:e|es)?["']?(?=$|[\s;&|)])""")
# commands whose record stands for a person's own words (I4, ADR-0014 TB-2): a gate, a profile row, an as-is review,
# a verified scheduled-script deploy, a decision on a site id; `--quote` in any pls command, in any abbreviation
# argparse accepts, is such a record too
_SUBCMD = r"""(?:pls\.py|pls)["']?\s+(?:-\S+\s+)*"""
RECORDS = re.compile(_SUBCMD + r"""(?:gate|review|jobs-verified|profile\s+set)(?=$|[\s;&|)])""", re.IGNORECASE)
REFS_DECISION = re.compile(_SUBCMD + r"""refs\b.*?\s--(?:k|ke|kee|keep|r|re|ref)(?=$|[\s=;&|)])""", re.IGNORECASE)
QUOTE = re.compile(r"""(?:^|\s)["']?--q(?:u|uo|uot|uote)?["']?(?=$|[\s=;&|)])""")
# programs that give a command a pseudo-terminal, so that text can be typed into it as if by a person: `pls` takes a
# typed confirmation only from a terminal (pls_person), and these would let an agent type it
PTY = re.compile(
    # a program that types into another one as if it were a person (pls_person reads only a terminal): named where a
    # command starts — after a separator, after env / nohup / exec / time / setsid / timeout N / VAR=value …, behind a
    # path, quotes or a backslash, as `$(which …)`, with or without .exe — or as a console / key-sending API, a
    # pseudo-terminal module or API, a dynamic import, or a direct import of pls and its record modules. Matched on the
    # command and on the command with quotes and backslashes removed (bash joins s\cript, scr''ipt into script)
    r"""(?:^|[;&|(`{]|\$\()\s*(?:(?:\w+=\S*|env|nohup|exec|command|sudo|nice|xargs|stdbuf|time|setsid|chrt|ionice"""
    r"""|timeout\s+\S+)\s+(?:-\S+\s+)*)*['"\\]*(?:[\w.~:-]*[/\\])*(?:script|winpty|expect|unbuffer|empty|socat)"""
    r"""(?:\.exe)?['"]?(?=$|[\s;&|)}])"""
    r"""|\$\(\s*(?:which|command\s+-v|type\s+-p)\s+(?:script|winpty|expect|unbuffer)\b"""
    r"""|\btmux\b.*\bsend-keys\b|\bscreen\b.*\s-X\s+stuff\b|\bssh\b.*(?:\s-t{1,2}\b|requesttty)"""
    r"""|conin\$|writeconsoleinput|createpseudoconsole|sendkeys|wscript\.shell|keybd_event""",
    re.IGNORECASE)
# the same as code, asked only when the command runs an interpreter (a commit message that names them is not code)
INTERPRETER = re.compile(r"(?:^|[\s;&|(`{/\\])(?:python[\d.]*t?w?|py|pypy[\d.]*|ipython\d*|jupyter|xonsh|node|pwsh"
                         r"|powershell|perl|ruby|deno|bun)(?:\.exe)?"
                         r"(?=$|[\s;&|)}])|\.py\b|\.ps1\b|\.js\b|-comobject|add-type", re.IGNORECASE)
PTY_CODE = re.compile(
    r"""\b(?:import|from)\s+(?:[\w.]+\s*(?:as\s+\w+\s*)?,\s*)*(?:pty|pexpect|winpty|ptyprocess)\b|\bpty\.\w+"""
    r"""|['"](?:pty|pexpect|winpty)['"]|\bopenpty\b|\bforkpty\b|ptyprocess|__import__|importlib"""
    r"""|attachconsole|allocconsole|\bsendinput\b"""
    r"""|\bpls_person\b|\bpls_gate\b|\bpls_profile_records\b|\bpls_as_is_review_records\b|\bpls_records_shared\b"""
    r"""|\b(?:import|from)\s+pls\b|\bpls\.(?:main|_main|PP|GT|PR|RS)\b""",
    re.IGNORECASE)
HOOK_CMD = 'python "${CLAUDE_PROJECT_DIR}/pls.py" hook '

SETTINGS = {
    "PreToolUse": [{"matcher": "Read|Edit|Write|NotebookEdit|MultiEdit|Bash|Grep|Glob|PowerShell",
                    "hooks": [{"type": "command", "command": HOOK_CMD + "pre || true", "timeout": 30}]}],
    "PostToolUse": [{"matcher": "Edit|Write|MultiEdit",
                     "hooks": [{"type": "command", "command": HOOK_CMD + "post || true", "timeout": 120}]}],
    "Stop": [{"hooks": [{"type": "command", "command": HOOK_CMD + "stop || true", "timeout": 120}]}],
    "SessionStart": [{"matcher": "startup|resume",
                      "hooks": [{"type": "command", "command": HOOK_CMD + "start || true", "timeout": 60}]}],
    "PreModelSwitch": [{"hooks": [{"type": "command", "command": HOOK_CMD + "model || true", "timeout": 30}]}],
}
# the permission rules every project carries (TD-29): read from the project template, so `pls init` and an upgrade by
# `pls hook install` / `pls skills sync` give a project the same deny / ask rules
TEMPLATE_SETTINGS = Path(__file__).resolve().parents[2] / "templates" / "project" / ".claude" / "settings.json"
DEFAULT_MODEL = "opus"          # every phase of a project runs on the model its skills were evaluated on (ADR-0031)


def _rel(root: Path, file_path: str) -> str | None:
    try:
        return Path(file_path).resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        return None


def _key_areas() -> list[Path]:
    """Folders outside a project that hold keys: the machine profiles (`~/.pls`, `PLS_PROFILE_DIR`) and the folder of a
    `PLS_CONNECTIONS` file (pls_http)."""
    areas = [Path.home() / ".pls"]
    for var in ("PLS_PROFILE_DIR", "PLS_CONNECTIONS"):
        if os.environ.get(var):
            p = Path(os.environ[var])
            areas.append(p if var == "PLS_PROFILE_DIR" else p.parent)
    return areas


def _in_key_area(path: str) -> bool:
    if not path:
        return False
    try:
        p = Path(os.path.expanduser(path)).resolve()
    except (OSError, ValueError, RuntimeError):
        return False
    for area in _key_areas():
        try:
            p.relative_to(area.resolve())
            return True
        except (ValueError, OSError, RuntimeError):
            continue
    return False


def _braces(c: str, depth: int = 0) -> list[str]:
    """`{a,{b,c}}x` → [`ax`, `bx`, `cx`]: every alternative, nested braces included (innermost first)."""
    m = re.search(r"\{([^{}]*)\}", c)
    if not m or depth > 8:
        return [c]
    return [x for alt in m.group(1).split(",") for x in _braces(c[:m.start()] + alt + c[m.end():], depth + 1)]


def _names_keys(pattern: str) -> bool:
    """A file pattern that can reach a `.pls` folder other than `.pls/exports/…`: named, or matched by a glob
    component (`[.]pls`, `?pls`, `{.pls,x}`, `*pls`) — ripgrep and the Glob tool do not keep bash's leading-dot rule."""
    import fnmatch
    import posixpath
    raw = pattern.replace("\\", "/")
    for p in _braces(raw):
        p = posixpath.normpath(p) if p else p       # ?pls/exports/../connections.json is ?pls/connections.json
        if _names_keys_one(p):
            return True
    return False


def _names_keys_one(p: str) -> bool:
    import fnmatch
    if any(SH._key_path(w) for w in [p] + p.split("/**/")):
        return True
    cs = [c for c in p.split("/") if c]
    last = cs[-1].casefold() if cs else ""          # the key files themselves, wherever the pattern looks for them
    if last and (fnmatch.fnmatchcase("connections.json", last) and "connections" in last
                 or last.endswith(".key") or fnmatch.fnmatchcase("test-users", last) and "test-users" in last):
        return True
    for i, c in enumerate(cs):
        if "pls" in c.casefold() and any(fnmatch.fnmatchcase(".pls", alt) for alt in _braces(c.casefold())):
            rest = cs[i + 1:]
            return not (rest and rest[0].casefold() == "exports")
    return False


def _search_names_keys(root: Path, tool: str, inp: dict) -> bool:
    """A Grep or Glob whose folder or file pattern points into `.pls/` (other than `.pls/exports/`) or a key folder.
    Grep's `pattern` is a regular expression over file contents, not a path: only its `path` and `glob` name files."""
    where = str(inp.get("path") or "")
    rel = _rel(root, where) if where else None
    if (rel and SH._key_path(rel)) or (where and (_in_key_area(where) or SH._key_path(where))):
        return True
    if where and rel is None and (Path(where) / ".pls").is_dir():   # another project: a search there reaches its keys
        return True
    names = [str(inp.get("glob") or "")] + ([str(inp.get("pattern") or "")] if tool == "Glob" else [])
    return any(n and _names_keys(n) for n in names)


def pre(root: Path, event: dict) -> dict | None:
    tool, inp = event.get("tool_name"), event.get("tool_input") or {}
    if tool in ("Grep", "Glob"):
        found = _search_names_keys(root, tool, inp)
        if found:
            return _answer("deny", ".pls/ and the machine-profile folders hold keys and connections: agents never "
                           "search them (CLAUDE.md, Mandatory 1); site exports in .pls/exports/ may be read")
        return None
    if tool in EDIT_TOOLS or tool == "Read":
        where = str(inp.get("file_path") or inp.get("notebook_path") or "")
        if _in_key_area(where) or (SH._key_path(where) and _rel(root, where) is None):   # another project's .pls/
            return _answer("deny", "this folder holds the operator's keys and connections (~/.pls, the machine "
                           "profiles): agents never read or write it (CLAUDE.md, Mandatory 1)")
        rel = _rel(root, str(inp.get("file_path") or inp.get("notebook_path") or ""))
        rel = rel.casefold() if rel else rel     # Windows and macOS file systems ignore case: so does the guard
        if rel and tool == "Read" and (rel == ".pls" or rel.startswith(".pls/")):
            return _answer("deny", ".pls/ holds keys and connections: agents never read it (CLAUDE.md, Mandatory 1)")
        if rel and tool != "Read" and any(rel == p.rstrip("/") or rel.startswith(p) for p in PLS_ONLY) \
                and not AGENT_WRITES.match(rel):
            return _answer("deny", f"{rel} is written only by pls (releases, gate records, run log, local keys): run "
                           "the pls command that owns it instead (ADR-0029)")
        if rel and tool != "Read" and rel in SELF:
            return _answer("deny", f"{rel} carries this project's hooks or their launcher: the person changes it "
                           "(pls hook install, pls init), not the agent (ADR-0029)")
    if tool == "Bash":
        cmd = str(inp.get("command") or "")
        # the Bash tool keeps the folder of an earlier `cd`; the event names it in `cwd`
        here = _rel(root, str(event.get("cwd") or root))
        if here and any(SH._matches(c, ".pls", True) for c in SH._comps(here)[:1]):   # exports sit next to keys
            leave = re.fullmatch(r"\s*cd\s+(\"?\$\{?CLAUDE_PROJECT_DIR\}?\"?|~|/[^\s;&|]*)\s*", cmd)
            if not (leave and ".pls" not in leave.group(1).casefold()):
                return _answer("deny", "the shell is inside .pls/ (keys and connections): run only `cd "
                               "\"$CLAUDE_PROJECT_DIR\"` to leave it (CLAUDE.md, Mandatory 1)")
            return None
        why = SH.shell_problem(cmd, root.name, root_path=root.resolve().as_posix(),
                               start_inside=bool(here) and here != "." and (SH._path_protected(here) or SH._near(here)))
        if why:
            return _answer("deny", f"{why}: releases/, gates/, ops/log/ and .pls/ are written only by pls, the hooks "
                           "and pls.py only by the person, and keys are never read — run the pls command that owns it "
                           "(ADR-0029, ADR-0014 TB-1)")
        return _command_rules(cmd, event)
    if tool == "PowerShell":
        cmd = str(inp.get("command") or "")
        why = _powershell_problem(cmd, root.name)
        if why:
            return _answer("deny", f"{why}: releases/, gates/, ops/log/ and .pls/ are written only by pls, the hooks "
                           "and pls.py only by the person, and keys are never read — run the pls command that owns it "
                           "(ADR-0029, ADR-0014 TB-1)")
        return _command_rules(cmd, event)
    return None


def _command_rules(cmd: str, event: dict) -> dict | None:
    """Rules for a shell command line (Bash or PowerShell) once it names no protected path: `pls` with `--yes`, a
    pseudo-terminal program, a command that records a person's decision. Text rules: `pls` itself refuses decision
    records and stg writes without the person typing at a terminal (pls_person)."""
    if RUNS_PLS.search(cmd) and YES.search(cmd):
        if event.get("permission_mode") in ("bypassPermissions", "dontAsk"):   # nobody would be asked
            return _answer("deny", "pls with --yes while permissions are bypassed: nobody can confirm it — ask the "
                           "person to run it themselves (CLAUDE.md, Mandatory 1)")
        return _answer("ask","pls with --yes skips its typed confirmation: allow only if you told the agent to "
                       "use --yes for this target (CLAUDE.md, Mandatory 1); otherwise deny and run it yourself")
    joined = re.sub(r"['\"\\]", "", cmd)
    code = event.get("tool_name") == "PowerShell" or INTERPRETER.search(joined)
    if PTY.search(cmd) or PTY.search(joined) or code and (PTY_CODE.search(cmd) or PTY_CODE.search(joined)):
        if event.get("permission_mode") in ("bypassPermissions", "dontAsk"):   # nobody would be asked
            return _answer("deny", "this command runs a program in a pseudo-terminal, where it can type a "
                           "confirmation that only a person may type (I4): the person runs it themselves")
        return _answer("ask", "this command runs a program in a pseudo-terminal, where text can be typed into it "
                       "as if by a person — pls takes decisions and writes outside dev only from a person typing "
                       "at a terminal: allow only if you know why the agent needs it (I4)")
    # no exemption for -h / --help: a help word elsewhere in the line (inside a quote, after `#`, in another
    # command) would silence a real record; asking before a help call costs the person one click
    if RUNS_PLS.search(cmd) and (
            RECORDS.search(cmd) or REFS_DECISION.search(cmd) or QUOTE.search(cmd)):
        if event.get("permission_mode") in ("bypassPermissions", "dontAsk"):   # nobody would be asked
            return _answer("deny", "this pls command records a person's decision and nobody can be asked while "
                           "permissions are bypassed: the person runs it themselves (I4)")
        return _answer("ask", "this pls command records a person's decision (gate, profile row, review, verified "
                       "deploy, site-id decision): allow only if the name and the quote are your own words, said "
                       "in this session for this decision; otherwise deny (I4, ADR-0014 TB-2)")
    return None


def _answer(decision: str, reason: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                   "permissionDecisionReason": reason}}


def edited_site(root: Path, event: dict) -> str | None:
    """The config site an edit touched (config/<site>/…, scripts included), else None."""
    rel = _rel(root, str((event.get("tool_input") or {}).get("file_path") or ""))
    if not rel:
        return None
    m = re.match(r"^config/([^/]+)/", rel)
    return m.group(1) if m else None


def post(issues: list[dict], site: str) -> dict | None:
    mine = [i for i in issues if i.get("site") in (site, "_tenant")]
    if not mine:
        return None
    lines = [f"{i['rule']}  {i['site']}  {i['msg']}" for i in mine[:20]]
    more = f"\n… {len(mine) - 20} more (pls lint)" if len(mine) > 20 else ""
    return {"decision": "block", "reason": f"pls lint after this edit ({len(mine)} issue(s)):\n" + "\n".join(lines) + more}


def stop(event: dict, findings: list[dict]) -> dict | None:
    if event.get("stop_hook_active") or not findings:
        return None
    by_phase: dict[str, int] = {}
    for x in findings:
        by_phase[x["phase"]] = by_phase.get(x["phase"], 0) + 1
    counts = ", ".join(f"{p} {n}" for p, n in sorted(by_phase.items()))
    return {"systemMessage": f"pls check: {counts} finding(s) — run `pls check p1` / `pls check p2` before G1 / G2 "
                             "(the gates refuse on findings)"}


def project_model(root: Path) -> str | None:
    """The model the project's committed settings name (`.claude/settings.json` → `model`), or None."""
    try:
        data = json.loads((root / ".claude" / "settings.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    m = data.get("model") if isinstance(data, dict) else None
    return m.strip() if isinstance(m, str) and m.strip() else None


FAMILIES = ("opus", "sonnet", "haiku", "fable")       # aliases the check understands (ADR-0031)
_SUFFIX = re.compile(r"\[[^\]]*\]$")                   # a context-window suffix such as [1m]
_MODEL_ID = re.compile(r"claude-[a-z]+(?:-[0-9]+)+")


def _same_model(configured: str, to_model: str) -> bool | None:
    """Whether `to_model` is the configured model: a family alias (`opus`, also `opus[1m]`) matches every model ID of
    that family; a model ID (`claude-opus-5-5`, also with `[1m]` or a date suffix) matches only itself. None when the
    setting has another form (e.g. `opusplan`, a gateway name): the check does not apply, it never locks a project."""
    c, t = _SUFFIX.sub("", configured.strip().casefold()), _SUFFIX.sub("", to_model.strip().casefold())
    if c in FAMILIES:
        return re.search(rf"(^|[-_.]){re.escape(c)}([-_.]|$)", t) is not None
    if _MODEL_ID.fullmatch(c):
        return t == c or re.fullmatch(rf"{re.escape(c)}-\d{{8}}", t) is not None
    return None


def model_switch(root: Path, event: dict) -> dict | None:
    """PreModelSwitch (ADR-0031): a switch to a model other than the project's is denied — the model is the project's
    decision, made by a commit to `.claude/settings.json`, not the developer's. Nothing configured, or an event
    without a target model: no answer (the switch goes ahead)."""
    configured, to_model = project_model(root), event.get("to_model")
    if not configured or not isinstance(to_model, str) or not to_model.strip():
        return None
    if _same_model(configured, to_model) is not False:          # the same model, or a setting the check cannot read
        return None
    return {"hookSpecificOutput": {"hookEventName": "PreModelSwitch", "permissionDecision": "deny",
                                   "permissionDecisionReason":
                                       f"This project runs every phase on '{configured}' (.claude/settings.json `model`; "
                                       f"its skills are evaluated on it, ADR-0031). '{to_model}' is not used here; the "
                                       "model is changed by a commit to the project settings, decided by the G4 owner."}}


def install(settings_file: Path) -> list[str]:
    """Add or update the hooks of this module in a settings file, the template's deny / ask permission rules it lacks,
    and the project's model when it names none; returns the events written (and "permissions" / "model" when those
    were added). Entries of other hooks
    are kept as they are; this module's own entries (a command that runs `pls.py" hook`) are replaced by the current
    ones when they differ, so a later change of the hook command reaches projects that already have hooks."""
    data = _read(settings_file)
    added = _merge(settings_file, data)
    if added:                                        # nothing to add: the person's file is left as it is
        settings_file.parent.mkdir(parents=True, exist_ok=True)
        settings_file.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return added


def _read(settings_file: Path) -> dict:
    try:
        data = json.loads(settings_file.read_text(encoding="utf-8-sig")) if settings_file.exists() else {}
    except ValueError as ex:
        raise ValueError(f"{settings_file}: not readable JSON ({ex}) — the person fixes it, then runs pls hook install")
    except OSError as ex:                            # a folder in its place, no permission: said, never a crash
        raise ValueError(f"{settings_file}: cannot be read ({ex.strerror or ex}) — the person fixes it, then runs pls hook install")
    if not isinstance(data, dict) or not isinstance(data.get("hooks", {}), dict):
        raise ValueError(f"{settings_file}: not a JSON object with an object `hooks` — fix it, then run pls hook install")
    return data


def problems(settings_file: Path) -> list[str]:
    """Why this project's hooks would not run as the framework ships them (missing, outdated, unreadable), each line
    with what to do; [] when `pls hook install` would change nothing. Read only: the hooks fail open (a missing or old
    hook allows silently), so `pls status` and `pls skills check` say it instead (readiness review F-03)."""
    rel = ".claude/settings.json"
    if not settings_file.exists():
        return [f"{rel}: no Claude Code hooks in this project — guardrails (protected paths, --yes, recorded decisions) "
                "are off: the person runs `pls hook install` and commits the file"]
    try:
        data = _read(settings_file)
        stale = _merge(settings_file, data)
    except ValueError as ex:
        return [str(ex)]
    found = [] if not stale else [f"{rel}: hooks or permission rules missing or older than this framework "
                                  f"({', '.join(stale)}) — the person runs `pls hook install` and commits the file"]
    # `disableAllHooks` switches every hook off (key named in the Claude Code settings documentation; whether a
    # managed policy can do the same is not checked here); the local file is the person's own and stays uncommitted
    for name in ("settings.json", "settings.local.json"):
        f = settings_file.parent / name
        try:
            other = data if name == settings_file.name else (json.loads(f.read_text(encoding="utf-8-sig"))
                                                              if f.is_file() else {})
        except (OSError, ValueError):
            continue                                 # the local file is not this check's to judge
        if isinstance(other, dict) and other.get("disableAllHooks") is True:
            found.append(f".claude/{name}: disableAllHooks is true — every hook of this project is off; the person "
                         "removes the key")
    return found


def _merge(settings_file: Path, data: dict) -> list[str]:
    """Bring `data` (a settings object) to this module's hooks and the project model, in place; the events changed."""
    hooks = data.setdefault("hooks", {})
    added = []
    for event, groups in SETTINGS.items():
        have = hooks.setdefault(event, [])
        if not isinstance(have, list):
            raise ValueError(f"{settings_file}: hooks.{event} is not a list")
        def own(h) -> bool:
            return isinstance(h, dict) and "pls.py\" hook" in str(h.get("command", ""))
        kept = []                                    # every group without this module's hooks; a mixed group keeps
        for g in have:                               # the person's hooks, an emptied group goes
            if isinstance(g, dict) and isinstance(g.get("hooks"), list) and any(own(h) for h in g["hooks"]):
                rest = [h for h in g["hooks"] if not own(h)]
                if rest:
                    kept.append(dict(g, hooks=rest))
            else:
                kept.append(g)
        new = kept + json.loads(json.dumps(groups))
        if new == have:
            continue                                 # already current
        have[:] = new
        added.append(event)
    if _merge_permissions(settings_file, data):
        added.append("permissions")
    m = data.get("model")
    if not (isinstance(m, str) and m.strip()):        # the project's model; a value the person set is kept (ADR-0031)
        data["model"] = DEFAULT_MODEL
        added.append("model")
    return added


def template_permissions() -> dict[str, list[str]]:
    """The `deny` and `ask` rules of the project template ({} when the framework has none)."""
    try:
        perms = json.loads(TEMPLATE_SETTINGS.read_text(encoding="utf-8-sig")).get("permissions") or {}
    except (OSError, ValueError):
        return {}
    return {k: [x for x in perms.get(k) or [] if isinstance(x, str)] for k in ("deny", "ask")}


def _merge_permissions(settings_file: Path, data: dict) -> bool:
    """Add the template's deny / ask rules that `data` lacks, in place; the person's own rules (allow ones included)
    are kept as they are and never removed. True when a rule was added."""
    want = template_permissions()
    if not any(want.values()):
        return False
    perms = data.setdefault("permissions", {})
    if not isinstance(perms, dict):
        raise ValueError(f"{settings_file}: permissions is not an object — fix it, then run pls hook install")
    changed = False
    for kind, rules in want.items():
        have = perms.setdefault(kind, [])
        if not isinstance(have, list):
            raise ValueError(f"{settings_file}: permissions.{kind} is not a list — fix it, then run pls hook install")
        for rule in rules:
            if rule not in have:
                have.append(rule)
                changed = True
    return changed


def _bash() -> str | None:
    """The shell Claude Code runs hook commands in: Git Bash on Windows (System32\bash.exe is WSL, not it)."""
    import os
    import shutil
    if os.name == "nt":
        git = shutil.which("git")                    # Git for Windows, also a per-user install: <Git>\cmd\git.exe
        up = Path(git).resolve().parents if git else []          # <Git>/cmd/git.exe or <Git>/ucrt64/bin/git.exe
        near_git = [str(up[i] / "bin" / "bash.exe") for i in (1, 2) if len(up) > i]
        for c in (os.environ.get("CLAUDE_CODE_GIT_BASH_PATH"), r"C:\Program Files\Git\bin\bash.exe", *near_git):
            if c and Path(c).is_file():
                return c
        w = shutil.which("bash")                     # System32 and WindowsApps hold the WSL launcher, not Git Bash
        return w if w and not any(x in w.casefold() for x in ("system32", "windowsapps")) else None
    return shutil.which("bash")


def self_test(root: Path, run=None) -> list[str]:
    """Run the installed pre hook the way Claude Code does (bash, the project folder in CLAUDE_PROJECT_DIR) on an edit of
    a gate record, and check that it answers deny. A hook that cannot start (bash or python not found, the launcher
    missing) fails open in a session, so this is how a person sees it; returns the problems, [] when it works."""
    import os
    import subprocess
    found = problems(root / ".claude" / "settings.json")
    if found:
        return found
    data = _read(root / ".claude" / "settings.json")
    own = [h for g in data["hooks"].get("PreToolUse", []) if isinstance(g, dict)
           for h in g.get("hooks", []) if isinstance(h, dict) and "pls.py\" hook pre" in str(h.get("command", ""))]
    cmds = [h.get("command") for h in own]
    limit = own[0].get("timeout") if isinstance(own[0].get("timeout"), (int, float)) else 30   # what Claude Code allows
    bash = _bash()
    if not bash:
        return ["bash not found (Git Bash on Windows): Claude Code cannot run the hooks — install Git for Windows"]
    event = {"hook_event_name": "PreToolUse", "tool_name": "Edit", "cwd": str(root),
             "tool_input": {"file_path": str(root / "gates" / "hook-self-test.json")}}
    run = run or subprocess.run
    try:
        p = run([bash, "-c", cmds[0]], input=json.dumps(event).encode("utf-8"), capture_output=True, timeout=limit,
                env={**os.environ, "CLAUDE_PROJECT_DIR": str(root)})
        answer = json.loads((p.stdout or b"").decode("utf-8") or "null")
    except (OSError, ValueError, subprocess.TimeoutExpired) as ex:
        answer, p = None, ex
    decision = ((answer or {}).get("hookSpecificOutput") or {}).get("permissionDecision") if isinstance(answer, dict) else None
    if decision == "deny":
        return []
    err = getattr(p, "stderr", b"") or b""
    return [f"the installed pre hook did not deny an edit under gates/ (answer: {decision or 'none'}) — it fails open: "
            "check that `python` on the PATH of bash runs Python 3.10+ (on Windows not the Microsoft Store alias) and "
            "that pls.py is the framework's launcher (`pls skills sync`)"
            + (f"; stderr: {err.decode('utf-8', 'replace').strip()[:200]}" if err.strip() else "")]


# PowerShell (Claude Code's PowerShell tool on Windows): cmdlets, aliases and .NET calls that change files, and
# redirection; a command that names a protected path is denied when it holds one of them
_PS_WRITES = re.compile(
    r"(?:^|[\s;|(&{])(?:set-content|add-content|out-file|new-item|remove-item|copy-item|move-item|rename-item"
    r"|clear-content|clear-item|set-item|tee-object|ni|sc|ac|rm|rmdir|del|erase|rd|ri|cp|copy|cpi|mv|move|mi|rni"
    r"|ren|tee|robocopy|xcopy|export-csv|export-clixml|expand-archive|compress-archive|start-bitstransfer)"
    r"(?:\.exe)?(?=$|[\s;|)}])|>|-outfile\b|-destinationpath\b|-destination\b|\[(?:system\.)?io\.(?:file|directory)\]"
    r"|\.(?:writealltext|writealllines|writeallbytes|appendalltext|delete|moveto|copyto)\(",
    re.IGNORECASE)
_PS_READ = {"get-content", "gc", "cat", "type", "get-childitem", "gci", "ls", "dir", "select-string", "sls",
            "test-path", "get-item", "gi", "measure-object", "measure", "get-filehash", "format-hex", "resolve-path",
            "split-path", "join-path", "write-output", "echo", "where-object", "where", "foreach-object", "select-object",
            "select", "sort-object", "sort", "format-table", "ft", "format-list", "fl", "out-string", "convertfrom-json",
            "jq", "findstr"}
_PS_HOME = re.compile(r"\$(?:home|env:userprofile|env:home)\b", re.IGNORECASE)


_PS_NAMES = {"remove-item": "rm", "ri": "rm", "del": "rm", "erase": "rm", "rd": "rm", "rmdir": "rm",
             "move-item": "mv", "mi": "mv", "move": "mv"}


def _powershell_problem(cmd: str, root_name: str = "") -> str | None:
    """Why a PowerShell command must be refused, or None. Matched on its text, after the backtick escapes and quotes
    PowerShell removes (`g`ates`, 'ga'+'tes' is not joined): a path built in a variable is not seen — a guardrail like
    the Bash rules, not a boundary; `pls` enforces records and writes itself."""
    plain = _PS_HOME.sub("~", re.sub(r"[`'\"]", "", cmd)).replace("\\", "/")
    words = re.findall(r"[^\s;|&(){}<>,=]+", plain)
    if any(SH._key_path(w) or (w.startswith(("~", "/")) or re.match(r"[a-z]:/", w, re.I)) and _in_key_area(w)
           for w in words):
        return ".pls/ and the machine-profile folders hold keys and connections: agents never read or copy them " \
               "(CLAUDE.md, Mandatory 1)"
    parts = [x.split() for x in re.split(r"[;|&\n{}]+", plain) if x.split()]   # a script block's commands too
    # for the reading-commands rule also a sub-expression's commands: `cat $(python -c …)` runs python
    inner = [x.split() for x in re.split(r"[;|&\n{}()]+|\$(?=\()", plain) if x.split()]
    if any(SH._path_protected(w) for w in words):            # as the Bash rules: only reading commands there
        if _PS_WRITES.search(plain):
            return "a PowerShell command that changes files names a protected path"
        for ws in inner:
            name = SH._name(ws[0])
            sub = next((w for w in ws[1:] if not w.startswith("-")), "")
            if not (name in _PS_READ or name == "git" and sub in SH._GIT_READ or SH._runs_pls(name, ws[1:])
                    or len(ws) == 1 and re.fullmatch(r"\$\w+(?:\.\w+)*", ws[0])):   # a member expression ($_.Name) only
                return f"{ws[0]} is not a reading command, and the command names a protected path"
    for k, ws in enumerate(parts):                           # the destructive commands of the Bash rules
        name = SH._name(ws[0])
        low = [w.casefold() for w in ws[1:]]
        if _PS_NAMES.get(name) == "rm" and (k > 0 and re.search(r"\|\s*" + re.escape(ws[0]), plain)
                                             or any(w in (".", "..", "*", "./*", "$pwd", "(get-location)", "get-location)",
                                                          "$pwd.path", root_name.casefold()) for w in low)):
            return "removal of the project folder or of everything piped into it"
        if name == "cmd" and re.search(r"\b(?:rmdir|rd|del|erase)\b.*\s/s\b", " ".join(low)):
            return "cmd removal of a whole tree"
        if name == "robocopy" and any(w in ("/mir", "/purge", "/move") for w in low):
            return "robocopy /MIR, /PURGE or /MOVE deletes files"
        why = SH._destructive(_PS_NAMES.get(name, name), ws[1:], root_name)
        if why:
            return why
        if name == "git" and any(SH._path_protected(w) for w in ws[1:]):
            sub = next((w for w in ws[1:] if not w.startswith("-")), "")
            if sub not in SH._GIT_READ:
                return f"git {sub} on a protected path"
    return None
