"""Shell commands near the records, the hooks or the local keys: an allow-list (readiness review F-04, ADR-0014 TB-1).

The pre hook denies an Edit / Write under `releases/`, `gates/`, `ops/log/`, `.pls/` and of the hooks' own files; a
Bash command could do the same. A list of dangerous commands is never complete (two review rounds found new ways each
time), so the rule is turned around (Nam, 2026-11-20): a simple command whose words name a protected path runs only
when it is a known read-only command; everything else that names one is denied.

- Protected names: `gates`, `releases`, `ops/log`, `.pls`, `.claude/settings*.json`, `pls.py` — as a path component,
  in any case, anywhere in a word (inside quotes, inline code, `@file`), and as globs bash would expand to them (`*`
  at the start of a relative path; `.p*` for dot-names: a bash glob matches a leading dot only when it starts with one).
- Keys: any word naming `.pls` or a path in it other than `.pls/exports/` is denied, whatever the command (keys and
  connections are never read, CLAUDE.md Mandatory 1; site exports may be read, Nam 2026-11-20).
- Read-only commands allowed on protected paths: `cat`, `ls`, `grep` (`egrep`, `fgrep`, `rg` without `--pre`),
  `head`, `tail`, `wc`, `diff`, `cmp`, `jq`, `stat`, `file`, `md5sum`, `sha256sum`, `basename`, `dirname`,
  `realpath`, `test`, `[`, `echo`, `printf`, `true`, `cd` / `pushd` / `popd`; `find` without an action (`-delete`,
  `-exec`, `-ok`, `-fprint` …); `git add|commit|log|diff|show|status|blame|ls-files|grep|rev-parse` without
  `--output` / `-O`, `git checkout -b <new>`, `git restore --staged`, `git reset` without `--hard`; `pls` itself
  (`pls.py` as the script operand; it may also name `.pls/packages/`); `python -c` that only reads `.pls/exports/`
  with `json` and a one-argument `open()`.
- Output redirections into a protected path are denied. The agent's own files (Nam, 2026-11-20) —
  `releases/<R>/diff-report.md`, `approvals.md`, `g3-verification.md` — are not protected; `mkdir releases/<R>` runs.
- `cd` into a protected folder makes the rest of the line count as naming it, and so does a working folder kept from
  an earlier call (the event's `cwd`); `cd` into `.pls/`, or a shell already in it, is denied.
- Before reading: `#` comments are removed, backslash-newlines joined, and the body of a heredoc taken by a read-only
  command or git is dropped as data — with an unquoted delimiter only its `$(…)` / backticks are kept, which bash
  runs; a body fed on (a pipe, `eval`, `source`, a shell or interpreter) is read as commands. `$(…)` and backticks
  are read as commands of their own, innermost first, and then stand in the outer command for a protected path when
  their command names one (`rm $(ls gates/*)` is `rm` on a record); a word that still holds one is denied.
  Abbreviated git long options (`--har`) count as the option they abbreviate. A line the
  lexer cannot split is denied when it names a protected path. Windows forms that name the same file are matched:
  8.3 aliases (`PLS~1`, `SETTIN~1.JSO`), a trailing dot or space, a `:stream` suffix.
- Denied whatever they name, because they delete or roll back records without naming them: `git reset
  --hard|--keep|--merge`, `git clean` (except `-n`), `git stash -u|-a|--all|--include-untracked`, `git
  checkout|restore|switch` forced, from another source or of the whole tree, `git rm` of the whole tree, `git -c`;
  `rm`, `rmdir`, `mv`, `find -delete` of `.`, `..`, `~+`, `$PWD`, `$CLAUDE_PROJECT_DIR` or the project folder;
  `xargs`, `while read` and stdin-fed shells in a line that names a protected path.

This is a guardrail against mistakes, not a security boundary (TD-76): it reads text, and bash expands text in
more ways than it models. Not caught: brace expansion (`.pl{s,}`), ANSI-C escapes (`$'\\x67ates'`), POSIX bracket
classes (`[[:alpha:]]`), extglob, a command that names no protected path (a script file that writes, `tar -x` or
`cp -r … .` into the project, a path built from variables, `grep -r … .` reading `.pls/` along the way),
`git checkout <older commit>` (history stays; the shared remote keeps the records). Plain `git stash` is allowed:
records are committed as they are made. Safe commands outside the list are denied when they name a protected path (`cp` out of a release, `sed -n`,
`python -c` reading a payload): use an allowed command (`cat`, `jq`, `grep`) or the Read and Write tools. The
OS-level boundary is Claude Code's sandbox, in WSL2, before a real customer project (TD-76).
"""
from __future__ import annotations

