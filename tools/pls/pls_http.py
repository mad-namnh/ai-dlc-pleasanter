"""HTTP transport for pls (ADR-0008): talk to a Pleasanter environment directly with API keys.

Same files and semantics as the browser runner (browser/pls-runner.js), so a release planned by
`pls release-plan` can be applied either way. Stdlib only.

Connection settings live on the operator's machine, never in git:
  .pls/connections.json   (or the file named by $PLS_CONNECTIONS)
  {
    "dev": {"url": "https://pleasanter-dev.example.jp",
            "keys": {"admin": "env:PLS_DEV_ADMIN_KEY", "staff": "env:PLS_DEV_STAFF_KEY"},
            "default_key": "admin",
            "allow_write": true}
  }
Key references: "env:NAME" (environment variable) or "file:PATH" (file containing only the key,
relative to the connections file, or absolute). A key file must lie inside the project's .pls/ or the
machine-profile folder (ADR-0021 option B), also when $PLS_CONNECTIONS names a connection file elsewhere. Literal keys are refused, so a key never sits in a
JSON file that could be copied around by mistake.

Write guard (CLAUDE.md rule 1, ADR-0003): writes need environments.json role "dev" or "stg" AND
allow_write true in the local connection. role "prod" is never written to by this tool.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import urllib.error
import urllib.request
from datetime import date as _date, timedelta as _timedelta
from pathlib import Path
from typing import Any, Callable

WRITABLE_ROLES = {"dev", "stg"}


class TransportError(Exception):
    pass


class UncertainOutcome(TransportError):
    """The request was sent but no complete answer came back: the server may or may not have written."""


# ---------------------------------------------------------------- connections

def connections_file(root: Path) -> Path:
    """`.pls/connections.json`, or the file named by PLS_CONNECTIONS (ADR-0021, ADR-0014 TB-9)."""
    p = os.environ.get("PLS_CONNECTIONS")
    return Path(p) if p else root / ".pls" / "connections.json"


def load_connection(root: Path, env: str) -> dict:
    f = connections_file(root)
    if not f.exists():
        raise TransportError(f"{f} not found — copy connections.example.json to .pls/connections.json and fill in the URL "
                             "(keys go in environment variables, see docs/setup.md in ai-dlc-pleasanter)")
    try:
        allc = json.loads(f.read_text(encoding="utf-8-sig"))   # Windows PowerShell 5 writes a BOM
    except (OSError, UnicodeDecodeError, ValueError) as ex:
        raise TransportError(f"{f} is not readable JSON (UTF-8): {ex}")
    if not isinstance(allc, dict):
        raise TransportError(f"{f}: must be a JSON object of environment name → connection")
    c = allc.get(env)
    if not c:                                  # a sandbox env shares the connection of its base (ADR-0011)
        try:
            all_envs = json.loads((root / "environments.json").read_text(encoding="utf-8-sig"))["envs"]
        except (OSError, ValueError, KeyError, TypeError):
            all_envs = {}
        if not isinstance(all_envs, dict) or not all(isinstance(v, dict) for v in all_envs.values()):
            all_envs = {}
        me = all_envs.get(env) or {}
        alias = me.get("connection")
        if alias:
            if not (me.get("sandbox_of") == alias and me.get("role") == "dev" and (all_envs.get(alias) or {}).get("role") == "dev"):
                raise TransportError(f"environment '{env}': a connection alias is allowed only for a dev sandbox of a dev "
                                     f"environment (sandbox_of = connection, both role dev) — got connection {alias!r}")
            import pls_records_shared as RS                   # the base's role as reviewed, not only the file
            import pls_profile_records as PR
            try:
                local = (PR.latest(root, PR.ROLE, alias) or {}).get("value")   # and as recorded here
            except Exception:                                  # an unreadable record: no alias (fail closed)
                local = "unreadable"
            if local and local != "dev":
                raise TransportError(f"environment '{env}': its base {alias!r} is recorded with the role {local!r} — a "
                                     "connection alias is allowed only for a sandbox of a dev environment")
            reviewed = (RS.reviewed_roles(root) or {}).get(alias)
            if reviewed and reviewed != "dev":
                raise TransportError(f"environment '{env}': its base {alias!r} has the role {reviewed!r} on the reviewed "
                                     "main — a connection alias is allowed only for a sandbox of a dev environment")
            c = allc.get(alias)
    if c is not None and not isinstance(c, dict):
        raise TransportError(f"{f}: the entry for '{env}' must be an object (url, keys, allow_write)")
    if not c or not c.get("url"):
        raise TransportError(f"{f}: no url for environment '{env}'")
    keys = c.get("keys")
    if not isinstance(c["url"], str) or (keys is not None and (
            not isinstance(keys, dict) or not all(isinstance(v, str) for v in keys.values()))):
        raise TransportError(f"{f}: for '{env}', url must be text and keys an object of name → env:NAME or file:PATH")
    c = dict(c)
    c["_dir"] = str(f.parent)
    c["_pls_home"] = str(root / ".pls")             # the only project folder key files may live in (ADR-0021)
    return c


def profile_dir() -> Path:
    """Folder of the machine profiles written by `pls setup` and their key files (ADR-0021)."""
    return Path(os.environ.get("PLS_PROFILE_DIR") or Path.home() / ".pls" / "profiles")


def _inside(p: Path, home: Path) -> bool:
    try:
        p.relative_to(home)
        return True
    except ValueError:
        return False


def resolve_key(conn: dict, name: str | None) -> str:
    """Key value of `env:NAME` or `file:PATH` (relative to the connection file, or absolute) — read only from the
    project's .pls/ or the machine-profile folder (ADR-0021)."""
    name = name or conn.get("default_key") or "admin"
    ref = (conn.get("keys") or {}).get(name)
    if not ref:
        raise TransportError(f"no key '{name}' in the connection (keys: {sorted((conn.get('keys') or {}))})")
    if ref.startswith("env:"):
        v = os.environ.get(ref[4:], "")
        if not v:
            raise TransportError(f"key '{name}': environment variable {ref[4:]} is not set")
        return v.strip()
    if ref.startswith("file:"):
        # ADR-0021 option B, ADR-0014 TB-11: a key file lives in the project's .pls/ or the machine-profile folder only
        # — not in the folder of a connection file named by PLS_CONNECTIONS, which may be anywhere
        try:
            p = (Path(conn["_dir"]) / ref[5:]).resolve()
            homes = [Path(conn.get("_pls_home") or conn["_dir"]).resolve(), profile_dir().resolve()]
        except (OSError, ValueError) as ex:
            raise TransportError(f"key '{name}': {ref} is not a usable path ({type(ex).__name__})")
        if not any(_inside(p, h) for h in homes):
            raise TransportError(f"key '{name}': {ref} points outside the project's .pls/ ({homes[0]}) and the "
                                 f"machine-profile folder ({homes[1]}) — move the key file into one of them")
        if not p.is_file():
            raise TransportError(f"key '{name}': file {p} not found")
        try:
            return p.read_text(encoding="utf-8-sig").strip()
        except (OSError, ValueError) as ex:
            raise TransportError(f"key '{name}': file {p} cannot be read ({type(ex).__name__})")
    raise TransportError(f"key '{name}': use 'env:NAME' or 'file:PATH', not a literal key")


