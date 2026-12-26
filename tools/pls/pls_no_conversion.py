"""The `no_conversion` migration folder (ADR-0004): a data-impacting release on sites that hold records, where the
approved design converts no value (e.g. a removed column whose values stay hidden in the slot, KB D12).

    {"site": "loans", "no_conversion": {"design": "DES-002", "reason": "…"}, "data": []}

Nothing is sent. Two things stand in for the conversion, its dry run and its rollback data:
- the decision: the DES named here is data-impacting, names the site and holds a standing G2 approval of its present
  content by an approver of the profile. Who decided is read from that gate record, never from this file. pls does not
  read the prose of the DES: that it converts no value is this file's claim, shown with its reason before the person
  confirms and kept in plan.json;
- the backup: a file under backup/ (`pls backup`) must equal, record by record, what the site returns now. `migrate`
  checks it and `apply` checks it again right before the first write. API updates create no record versions (D14), so
  the backup is the only way back.
The records compared are those the operator's key can read (KB D36, TD-53). Messages name record ids and fields, never
values (I7). Not for production: these checks run only through `pls migrate` / `pls apply`.
"""
from __future__ import annotations

import json
from pathlib import Path

import pls_des_agreement as DA
import pls_gate as GT

KEY = "no_conversion"


def declared(m) -> bool:
    """The file asks for this kind, well formed or not: a malformed one is refused, never read as another kind."""
    return isinstance(m, dict) and KEY in m


def problems(root: Path, mig: str, m: dict) -> list[str]:
    """Why this declaration does not stand; [] when it does."""
    out = []
    d, site = m.get(KEY), m.get("site")
    if not isinstance(site, str) or not site:
        out.append(f"{mig}/migration.json: 'site' (logical site name) is missing or not a name")
    if m.get("data") != []:
        out.append(f"{mig}/migration.json: {KEY} sends nothing — \"data\" must be []")
    mixed = sorted(set(m) - {"site", KEY, "data"})
    if mixed:
        out.append(f"{mig}/migration.json: {KEY} cannot be combined with {', '.join(mixed)}")
    if not isinstance(d, dict) or not all(isinstance(d.get(k), str) and d[k].strip() for k in ("design", "reason")):
        return out + [f"{mig}/migration.json: {KEY} needs \"design\" (the approved DES) and \"reason\" (why no value is converted)"]
    if out:
        return out
    try:
        found, _, issues = DA.designs(root, [d["design"]])
    except GT.GateError as ex:
        return [f"{mig}: {ex}"]
    if issues:
        return [f"{mig}: {x['item']}: {x['msg']}" for x in issues]
    try:                                             # as GT.require: a record by anyone else does not count
        approver(root, m)
    except GT.GateError as ex:
        return [f"{mig}: the G2 approval of {d['design']} does not count: {ex}"]
    fm = found[d["design"]]
    if fm.get("classification") != "data-impacting":
        out.append(f"{mig}: {d['design']} is not classified data-impacting — it did not decide about stored values")
    if site not in {str(x.get("site")) for x in DA._items(fm, "elements")}:
        out.append(f"{mig}: {d['design']} has no element for site {site!r}")
    return out


def approver(root: Path, m: dict) -> str:
    """Who approved the design at G2, judged by the profile in force then; GateError when they may not."""
    g = GT.latest(root, "G2", item=m[KEY]["design"])
    return GT._approver_for(root, g["approver"], "G2", at=g["_t"])


def plan_problems(root: Path, folders: list[tuple[str, dict]], impacted: set, role: str | None) -> list[str]:
    """Checks that need the release: `folders` is every migration folder with its migration.json. Only the kind of
    this module is judged, except that a release using it must cover every data-impacting site with some folder:
    otherwise one easy declaration would stand for sites nobody decided about."""
    out = []
    mine = [(mig, m) for mig, m in folders if declared(m)]
    for mig, m in mine:
        if role == "prod":
            out.append(f"{mig}: a {KEY} migration is not allowed for production (its checks run only through pls migrate / "
                       "apply) — prepare a full migration with keys, data and rollback")
        elif m.get("site") not in impacted:
            out.append(f"{mig}: {KEY} names site {m.get('site')!r}, which has no data-impacting change in this release")
    if mine:
        covered = {m.get("site") for _, m in folders if isinstance(m, dict) and isinstance(m.get("site"), str)}
        out += [f"data-impacting site {s!r} has no migration folder — a release with a {KEY} folder needs one per "
                "data-impacting site" for s in sorted(impacted - covered)]
    return out


def _by_id(records) -> dict | None:
    """{record id: record}; None when the list cannot be compared (no id, or an id twice: an incomplete read)."""
    out = {}
    for x in records if isinstance(records, list) else [None]:
        rid = (x.get("ResultId") or x.get("IssueId")) if isinstance(x, dict) else None
        if rid is None or rid in out:
            return None
        out[rid] = x
    return out


def _difference(live: dict, kept: dict) -> str | None:
    def ids(s):
        s = sorted(s)
        return ", ".join(map(str, s[:5])) + (f" … ({len(s)})" if len(s) > 5 else "")
    parts = []
    if live.keys() - kept.keys():
        parts.append(f"not in the backup: {ids(live.keys() - kept.keys())}")
    if kept.keys() - live.keys():
        parts.append(f"only in the backup: {ids(kept.keys() - live.keys())}")
    changed = {i for i in live.keys() & kept.keys() if live[i] != kept[i]}
    if changed:
        fields = sorted({k for i in changed for k in live[i].keys() | kept[i].keys() if live[i].get(k) != kept[i].get(k)})
        parts.append(f"changed: {ids(changed)} in {', '.join(fields[:8])}{' …' if len(fields) > 8 else ''}")
    return "; ".join(parts) or None


def backup_problem(folder: Path, site_id: int, live: dict) -> tuple[str | None, str | None]:
    """(why no backup in the folder equals the live read, name of the backup that does)."""
    now = _by_id(live.get("records"))
    if now is None:
        return f"the records of site {site_id} could not be read completely (an id is missing or came twice)", None
    why = f"backup/ holds no pls backup of site {site_id}"
    for p in sorted((folder / "backup").glob("*.json"), key=lambda p: (p.stat().st_mtime, p.name)):   # newest last
        try:
            b = json.loads(p.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue                                 # not a backup pls can read: it proves nothing
        if not isinstance(b, dict) or b.get("site_id") != site_id:
            continue
        kept = _by_id(b.get("records"))
        diff = "it cannot be compared (an id is missing or came twice)" if kept is None else _difference(now, kept)
        if diff is None:
            return None, p.name
        why = f"backup/{p.name} is not the site as it is now — {diff}"
    return why, None