import fnmatch
import posixpath
import re
import shlex

_SEPARATORS = {";", "&&", "||", "|", "&", "\n", "(", ")", ";;", "|&"}
_OUT_REDIRECTS = {">", ">>", ">|", "&>", "&>>", ">&", "<>"}
_IN_REDIRECTS = {"<", "<<", "<<<", "<<-"}
_READ_ONLY = {"cat", "ls", "grep", "egrep", "fgrep", "rg", "head", "tail", "wc", "diff", "cmp", "jq", "stat", "file",
              "md5sum", "sha256sum", "basename", "dirname", "realpath", "test", "[", "echo", "printf", "true"}
# inline code allowed on .pls/exports/ reads one field: json and a one-argument open(), nothing else
_WRITES_OR_RUNS = re.compile(r"write|unlink|remove|rmtree|rename|replace\(|chdir|system|subprocess|popen|exec|link|"
                             r"truncate|mode\s*=|\.\.|\bos\b|\bio\b|shutil|pathlib|\bimport\s+(?!json\b)\w|\bfrom\s+\w|"
                             r"""open\([^)]*,""", re.IGNORECASE)
_FIND_ACTIONS = {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"}
_GIT_READ = {"add", "commit", "log", "diff", "show", "status", "blame", "ls-files", "grep", "rev-parse"}
_GIT_VALUE_OPTS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
_RUNNERS = {"bash", "sh", "zsh", "dash", "ksh", "python", "python3", "py", "node", "perl", "ruby", "pwsh", "powershell"}
_AGENT_FILES = ("diff-report.md", "approvals.md", "g3-verification.md")
_WORD = re.compile(r"[^\s'\"<>|;&()`$=,{}]+")
_SUBST = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
_HEREDOC = re.compile(r"<<(-?)[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")


def _drive(p: str) -> str:
    """C:/x and /c/x are the same folder in Git Bash."""
    m = re.match(r"^([A-Za-z]):(/.*)?$", p)
    return f"/{m.group(1).lower()}{m.group(2) or ''}" if m else p


def _glob(s: str) -> bool:
    return any(c in s for c in "*?[")


def _comps(word: str) -> list[str]:
    w = word.strip("\"'").lstrip("@").replace("\\", "/")
    w = re.sub(r"^[A-Za-z]:", "", w)
    w = posixpath.normpath(w) if w else w           # .pls/exports/../connections.json is .pls/connections.json
    # Windows drops a trailing dot or space of a name and reads `name:stream` as the file `name`
    cs = [c.split(":", 1)[0].rstrip(". ") or c for c in w.split("/")]
    return [c for c in cs if c not in ("", ".")]


_SHORT = re.compile(r"^([^~.]{1,6})~\d+(?:\.([^.]{0,3}))?$")


def _short_name(c: str, name: str) -> bool:
    """A Windows 8.3 alias (`PLS~1`, `SETTIN~1.JSO`) that may stand for `name` — read as a match, which fails safe."""
    m = _SHORT.match(c)
    if not m:
        return False
    stem, _, ext = name.lstrip(".").rpartition(".") if "." in name.lstrip(".") else (name.lstrip("."), "", "")
    stem = stem.replace(".", "")
    return stem.upper().startswith(m.group(1).upper()) and (not m.group(2) or ext.upper().startswith(m.group(2).upper()))


_ROOT = {"name": ""}                                 # the project folder's name, set by shell_problem


def _matches(c: str, name: str, first: bool) -> bool:
    if _short_name(c, name):
        return True
    if not _glob(c):
        return c.casefold() == name
    if name.startswith(".") and not c.startswith("."):
        return False                                 # bash: a leading dot is matched only by a leading dot
    pattern = re.sub(r"\[\^", "[!", c.casefold())    # bash takes [^x] as [!x]
    return (first or name.startswith(".")) and fnmatch.fnmatch(name, pattern)


def _at_root(cs: list[str], i: int) -> bool:
    """Component i is directly in the project folder: first of a relative path, or after the project's own name."""
    if i == 0:
        return True
    prev = cs[i - 1].casefold()
    # after `..`, `~+` or $PWD the folder may be the project itself: read it so, which fails safe
    return prev in ("$claude_project_dir", "${claude_project_dir}", "..", "~+", "~-", "$pwd", "${pwd}") or \
        (bool(_ROOT["name"]) and prev == _ROOT["name"].casefold())


def _path_protected(word: str) -> bool:
    cs = _comps(word)
    for i, c in enumerate(cs):
        first, rest = _at_root(cs, i), cs[i + 1:]
        if _matches(c, "releases", first) and len(rest) == 2 and not _glob(rest[0]) \
                and rest[1].casefold() in _AGENT_FILES:
            return False
        if any(_matches(c, n, first) for n in ("gates", "releases", ".pls")):
            return True
        if _matches(c, "pls.py", first) and not rest:
            return True
        if _matches(c, "design", first) and not rest:
            return True                              # design itself holds refs-literal.json (rm -r, mv, checkout of it)
        if _matches(c, "design", first) and len(rest) == 1 and _matches(rest[0], "refs-literal.json", True):
            return True                              # refs decisions, written only by pls refs --keep / --ref
        if _matches(c, "ops", first) and (not rest or _matches(rest[0], "log", True)):
            return True                              # ops itself holds the run log; ops/* matches ops/log
        if _matches(c, ".claude", first) and not rest:
            return True                              # .claude itself holds the hooks' settings
        if _matches(c, ".claude", first) and rest and any(_matches(rest[0], n, True)
                                                         for n in ("settings.json", "settings.local.json")):
            return True
    return False


def _protected(token: str) -> bool:
    """The token names a record, the hooks' settings or the launcher anywhere in it (agent's release files excepted)."""
    return _path_protected(token) or any(_path_protected(w) for w in _WORD.findall(token))


def _near(word: str) -> bool:
    """A folder in or under one that holds protected paths (`ops/adopt`, `.claude/skills`): `..` from it reaches them,
    so a shell there counts as inside (fails safe)."""
    cs = _comps(word)
    return bool(cs) and any(_matches(cs[0], n, True) for n in ("gates", "releases", "ops", ".claude", ".pls", "design"))


def _key_path(word: str, pls: bool = False) -> bool:
    """The word names .pls or a path in it other than .pls/exports/ (and, for pls itself, .pls/packages/)."""
    cs = _comps(word)
    for i, c in enumerate(cs):
        if _matches(c, ".pls", i == 0):
            rest = cs[i + 1:]
            open_ = ("exports", "packages") if pls else ("exports",)
            return not (rest and not _glob(rest[0]) and rest[0].casefold() in open_)
    return False


def _exports_only(tokens: list[str]) -> bool:
    words = [w for t in tokens for w in [t] + _WORD.findall(t) if _path_protected(w)]
    return bool(words) and all(_comps(w)[:2] and _comps(w)[0].casefold() == ".pls" and
                               len(_comps(w)) > 1 and _comps(w)[1].casefold() == "exports" for w in words)


def _name(word: str) -> str:
    n = word.strip("\"'").replace("\\", "/").rsplit("/", 1)[-1].lower()
    return n[:-4] if n.endswith(".exe") else n


def _runs_pls(name: str, args: list[str]) -> bool:
    if name in ("pls", "pls.py"):
        return True
    if not name.startswith(("python", "py")):
        return False
    i = 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] in ("-c", "-m", "-"):           # code from the line, a module, or stdin: not pls.py
            return False
        i += 2 if args[i] in ("-X", "-W") else 1
    return i < len(args) and _name(args[i]) == "pls.py"