def assert_writable(env_conf: dict, conn: dict, env: str) -> None:
    role = env_conf.get("role")
    if role not in WRITABLE_ROLES or conn.get("allow_write") is not True:
        raise TransportError(f"REFUSED: writing to '{env}' needs environments.json role dev/stg (is {role!r}) and "
                             f"allow_write: true in the local connection (is {conn.get('allow_write')!r}). "
                             "Production is written only by the customer-side runner (ADR-0003).")


# ---------------------------------------------------------------- client

def conn_timeout(conn: dict) -> float:
    """Request timeout in seconds: `timeout` in the connection entry (slow on-prem servers, large exports), default 30."""
    t = conn.get("timeout", 30)
    if isinstance(t, bool) or not isinstance(t, (int, float)) or not 1 <= t <= 600:
        raise TransportError(f"connections.json: timeout must be a number of seconds between 1 and 600, got {t!r}")
    return float(t)


class Client:
    """Minimal Pleasanter API client. `opener` is injectable for tests."""

    def __init__(self, url: str, key: str, opener: Callable | None = None, timeout: float = 30):
        self.base = url.rstrip("/")
        self.key = key
        self.timeout = timeout
        self.opener = opener or urllib.request.urlopen

    def call(self, path: str, body: dict | None = None) -> tuple[int, Any, str]:
        data = json.dumps({"ApiVersion": 1.1, "ApiKey": self.key, **(body or {})}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data, method="POST",
                                     headers={"Content-Type": "application/json; charset=utf-8"})
        try:
            with self.opener(req, timeout=self.timeout) as r:
                status, text = r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            with e:  # an error response holds the connection open until it is closed
                try:
                    status, text = e.code, e.read().decode("utf-8", "replace")
                except (OSError, http.client.HTTPException) as ex:      # the request was sent and answered in part
                    raise UncertainOutcome(f"{path}: HTTP {e.code} from {self.base}, body unreadable ({type(ex).__name__}) — "
                                           "the server may have written")
        except urllib.error.URLError as e:     # urllib wraps errors raised while sending: the server got no request
            raise TransportError(f"cannot reach {self.base}: {e.reason}")
        except (OSError, http.client.HTTPException) as e:
            # Raised while waiting for / reading the response (read timeout, reset, bad status line): the request
            # was sent, so the server may have written. Callers must read back, never retry blindly.
            raise UncertainOutcome(f"{path}: no complete answer from {self.base} ({type(e).__name__}: {e}) — "
                                   "the server may have written")
        try:
            js = json.loads(text)
        except json.JSONDecodeError:
            js = None
        return status, js, text

    def export_site(self, site_id: int) -> dict:
        st, js, text = self.call(f"/api/items/{site_id}/getsite")
        if st != 200 or not js:
            raise TransportError(f"getsite {site_id}: HTTP {st} {text[:200]}")
        # Checked here, once: an AttributeError / KeyError further on would pass the callers that restore the sites
        # already written on a TransportError. The body is not shown: it may hold configuration.
        resp = js.get("Response") if isinstance(js, dict) else None
        if not isinstance(resp, dict) or not isinstance(resp.get("Data"), dict):
            raise TransportError(f"getsite {site_id}: HTTP 200, but the answer holds no site (Response.Data is not an object)")
        return js

    def apply(self, site_id: int, payload: dict, live_settings: dict | None = None) -> tuple[int, str]:
        """updatesite. live_settings: the site's SiteSettings as the caller has just read and checked them (apply_release
        passes its re-read, so no second read widens the TB-8 window); without them the site is read here."""
        for k in ("Title", "ReferenceType", "SiteSettings"):
            if k not in payload:
                raise TransportError(f"payload missing {k} (I2)")
        if live_settings is None:
            try:
                data = self.export_site(site_id)
            except UncertainOutcome as ex:                  # nothing was written: a read that timed out is not a write
                raise TransportError(f"site {site_id} could not be read before its write ({ex}); nothing sent")
            live_settings = ((data or {}).get("Response") or {}).get("Data", {}).get("SiteSettings")
            if not isinstance(live_settings, dict):
                raise TransportError(f"site {site_id}: getsite returned no SiteSettings; nothing sent (the mail settings "
                                     "kept out of git could not be carried)")
        payload = with_live_only(payload, live_settings)
        st, js, text = self.call(f"/api/items/{site_id}/updatesite", payload)
        return st, (js if isinstance(js, dict) else {}).get("Message", text[:200])

    def create_site(self, parent_id: int, payload: dict) -> tuple[int, int | None, str]:
        st, js, text = self.call(f"/api/items/{parent_id}/createsite", payload)
        return st, (js or {}).get("Id"), text[:200]

    def create_group(self, name: str, body: str, members: list[str]) -> tuple[int, int | None, str]:
        """POST /api/groups/create (tenant administrator; 1.5.2: `Id` of the answer is the new GroupId, and a
        duplicate name is NOT refused — the caller looks every match up first, KB api.md "Users and groups")."""
        st, js, text = self.call("/api/groups/create", {"GroupName": name, "Body": body, "GroupMembers": members})
        gid = (js or {}).get("Id") if isinstance(js, dict) else None
        return st, (gid if isinstance(gid, int) and not isinstance(gid, bool) and gid > 0 else None), text[:200]

    def create_user(self, login: str, name: str, password: str) -> tuple[int, int | None, str]:
        """POST /api/users/create (tenant administrator; 1.5.2: `Id` of the answer is the new UserId, a duplicate
        LoginId is refused — KB api.md "Users and groups"). The password is sent, never returned or logged."""
        st, js, text = self.call("/api/users/create", {"LoginId": login, "Name": name, "Password": password})
        uid = (js or {}).get("Id") if isinstance(js, dict) else None
        msg = (js or {}).get("Message", "") if isinstance(js, dict) else text[:200]
        return st, (uid if isinstance(uid, int) and not isinstance(uid, bool) and uid > 0 else None), str(msg)[:200]

    def delete_user(self, user_id: int) -> tuple[int, str]:
        """POST /api/users/{id}/delete (tenant administrator; 1.5.2: HTTP 200, the user is gone from the LoginId
        lookup and from its groups, its key answers 401 — KB api.md "Users and groups")."""
        st, js, text = self.call(f"/api/users/{user_id}/delete", {})
        return st, str((js or {}).get("Message", "") if isinstance(js, dict) else text[:200])[:200]

    def update_group(self, group_id: int, name: str, body: str, members: list[str]) -> tuple[int, str]:
        """POST /api/groups/{id}/update (tenant administrator; 1.5.2: `GroupMembers` replaces the whole member list,
        fields left out are kept — KB api.md "Users and groups"). Callers send the full list they read."""
        st, js, text = self.call(f"/api/groups/{group_id}/update",
                                 {"GroupName": name, "Body": body, "GroupMembers": members})
        return st, str((js or {}).get("Message", "") if isinstance(js, dict) else text[:200])[:200]

    def backup_records(self, site_id: int, page: int = 200) -> dict:
        """Every record the key can read. The server may return fewer rows a page than asked for, so the next page starts
        after the rows received; a read that ends below TotalCount raises — a partial backup never looks complete."""
        out: list = []
        offset, total = 0, None                      # total: the highest one any page reported (an empty page may say 0)
        while True:
            st, js, text = self.call(f"/api/items/{site_id}/get",
                                     {"Offset": offset, "PageSize": page, "View": {"ColumnSorterHash": {"ResultId": "asc"}}})
            if st != 200 or not js:
                raise TransportError(f"get {site_id} offset {offset}: HTTP {st}")
            data = js["Response"].get("Data") or []
            out += data
            total = max((t for t in (total, js["Response"].get("TotalCount")) if t is not None), default=None)
            if not data or (len(data) < page if total is None else len(out) >= total):
                break
            offset += len(data)
        if total is not None and len(out) < total:
            raise TransportError(f"get {site_id}: only {len(out)} of {total} record(s) could be read")
        return {"site_id": site_id, "count": len(out), "records": out}

    def bulk_upsert(self, site_id: int, keys: list, data: list) -> tuple[int, str]:
        st, js, text = self.call(f"/api/items/{site_id}/bulkupsert", {"Keys": keys, "Data": data})
        return st, (js or {}).get("Message", text[:200])


