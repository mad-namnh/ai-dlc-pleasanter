"""Data migrations of a release over the guarded HTTP transport (ADR-0004, ADR-0008, ADR-0014 TB-7).

A data-impacting release carries migration folders (`release-plan --migration DIR`); any other release may carry one
for a data load (e.g. a first master load), checked and ordered the same way: `migration.json`, `backup/`,
`dry-run.md`. `pls migrate <release>` sends each folder's explicit `data` with one `bulkupsert` (D13) — after the
write guard, G4 on non-dev environments (the G4 digest covers the migration folders) and the mail / job checks —
and records every run in `plan.json` under `migrations_run` before the call is sent. ADR-0004 order is enforced:
`apply` refuses a release whose migrations have not all run. `--rollback` sends the folder's `rollback.data`, which
a person prepares from `backup/` and dry-runs on a copy; pls never builds a rollback from the backup itself (how a
record read back by `get` behaves when sent to `bulkupsert` is not verified on 1.5.x).
A folder whose migration.json says `"nothing_to_convert": true` with `"data": []` (a data-impacting setting change on
a site with no records yet) sends nothing: migrate reads the site live and records it as migrated only if the operator's key sees 0 records there,
and apply reads it again after the confirmation. Production (`pls package`) refuses such a folder.
A folder with `"no_conversion": {"design": …, "reason": …}` sends nothing either: the site holds records, and an approved
design converts none of their values (pls_no_conversion.py).
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pls_no_conversion as NC

RUN_KEY = "migrations_run"
UNKNOWN = ("migrating", "uncertain")


class MigrateError(Exception):
    pass


def dirs(plan: dict) -> list[str]:
    m = plan.get("migration")
    return [m] if isinstance(m, str) else [x for x in m if isinstance(x, str)] if isinstance(m, list) else []


def folder(r: Path, mig: str) -> Path:
    return Path(mig) if Path(mig).is_absolute() else r / mig


def load(r: Path, mig: str, rollback: bool) -> dict:
    """{dir, site, keys, data} of one migration folder; refuses anything pls would have to guess."""
    try:
        m = json.loads((folder(r, mig) / "migration.json").read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, ValueError) as ex:
        raise MigrateError(f"{mig}/migration.json is not readable JSON ({ex})")
    if not isinstance(m, dict) or not isinstance(m.get("site"), str):
        raise MigrateError(f"{mig}/migration.json: 'site' (logical site name) is missing")
    if NC.declared(m):
        if rollback:
            raise MigrateError(f"{mig}: a no_conversion migration sent no data — there is nothing to roll back")
        why = NC.problems(r, mig, m)
        if why:
            raise MigrateError("; ".join(why))
        return {"dir": mig, "site": m["site"], "keys": [], "data": [], NC.KEY: True, "design": m[NC.KEY]["design"],
                "reason": m[NC.KEY]["reason"].strip(), "approved_by": NC.approver(r, m)}
    if is_nothing_to_convert(m):
        # A data-impacting setting change on a site that holds no records (e.g. a renamed choice before go-live):
        # nothing is sent; pls migrate reads the site live and records the folder as migrated only when it is empty.
        if rollback:
            raise MigrateError(f"{mig}: a nothing-to-convert migration sent no data — there is nothing to roll back")
        return {"dir": mig, "site": m["site"], "keys": [], "data": [], "nothing_to_convert": True}
    keys = m.get("keys")
    if not isinstance(keys, list) or not keys or not all(isinstance(k, str) and k for k in keys):
        raise MigrateError(f"{mig}/migration.json: 'keys' must list the business identifier columns (D13)")
    if rollback:
        rb = m.get("rollback")
        data = rb.get("data") if isinstance(rb, dict) else None
        if not isinstance(data, list):
            raise MigrateError(f"{mig}/migration.json: 'rollback' is not explicit data ({{\"data\": [...]}}) — a person "
                               "prepares it from backup/ and dry-runs it on a copy; pls does not build it from the backup")
    else:
        data = m.get("data")
        if not isinstance(data, list):
            raise MigrateError(f"{mig}/migration.json has no explicit 'data' — write the result of the mapping (as checked "
                               "in dry-run.md) as data")
    if not data or not all(isinstance(x, dict) for x in data):
        raise MigrateError(f"{mig}: the data to send is empty or not a list of records")
    seen = set()
    for x in data:
        key = tuple(x.get(k) for k in keys)
        if any(v in (None, "") for v in key):
            raise MigrateError(f"{mig}: a record has no value for the keys {keys} — bulkupsert would create a new record")
        if key in seen:
            raise MigrateError(f"{mig}: key {dict(zip(keys, key))} appears twice — non-unique keys stop bulkupsert (D18)")
        seen.add(key)
    return {"dir": mig, "site": m["site"], "keys": keys, "data": data}


def is_nothing_to_convert(m: dict) -> bool:
    """migration.json declares `"nothing_to_convert": true` with `"data": []` — explicit, never inferred from empty data."""
    return isinstance(m, dict) and m.get("nothing_to_convert") is True and m.get("data") == []


def sent_nothing(run: dict | None) -> bool:
    """A forward run of a kind that only reads: it left no data to roll back."""
    return bool(run and (run.get("nothing_to_convert") or run.get(NC.KEY)))


def read_file(r: Path, mig: str) -> dict | None:
    """The folder's migration.json; None when it is missing (the folder checks report that). Read like `load` (UTF-8,
    BOM tolerated); a file that cannot be read raises MigrateError — a guard never guesses what it says."""
    p = folder(r, mig) / "migration.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as ex:
        raise MigrateError(f"{mig}/migration.json is not readable JSON ({ex})")


def read_nothing_to_convert(r: Path, mig: str) -> dict | None:
    """The folder's migration.json when it is a nothing-to-convert folder; None when it is another kind or missing
    — an unreadable file raises (`read_file`), it is never treated as "not nothing-to-convert"."""
    m = read_file(r, mig)
    return m if is_nothing_to_convert(m) else None


def target(e: dict, env: str, site: str) -> int:
    """Site id the migration may write: a site of this environment, never a shared one (ADR-0011)."""
    conf = e["sites"].get(site) or {}
    if not isinstance(conf.get("id"), int) or conf.get("shared_from") or (e.get("sandbox_of") and not conf.get("sandbox")):
        raise MigrateError(f"{site} is not a site this migration may write in {env} (no id, or a shared site)")
    return conf["id"]


def last(plan: dict, mig: str, direction: str) -> dict | None:
    runs = [x for x in plan.get(RUN_KEY) or [] if isinstance(x, dict) and x.get("dir") == mig and x.get("direction") == direction]
    return runs[-1] if runs else None


def state_problem(plan: dict, mig: str, rollback: bool) -> str | None:
    """Why this folder may not run now; None when it may."""
    fwd = last(plan, mig, "forward")
    if rollback:
        back = last(plan, mig, "rollback")
        if not fwd:
            return f"{mig} was never migrated — nothing to roll back"
        if back and back["status"] in UNKNOWN + ("migrated",):
            return f"{mig}: rollback already {back['status']} — a person checks the records against backup/"
        return None
    if plan.get("status") != "planned":
        return f"the release has status {plan.get('status')!r}: migrations run before apply (ADR-0004 order)"
    if fwd and fwd.get(NC.KEY):
        return None                                  # it only read: a new backup may be checked until apply
    if fwd and fwd["status"] == "migrated":
        return f"{mig} was already migrated at {fwd.get('finished_at')} — never sent twice"
    if fwd and fwd["status"] in UNKNOWN and fwd.get("nothing_to_convert"):
        return None                                  # a read-only emptiness check sent nothing: it may simply run again
    if fwd and fwd["status"] in UNKNOWN:
        return (f"{mig}: the last run ended {fwd['status']!r} — the records may have changed. A person compares them with "
                f"backup/; then roll back (pls migrate --rollback) or record the outcome before any re-run")
    return None


def pending(plan: dict) -> list[str]:
    """Migration folders of the release whose forward run has not ended "migrated" (apply refuses on these)."""
    return [m for m in dirs(plan) if (last(plan, m, "forward") or {}).get("status") != "migrated"]


def start(plan: dict, mig: str, direction: str, site: str, count: int) -> dict:
    entry = {"dir": mig, "direction": direction, "site": site, "records": count, "status": "migrating",
             "started_at": datetime.now().astimezone().isoformat(timespec="seconds")}
    plan.setdefault(RUN_KEY, []).append(entry)
    return entry


def finish(entry: dict, res: dict) -> None:
    entry.update(status=res["status"], message=res["message"],
                 finished_at=datetime.now().astimezone().isoformat(timespec="seconds"))