def _clean(text: str) -> str:
    """The command as bash reads it for running: `#` comments removed, heredoc bodies dropped unless the heredoc feeds
    a shell or an interpreter. Quotes, backslashes and `$(…)` are followed; a heredoc without its end line stays."""
    out, i, n, stack = [], 0, len(text), ["u"]   # u: unquoted, p: in $( ), s / d / c: '…', "…", $'…'
    while i < n:
        ch, top = text[i], stack[-1]
        if top == "s":
            if ch == "'":
                stack.pop()
            out.append(ch)
            i += 1
            continue
        if top == "c":                               # ANSI-C quoting: backslash escapes, ' ends it
            if ch == "\\":
                out.append(text[i:i + 2])
                i += 2
                continue
            if ch == "'":
                stack.pop()
            out.append(ch)
            i += 1
            continue
        if top in ("u", "p") and text.startswith("$((", i):   # arithmetic: << is a shift, never a heredoc
            j = text.find("))", i)
            j = n if j < 0 else j + 2
            out.append(text[i:j])
            i = j
            continue
        if top in ("u", "p") and text.startswith("$'", i):
            stack.append("c")
            out.append("$'")
            i += 2
            continue
        if ch == "\\":
            if text[i + 1:i + 2] != "\n":             # a backslash-newline joins the lines: ga\<NL>tes is gates
                out.append(text[i:i + 2])
            i += 2
            continue
        if top == "d":
            if ch == '"':
                stack.pop()
            elif text.startswith("$(", i):
                stack.append("p")
                out.append("$(")
                i += 2
                continue
            out.append(ch)
            i += 1
            continue
        if ch == "'":
            stack.append("s")
        elif ch == '"':
            stack.append("d")
        elif text.startswith("$(", i):
            stack.append("p")
            out.append("$(")
            i += 2
            continue
        elif ch == ")" and top == "p":
            stack.pop()
        elif ch == "#" and (i == 0 or text[i - 1] in " \t\n;&|("):
            j = text.find("\n", i)
            i = n if j < 0 else j                   # the newline itself is kept
            continue
        elif text.startswith("<<", i) and not text.startswith("<<<", i) and (i == 0 or text[i - 1] != "<"):
            m = _HEREDOC.match(text, i)
            nl = text.find("\n", i)
            if m and nl >= 0:
                delim, dash = m.group(3), bool(m.group(1))
                end, k = None, nl + 1
                while k <= n:
                    e = text.find("\n", k)
                    line = text[k:e if e >= 0 else n]
                    if (line.lstrip("\t") if dash else line) == delim:
                        end = e if e >= 0 else n
                        break
                    if e < 0:
                        break
                    k = e + 1
                if end is not None:
                    start = max(text.rfind(c, 0, i) for c in "\n;&|(") + 1
                    words = text[start:i].split()
                    line_rest = text[m.end():nl]
                    out.append(text[i:m.end()])
                    # the body is data only when a known read-only program or git takes it and nothing passes it on
                    # (no pipe, no eval / source, no assignment prefix); anything else reads it as commands
                    whole_line = text[text.rfind("\n", 0, i) + 1:nl]       # eval "$(cat <<X …)" runs the body
                    data = bool(words) and (_name(words[0]) in _READ_ONLY or _name(words[0]) == "git") \
                        and "|" not in line_rest and not re.search(
                            r"(?:^|[\s;&|(\"'])(?:eval|source|\.|bash|sh|zsh|dash|ksh|python\d*(?:\.\d+)?|py|node|"
                            r"perl|ruby|pwsh|powershell)(?=$|[\s\"';)])", whole_line)
                    body = text[nl:end]
                    if data and not m.group(2) and ("$(" in body or "`" in body):
                        # an unquoted delimiter: bash expands $(…) and `…` in the body; they run as commands
                        subs = [x.group(1) or x.group(2) or "" for x in _SUBST.finditer(body)]
                        data = len(subs) == body.count("$(") + body.count("`") // 2
                        out.append(line_rest + "".join("\n" + s for s in subs) if data else text[m.end():end])
                    else:
                        out.append(line_rest if data else text[m.end():end])
                    i = end
                    continue
        out.append(ch)
        i += 1
    return "".join(out)