def migrate(client: Client, site_id: int, keys: list, data: list) -> dict:
    """One bulkupsert of a migration (D13), never retried. HTTP 200 → "migrated"; HTTP 4xx → "failed" (D18: a refused
    call changes no record); any other answer or none at all → "uncertain" (records may have changed: a person checks
    them against the backup before anything else runs)."""
    try:
        st, msg = client.bulk_upsert(site_id, keys, data)
    except UncertainOutcome as ex:
        return {"status": "uncertain", "message": str(ex)}
    except TransportError as ex:
        return {"status": "failed", "message": str(ex)}
    status = "migrated" if st == 200 else "failed" if 400 <= st < 500 else "uncertain"
    return {"status": status, "message": f"HTTP {st}: {msg}"}


# ---------------------------------------------------------------- release (runner applyRelease: same steps, no per-site guard)

# Settings that hold customer mail addresses never go to git (Nam, 2026-11-15; I7): updatesite replaces the whole
# SiteSettings, so each write carries the values the site holds right then, read just before it.
LIVE_ONLY_KEYS = ("AddressBook", "MailToDefault", "MailCcDefault", "MailBccDefault")


def with_live_only(payload: dict, live_settings: dict) -> dict:
    """A copy of payload whose SiteSettings carry the live LIVE_ONLY_KEYS values (absent live → absent)."""
    ss = {k: v for k, v in payload["SiteSettings"].items() if k not in LIVE_ONLY_KEYS}
    ss.update({k: live_settings[k] for k in LIVE_ONLY_KEYS if k in live_settings})
    return dict(payload, SiteSettings=ss)


def apply_release(client: Client, plan: dict, files: dict, guard=None) -> dict:
    """Preflight, then each site in order: check the write guard again (`guard`, a callable that raises TransportError
    when writing is no longer allowed), read the site again, write, restore every touched site on failure. The guard
    is also checked before a restore: once it no longer holds, nothing more is written — no site, no restore."""
    log: list[str] = []

    def guard_stop(site: str, why: str, written: list, at: str = "before") -> dict | None:
        # Role, allow_write and the G4 record are local files that can change while a long release runs.
        if guard is None:
            return None
        try:
            guard()
            return None
        except TransportError as ex:
            return {"status": "recovery-required" if written else "refused", "failed_site": site, "touched": written,
                    "failed_restores": list(written), "guard_stop": str(ex), "guard_at": at,
                    "log": log + [f"{site}: {why} — the write guard no longer holds ({ex})"
                                  + (f"; {', '.join(written)} already written and NOT restored (writes are no longer "
                                     "allowed): a person restores them or allows writing again, then exports every "
                                     "site and runs pls mark-applied" if written else "; nothing was written")]}
    for step in plan["steps"] + plan["rollback"]:
        if step["payload_file"] not in files:
            return {"status": "refused", "log": [f"missing {step['payload_file']}"]}
    for step in plan["steps"]:
        live = client.export_site(step["site_id"])["Response"]["Data"]
        if live.get("UpdatedTime") != step["expect_updated_time"]:
            return {"status": "refused", "log": log + [f"{step['site']}: UpdatedTime {live.get('UpdatedTime')} ≠ plan "
                                                      f"{step['expect_updated_time']} — re-plan"]}
        log.append(f"preflight {step['site']} ok")
    touched: list[str] = []
    for step in plan["steps"]:
        stop = guard_stop(step["site"], "not written", touched)
        if stop:
            return stop
        # updatesite has no conditional write, so the site is read again right before its own write: the preflight
        # above is as old as the writes of the sites before this one. A change by someone else found here is not
        # overwritten; the sites already written are restored. (A change in the moment between this read and the
        # write still cannot be seen — ADR-0014 TB-8.)
        live_now: dict | None = None
        try:
            live_now = client.export_site(step["site_id"])["Response"]["Data"]
            now = live_now.get("UpdatedTime")
            changed = None if now == step["expect_updated_time"] else f"UpdatedTime {now} ≠ plan {step['expect_updated_time']}"
        except TransportError as ex:
            changed = f"could not be read again before its write ({ex})"
        if changed:
            if touched:
                stop = guard_stop(step["site"], f"{changed}; no restore sent", touched)
                if stop:
                    return stop
            lines, failed = rollback(client, plan, files, touched)
            return {"status": "recovery-required" if failed else "rolled-back" if touched else "refused",
                    "failed_site": step["site"], "touched": touched, "failed_restores": failed,
                    "log": log + [f"{step['site']}: {changed} — changed by someone else since the preflight; not written"
                                  + (", the sites already written are restored" if touched else "") + " — re-plan"] + lines}
        touched.append(step["site"])          # a failed updatesite may still have changed the site → restore it too
        try:
            st, _ = client.apply(step["site_id"], files[step["payload_file"]],
                                   live_now.get("SiteSettings") if isinstance((live_now or {}).get("SiteSettings"), dict) else None)
        except UncertainOutcome as ex:
            # Do not restore blindly: the write may have landed or not, and a restore could hit the same timeout.
            # The person reads every touched site back and `pls mark-applied` records what is really there.
            return {"status": "uncertain", "failed_site": step["site"], "touched": touched,
                    "log": log + [f"apply {step['site']} ({step['site_id']}) → {ex}",
                                  "not restored: the outcome is unknown — read back with pls export, then pls mark-applied"]}
        except TransportError:
            st = 0
        log.append(f"apply {step['site']} ({step['site_id']}) → HTTP {st}")
        if st != 200:
            stop = guard_stop(step["site"], f"write answered HTTP {st}, no restore sent", touched, at="after")
            if stop:
                return stop
            lines, failed = rollback(client, plan, files, touched)
            # "rolled-back" only when every restore answered 200; the caller still reads the sites back
            return {"status": "recovery-required" if failed else "rolled-back", "failed_site": step["site"],
                    "touched": touched, "failed_restores": failed, "log": log + lines}
    return {"status": "applied-unverified", "touched": touched,
            "log": log + ["next: pls export each site, then pls mark-applied"]}