def _long(arg: str, *full: str) -> bool:
    """git accepts a unique prefix of a long option (`--har` is `--hard`): any prefix of 3+ letters counts, which fails
    safe when two options share it."""
    a = arg.split("=", 1)[0]
    return a.startswith("--") and len(a) >= 3 and any(f.startswith(a) for f in full)


def _destructive(name: str, args: list[str], root_name: str) -> str | None:
    if name == "git":
        i = 0
        while i < len(args) and args[i].startswith("-"):
            i += 2 if args[i] in _GIT_VALUE_OPTS else 1
        sub, rest = (args[i], args[i + 1:]) if i < len(args) else ("", [])
        if sub == "reset" and any(_long(a, "--hard", "--keep", "--merge") for a in rest):
            return "git reset that discards changes rolls back records"
        if any(a in ("-c", "--config-env") or a.startswith("--config-env=") for a in args[:i]):
            return "git -c / --config-env can make git run commands or write files: set it in a git config file"
        if sub == "clean" and not any(a in ("-n", "--dry-run") for a in rest):
            return "git clean deletes untracked files, records and keys among them (use -n to look)"
        if sub == "stash" and any(a in ("-u", "-a") or _long(a, "--all", "--include-untracked") for a in rest):
            return "git stash of untracked files removes records and keys"
        if sub == "rm" and any(a.strip("\"'") in (".", "./", ":/", "*", ":") for a in rest if not a.startswith("-")):
            return "git rm of the whole tree removes records"
        if sub in ("checkout", "restore", "switch") and (
                any(a in ("-f", "-s") or _long(a, "--force", "--discard-changes", "--source", "--overlay")
                    for a in rest)
                or any(a.strip("\"'") in (".", "./", ":/", "*") or "*" in a for a in rest if not a.startswith("-"))):
            return f"git {sub} of the whole tree or from another commit rolls back records"
    if name in ("rm", "rmdir", "mv") or (name == "find" and "-delete" in args):
        for a in args if name != "find" else args[:1]:
            p = _drive(a.strip("\"'").replace("\\", "/").rstrip("/"))
            if a.startswith("-"):
                continue
            ups = [c for c in p.split("/") if c]
            if p in (".", "..", "", "~+", "~-", "$PWD", "${PWD}", "$CLAUDE_PROJECT_DIR", "${CLAUDE_PROJECT_DIR}") \
                    or (ups and all(c == ".." for c in ups)) or \
                    (p.startswith("/") and root_name and ups and ups[-1].casefold() == root_name.casefold()) or \
                    (root_name and p.startswith("../") and p.split("/")[1].casefold() == root_name.casefold()) or \
                    (_ROOT.get("path") and p.casefold() in (_ROOT["path"].casefold(),
                                                            _ROOT["path"].rsplit("/", 1)[0].casefold())):
                return f"{name} of the project folder or above it"
    return None