def rollback(client: Client, plan: dict, files: dict, sites: list | None = None) -> tuple[list[str], list[str]]:
    """Restore `sites` (all when None) in rollback order. Returns (log lines, sites whose restore did not answer 200)."""
    out, failed = [], []
    for step in plan["rollback"]:
        if sites is not None and step["site"] not in sites:
            continue
        try:                                            # one failing restore must not stop the others (S4)
            st, _ = client.apply(step["site_id"], files[step["payload_file"]])
        except TransportError as ex:
            st = f"error {ex}"
        out.append(f"restore {step['site']} ({step['site_id']}) → HTTP {st}")
        if st != 200:
            failed.append(step["site"])
    return out, failed


def bootstrap(client: Client, plan: dict, before: Callable[[str], None] | None = None,
              guard: Callable[[], None] | None = None) -> dict:
    """Create the planned sites in order. `guard()` runs before each createsite and stops the run when it raises
    (the write guard read again); `before(site)` runs just before the request is sent, so the caller can record which
    site is in flight: if the process dies there, the record still names the site that may exist."""
    created, log = {}, []
    st, js, _ = client.call(f"/api/items/{plan['parent_id']}/getsite")
    if st != 200 or not js or js["Response"]["Data"].get("ReferenceType") != "Sites":
        return {"status": "refused", "created": created, "log": [f"parent {plan['parent_id']} is not a reachable folder (HTTP {st})"]}
    for s in plan["steps"]:
        if s["op"] != "createsite" or s["parent_id"] != plan["parent_id"]:
            return {"status": "refused", "created": created, "log": log + [f"bad step {s.get('site')}"]}
        if guard:
            try:
                guard()
            except TransportError as ex:
                return {"status": "stopped", "created": created,
                        "log": log + [f"stopped before {s['site']}: the write guard refuses now — {ex} — the sites "
                                      "created so far are bound next; run bootstrap again once the guard allows it "
                                      "(it creates only the sites without an id)"]}
        if before:
            before(s["site"])
        try:
            st, sid, text = client.create_site(s["parent_id"], s["payload"])
        except UncertainOutcome as ex:
            # The site may exist now. Keep what was created (the caller binds it) and name the unknown one,
            # so a re-run never creates it a second time without a person checking first.
            return {"status": "uncertain", "created": created, "uncertain": s["site"],
                    "log": log + [f"createsite {s['site']} under {s['parent_id']} → {ex}"]}
        except TransportError as ex:
            st, sid, text = 0, None, str(ex)
        log.append(f"createsite {s['site']} under {s['parent_id']} → HTTP {st}" + (f" id {sid}" if sid else ""))
        if st != 200 or not sid:
            return {"status": "partial", "created": created, "log": log + [text, "stop: bind what was created, then decide"]}
        created[s["site"]] = sid
    return {"status": "created", "created": created, "log": log}


# ---------------------------------------------------------------- tests (same spec format as runner runTests)

_VAR = re.compile(r"^\$(\w+)(?:([+-])(\d+))?$")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _subst(v: Any, vars_: dict) -> Any:
    """`$name` → its value. `$name+N` / `$name-N` → the date N days from that variable, only when its value is a
    date (YYYY-MM-DD) — for probes and tests of relative date ranges (e.g. a view from today to today+90)."""
    if isinstance(v, str):
        m = _VAR.match(v)
        if not m or m.group(1) not in vars_:
            return v
        val = str(vars_[m.group(1)])
        if not m.group(2):
            return val
        if not _ISO_DATE.match(val):
            return v
        days = int(m.group(3)) * (1 if m.group(2) == "+" else -1)
        return (_date.fromisoformat(val) + _timedelta(days=days)).isoformat()
    if isinstance(v, list):
        return [_subst(x, vars_) for x in v]
    if isinstance(v, dict):
        return {k: _subst(x, vars_) for k, x in v.items()}
    return v


_SELECTOR = re.compile(r"^(\w+)\[(\w+)=([^\]]*)\]$")


def _get_path(o: Any, path: str, selectors: bool = False) -> Any:
    """Dotted path; with selectors (kb-verify) a part `List[Key=value]` picks the item of List whose Key is value. `pls
    test` specs address list items by position (test-spec.md), so they do not get selectors."""
    for k in path.split("."):
        if o is None:
            return None
        m = _SELECTOR.match(k) if selectors else None
        if m:
            lst = o.get(m.group(1)) if isinstance(o, dict) else None
            o = next((x for x in lst or [] if isinstance(x, dict) and str(x.get(m.group(2))) == m.group(3)), None)
        elif isinstance(o, list):
            o = o[int(k)] if k.isdigit() and int(k) < len(o) else None
        else:
            o = o.get(k) if isinstance(o, dict) else None
    return o