def _fallback(text: str, root_name: str) -> str | None:
    """A line the lexer cannot split: deny when it names a protected path or holds a destructive command."""
    plain = re.sub(r"['\"\\]", "", text)             # bash joins ga''tes, g\ates into gates
    if any(_path_protected(w) or _key_path(w) for w in _WORD.findall(plain)):
        return "a command the hook cannot split names a protected path: rewrite it plainly (balanced quotes)"
    for part in re.split(r"[;\n&|]+", text):
        words = part.split()
        if words:
            why = _destructive(_name(words[0]), words[1:], root_name)
            if why:
                return why
    return None


_OPERATORS = re.compile(r";;|&&|\|\||\|&|&>>|&>|>>|>\||>&|<<<|<<-|<<|<>|[;&|()<>\n]")
_KEYS_MSG = ".pls/ holds keys and connections: agents never read or copy them (CLAUDE.md, Mandatory 1)"


def _split_operators(tokens: list[str]) -> list[str]:
    """shlex joins a run of operator characters (`;(`, `&&>`, `<(`): split it into bash's operators."""
    out = []
    for t in tokens:
        if t and all(c in "();<>|&\n" for c in t):
            out.extend(_OPERATORS.findall(t))
        else:
            out.append(t)
    return out


def shell_problem(cmd: str, root_name: str = "", _depth: int = 0, root_path: str = "",
                  start_inside: bool = False) -> str | None:
    """Why this Bash command must be refused, or None. `start_inside`: the command starts in a protected folder."""
    if _depth > 4:
        return None
    if _depth == 0:
        _ROOT["name"], _ROOT["path"] = root_name, _drive(root_path.replace("\\", "/").rstrip("/"))
    text = _clean(cmd)
    if any(_key_path(w, pls=True) for w in _WORD.findall(text.replace("@", " "))):
        return _KEYS_MSG
    for _ in range(5):                               # $(…) and `…` run as commands of their own, innermost first
        found = list(_SUBST.finditer(text))
        if not found:
            break
        for m in found:
            inner = shell_problem(m.group(1) or m.group(2) or "", root_name, _depth + 1)
            if inner:
                return inner
        # its output becomes words of the outer command: a substitution that names a protected path stands for one
        text = _SUBST.sub(lambda m: "gates/_substitution_" if _protected(m.group(1) or m.group(2) or "")
                          else "_substitution_", text)
    if ("$(" in text or "`" in text) and any(_path_protected(w) for w in _WORD.findall(re.sub(r"['\"\\]", "", text))):
        return "a command substitution the hook cannot read (parentheses inside) next to a protected path: rewrite it plainly"
    try:
        lex = shlex.shlex(text, posix=True, punctuation_chars="();<>|&\n")
        lex.whitespace = " \t\r"
        lex.whitespace_split = True
        lex.commenters = ""
        tokens = _split_operators(list(lex))
    except ValueError:
        return _fallback(text, root_name)
    segments, cur = [], []
    for t in tokens:
        if t in _SEPARATORS:
            segments.append(cur)
            cur = []
        else:
            cur.append(t)
    segments.append(cur)
    inside = start_inside                            # the Bash tool keeps the folder of the last `cd` between calls
    line_named = any(_protected(t) for t in tokens if t not in _SEPARATORS)
    for seg in segments:
        why, inside = _segment(seg, inside, root_name, line_named)
        if why:
            return why
    return None