def _check(actual: Any, expected: Any) -> bool:
    if expected == "!empty":
        return actual not in (None, "") and not str(actual).startswith("1899-12-30")
    num = (int, float)
    if isinstance(actual, num) and isinstance(expected, num) and not isinstance(actual, bool) and not isinstance(expected, bool):
        return float(actual) == float(expected)   # Pleasanter sends 1.0; JSON.parse in the browser runner sees 1
    return json.dumps(actual, sort_keys=True, ensure_ascii=False) == json.dumps(expected, sort_keys=True, ensure_ascii=False)


def run_tests(clients: Callable[[str | None], Client], site_id: int, specs: list, env: str, confine: bool = False,
              site_ops: Callable[[dict, dict], tuple[bool, list[str]]] | None = None) -> dict:
    """clients(role) → Client using that role's key ("as" in a spec; None = default key).
    confine: a step on one record (get, exec, update, delete) may only name a record that a create of the same spec
    returned — kb-verify probes act on their own records only (ADR-0009, ADR-0026).
    site_ops(step, vars) runs a `settings` / `settings_partial` step and returns (ok, log lines): only kb-verify passes
    it, for the probe's own sites (ADR-0027); without it those ops are unknown."""
    out = []
    for spec in specs:
        c = clients(spec.get("as_key"))
        vars_ = dict(spec.get("vars") or {})
        created: set = set()                          # ids returned by this spec's creates (confine)
        log: list[str] = []
        status = "pass"
        try:
            # configuration (process ids) is read with the default key: the role under test may not see the site (TD-14d)
            site = clients(None).export_site(spec.get("run_on") or site_id)["Response"]["Data"]
            procs = {p["Name"]: p for p in site["SiteSettings"].get("Processes") or []}
            spec_client = c
            for st in spec["steps"]:
                op = st["op"]
                c = clients(st["as_key"]) if st.get("as_key") else spec_client   # step-level key: fixtures as 総務, checks as 社員
                rid = vars_.get(st["record"].lstrip("$")) if st.get("record") else None
                if confine and op in ("get", "exec", "update", "delete") and (rid is None or rid not in created):
                    raise TransportError(f"{op} {st.get('record')!r}: not a record this probe created — nothing sent")
                if op == "create":
                    target = st.get('site') or site_id
                    code, js, text = c.call(f"/api/items/{target}/create", _subst(st.get("data") or {}, vars_))
                    if st.get("expectHttp"):
                        ok = code == st["expectHttp"]
                        log.append(f"{'ok ' if ok else 'NG '} create refused → HTTP {code} (expected {st['expectHttp']})"
                                   + (f" {js.get('Message')}" if js and js.get("Message") else ""))
                        status = status if ok else "fail"
                        continue
                    # a refused create can still carry an Id — seen on 1.5.2.0 with the target site's own id (a server
                    # script refused it): only an HTTP 200 with an Id other than the site's is a new record
                    if code != 200 or not js or not js.get("Id") or str(js["Id"]) == str(target):
                        raise TransportError(f"create failed: HTTP {code}"
                                             + (f", Id {js['Id']} is the site's own id" if js and str(js.get("Id")) == str(target) else "")
                                             + f" {(js or {}).get('Message') or text[:200]}")
                    vars_[st["save"]] = js["Id"]
                    created.add(js["Id"])
                    log.append(f"create → {js['Id']}")
                elif op == "exec":
                    p = procs.get(st["process"])
                    if not p:
                        raise TransportError(f"process '{st['process']}' not found")
                    code, _, _ = c.call(f"/api/items/{rid}/update", {"ProcessId": p["Id"], **(st.get("data") or {})})
                    log.append(f"exec {st['process']}(Id {p['Id']}) → HTTP {code}")
                    if code != (st.get("expectHttp") or 200):
                        status = "fail"
                        log.append(f"expected HTTP {st.get('expectHttp') or 200}")
                elif op in ("update", "delete"):
                    code, _, _ = c.call(f"/api/items/{rid}/{op}", _subst(st.get("data") or {}, vars_) if op == "update" else None)
                    log.append(f"{op} {rid} → HTTP {code}")
                    if code != (st.get("expectHttp") or 200):
                        status = "fail"
                        log.append(f"expected HTTP {st.get('expectHttp') or 200}")
                elif op == "get":
                    code, js, _ = c.call(f"/api/items/{rid}/get")
                    if st.get("expectHttp"):
                        ok = code == st["expectHttp"]
                        log.append(f"{'ok ' if ok else 'NG '} get {rid} → HTTP {code} (expected {st['expectHttp']})")
                        status = status if ok else "fail"
                        continue
                    if code != 200 or not js:
                        raise TransportError(f"get {rid}: HTTP {code}")
                    data = (js.get("Response") or {}).get("Data") or []
                    if not data:                        # HTTP 200 without the record: the key cannot read it, or it is gone
                        raise TransportError(f"get {rid}: HTTP 200 but no record returned")
                    rec = data[0]
                    for path, exp in st["expect"].items():
                        act, exp = _get_path(rec, path), _subst(exp, vars_)
                        ok = _check(act, exp)
                        log.append(f"{'ok ' if ok else 'NG '} {path} = {json.dumps(act, ensure_ascii=False)} (expected {json.dumps(exp, ensure_ascii=False)})")
                        status = status if ok else "fail"
                elif op == "list":
                    code, js, _ = c.call(f"/api/items/{st.get('site') or site_id}/get", {"View": st.get("view") or {}})
                    if st.get("expectHttp"):
                        ok = code == st["expectHttp"]
                        log.append(f"{'ok ' if ok else 'NG '} list → HTTP {code} (expected {st['expectHttp']})")
                        status = status if ok else "fail"
                        continue
                    ids = {str(x.get("IssueId") or x.get("ResultId")) for x in ((js or {}).get("Response") or {}).get("Data") or []}
                    for want, items in ((True, st.get("contains") or []), (False, st.get("excludes") or [])):
                        for v in items:
                            i = str(_subst(v, vars_))
                            ok = (i in ids) == want
                            log.append(f"{'ok ' if ok else 'NG '} {i} {'in' if want else 'not in'} view")
                            status = status if ok else "fail"
                elif op == "siteConfig":
                    for path, exp in st["expect"].items():
                        if site_ops is not None:                  # kb-verify only: $admin_uid / $group_x (ADR-0027)
                            sub = _subst(exp, vars_)
                            exp = int(sub) if sub != exp and isinstance(sub, str) and sub.isdigit() else sub
                        if path.split(".")[0].split("[")[0] in LIVE_ONLY_KEYS:
                            raise TransportError(f"siteConfig {path}: customer mail addresses are not checked by tests "
                                                 "(results are committed; ADR-0010)")
                        act = _get_path(site["SiteSettings"], path, selectors=site_ops is not None)
                        ok = (exp.get("contains") in str(act)) if isinstance(exp, dict) and "contains" in exp else _check(act, exp)
                        log.append(f"{'ok ' if ok else 'NG '} SiteSettings.{path} = {json.dumps(act, ensure_ascii=False)} (expected {json.dumps(exp, ensure_ascii=False)})")
                        status = status if ok else "fail"
                elif op in ("settings", "settings_partial") and site_ops is not None:
                    ok, lines = site_ops(st, vars_)
                    log += lines
                    status = status if ok else "fail"
                    site = clients(None).export_site(spec.get("run_on") or site_id)["Response"]["Data"]
                    procs = {p["Name"]: p for p in site["SiteSettings"].get("Processes") or []}   # a step may change them
                elif op == "editPage":
                    # Rendering needs a browser session of that user; an API key cannot open the edit screen.
                    log.append(f"skip editPage '{st.get('button')}' — needs a browser session (pls-runner.js); "
                               "covered by the API refusal and the process access control (D20)")
                    if status == "pass":
                        status = "pass-api-only"
                else:
                    raise TransportError(f"unknown op {op}")
        except TransportError as ex:
            status = "error"
            log.append(str(ex))
        out.append({"id": spec["id"], "reqs": spec.get("reqs"), "title": spec.get("title"),
                    "as": spec.get("as_key") or "default", "status": status, "log": log})
    return {"env": env, "site_id": site_id, "transport": "http", "tests": out}