def _segment(seg: list[str], inside: bool, root_name: str, line_named: bool) -> tuple[str | None, bool]:
    """One simple command: the reason to refuse it (or None), and whether the line is now inside a protected folder."""
    words, targets, skip = [], [], None
    for t in seg:
        if skip is not None:
            if skip:
                targets.append(t)
            skip = None
        elif t in _OUT_REDIRECTS:
            skip = True
        elif t in _IN_REDIRECTS:
            skip = False
        else:
            words.append(t)
    for t in targets:
        bare = t.strip("\"'")
        if bare.isdigit():
            continue
        if _protected(t) or (inside and not bare.startswith(("/", "~"))):
            return f"redirection into {bare}" + ("" if _protected(t) else " inside a protected folder"), inside
    if not words:
        return None, inside
    name, args = _name(words[0]), words[1:]
    runs_pls = _runs_pls(name, args)
    # the lexed words, quotes and backslashes already taken away by bash's rules (.p''ls, .\pls are .pls)
    if any(_key_path(w, pls=runs_pls) or any(_key_path(x, pls=runs_pls) for x in _WORD.findall(w))
           for w in seg if w not in _OUT_REDIRECTS and w not in _IN_REDIRECTS):
        return _KEYS_MSG, inside
    why = _destructive(name, args, root_name)
    if why:
        return why, inside
    if name in ("cd", "pushd", "popd"):
        target = next((a for a in args if not a.startswith("-")), "").strip("\"'")
        if any(_matches(c, ".pls", True) for c in _comps(target)):
            return "cd into .pls/: keys sit next to the exports; read an export by its path instead", inside
        if _protected(target) or _near(target):
            return None, True
        # a relative cd from inside a protected folder stays inside (fails safe); home, absolute or none leaves it
        return None, inside and bool(target) and not target.startswith(("/", "~", "-")) \
            and not re.match(r"^[A-Za-z]:", target)
    if name in ("xargs", "parallel", "bash", "sh", "zsh", "dash", "ksh", "while", "until", "read", "mapfile",
                "readarray") and line_named \
            and not any(a == "-c" for a in args) and (name not in ("while", "until") or "read" in args):
        return f"{name} reading names from a line that names a protected path", inside
    named = inside or any(_protected(t) for t in seg)
    if not named:
        return None, inside
    if any(("$(" in t or "`" in t) and _protected(t) for t in seg):
        return "a command substitution next to a protected path: run the commands one by one", inside
    if _runs_pls(name, args):
        return None, inside
    if name == "git":
        i = 0
        while i < len(args) and args[i].startswith("-"):
            i += 2 if args[i] in _GIT_VALUE_OPTS else 1
        sub, rest = (args[i], args[i + 1:]) if i < len(args) else ("", [])
        if any(a.startswith("--output") or a in ("-O", "--ext-diff") or a.startswith(("--open-files-in-pager", "-O"))
               for a in rest):
            return f"git {sub} with an option that writes a file or runs a program, next to a protected path", inside
        branch_only = sub == "checkout" and any(a in ("-b", "-B") for a in rest) and "--" not in rest \
            and len([a for a in rest if not a.startswith("-")]) == 1        # a new branch here, no start point
        unstage = (sub == "restore" and "--staged" in rest and "--worktree" not in rest and "-W" not in rest) or \
            (sub == "reset" and not any(_long(a, "--hard", "--keep", "--merge") for a in rest))   # index only
        if sub in _GIT_READ or branch_only or unstage:
            return None, inside
        return (f"git {sub or '(no command)'} on a protected path: only add, commit, log, diff, show, status, blame, "
                "ls-files, grep, rev-parse and checkout -b run there"), inside
    if name == "rg" and any(a.startswith(("--pre", "--search-zip")) or a == "-z" for a in args):
        return "rg --pre / -z runs a program on each file, next to a protected path", inside
    if name in _READ_ONLY or (name == "find" and not any(a in _FIND_ACTIONS for a in args)):
        return None, inside
    if name == "mkdir" and not inside and all(
            a.startswith("-") or (_comps(a)[:1] == ["releases"] and len(_comps(a)) <= 2
                                  and not any(_glob(c) for c in _comps(a))) for a in args):
        return None, inside
    code = next((args[k + 1] for k, a in enumerate(args) if a == "-c" and k + 1 < len(args)), "")
    if name.startswith(("python", "py")) and code and not inside and _exports_only(seg) \
            and not _WRITES_OR_RUNS.search(code):
        return None, inside                          # reading a field of a site export
    shown = next((t for t in seg if _protected(t)), "a protected folder")
    return (f"{name} names {shown}: on records, the hooks and pls.py only read-only commands run (cat, ls, grep, head, "
            "jq, diff, git add / commit / log …); writes go through pls or the Write tool"), inside
