#!/usr/bin/env python3
"""pls — minimal, deterministic toolchain for AI-DLC Pleasanter projects (architecture §7.1).

pls 0.7. File commands work offline. Transport to Pleasanter is the HTTP client (pls_http.py,
ADR-0008: export / apply / bootstrap / test / backup, writes only to role dev/stg with the local
allow_write opt-in, never prod - I3). The browser runner (browser/pls-runner.js) is the fallback.
Projects call it through their launcher `python pls.py` (created by `pls init`).

Project layout used (see docs/architecture.md §3.2; v0.1 uses JSON, stdlib only):
  environments.json     envs → role, site ids/titles per logical name, env values
  config/<site>/        unpacked desired state: site.json, meta.json, server-scripts/, permissions.json (opt-in, ADR-0006)
  design/slot-ledger.json, traceability.json, tests/results/*.json, releases/R-*/

Commands:
  unpack   <export.json> --env E --site S       export → config/S (IDs and env values → references)
  pack     --env E --site S [--out F]           config/S → updatesite payload for env E (mail address settings excepted)
  canon    --site S                             apply Pleasanter's save-time normalisation to config/S (D8)
  gate G1..G4 --approver N --quote Q            record a gate decision the person stated (I4); G3 also --env E and
                                                --item DES-… (the designs the release ships, compared with the build)
  profile set FIELD VALUE [--env E] --approver N --quote Q
                                                set Approvers / Operators / Origin / Role tests (CLAUDE.md), role (environments.json)
                                                or dev-writes on|off (standing permission for apply / bootstrap /
                                                migrate on a dev environment, ADR-0024) as the person stated it;
                                                recorded under gates/profile/ (I4)
  review as-is SITE --approver N --quote Q      the person reviewed design/as-is/SITE.md (clears L-LAD-01 via DES-000)
  hook install                                  add the project's Claude Code hooks to .claude/settings.json (pre / post / stop
                                                run from there; ADR-0029)
  check p1|p2|p3                                REQ / DES front matter and body complete (p1, p2); p3 = lint, scope and
                                                traceability config paths, and with --env E --des DES-… the build against
                                                those DES; exit 1 on findings (ADR-0029)
  lint                                          rule catalogue: the rules are listed in docs/architecture.md §7.2 (kept equal to the code by a test)
  diff     <export.json> --env E --site S       export (live) vs config (git HEAD), deterministic
  drift    <export.json> --env E --site S [--baseline P]
                                                live vs LAST APPLIED RELEASE (D11); exit 1 on drift; reports
                                                whether reverting the drift would be data-impacting
  classify <export.json> --env E --site S       config-only / data-impacting / permission-impacting
  slots    <export.json> --env E --site S       column-slot check: live target vs git vs slot ledger (A2); also run by plan
  coverage                                      requirements ↔ config ↔ passing tests
  plan     <export.json> --env E --site S --release R [--accept-drift DECISION] [--migration DIR]
                                                deploy plan with complete payload + rollback; refuses on drift
                                                and on column-slot collisions
  release-plan --env E --release R --export S=F [--export S2=F2 …] [--accept-drift DECISION] [--migration DIR]
                                                multi-site plan (A3): every per-site check, then order by dependency
                                                (${site:x} references, referenced sites first), snapshot + rollback per
                                                site, reverse-order rollback; nothing is written if any site fails
  bootstrap-plan --env E --release R            new sites (ADR-0007): createsite plan for managed sites without an id in E
  migrate <release> [--rollback] [--yes]        data migrations or data loads of a release over HTTP, before apply (ADR-0004)
  package <release>                             G4-approved release → dist/<R>-<env>.zip with manifest, CHECKLIST and verify.py (ADR-0003)
  bind --env E --release R --created S=ID …     record the ids returned by createsite in environments.json
  mark-applied <release> <export.json>          verify live == release payload, then record the release as applied
  mark-applied <release> --export S=F …         same for a multi-site plan (every site must match)
  jobs-verified <release> --by N --quote "…" [--approved-by G4]
                                                an operator (or G4 approver) deployed and checked the release's scheduled scripts (ADR-0012)
  init <dir> [--stage S --target T --approver N]  new project from templates/project + skills + launcher (run from anywhere)
  skills check | sync                           project skills vs .claude/framework.lock vs the framework
"""
from __future__ import annotations

import sys

if sys.version_info < (3, 10):       # before the other imports: an older Python fails on them with a SyntaxError
    sys.exit(f"pls needs Python 3.10 or newer (this is {sys.version.split()[0]}) — see docs/setup.md")

import argparse
import copy
import hashlib
import io
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))   # pls_http (ADR-0008)
import pls_side_effects as SE                               # noqa: E402 — mail and job safety (ADR-0010)
import pls_version as PV                                    # noqa: E402 — Pleasanter version label (ADR-0009)
import pls_scope as SC                                      # noqa: E402 — components proven to round-trip (ADR-0001)
import pls_site_lists as SL                                 # noqa: E402 — site ids in site lists
import pls_http as HTTP                                     # noqa: E402 — live-only keys of the transport (stdlib only)
import pls_adopt as AD                                      # noqa: E402 — adopting existing sites (BR4)
import pls_compare as CMP                                   # noqa: E402 — one site across environments (BR5)
import pls_scripts as SX                                    # noqa: E402 — script tooling (BR7)
import pls_merge as MG                                      # noqa: E402 — semantic merge of site.json (BR6)
import pls_kbverify as KV                                   # noqa: E402 — executable KB verification (BR8)
import pls_kbverify_guarded as KG                           # noqa: E402 — script and test-user probes (ADR-0025)
import pls_gate as GT                                       # noqa: E402 — gate decisions as records (I4)
import pls_person as PP                                     # noqa: E402 — the person's typed confirmation (I4)
import pls_phase_check as PC                                # noqa: E402 — phase outputs complete (ADR-0029 B)
import pls_des_agreement as DA                              # noqa: E402 — built change vs its DES (ADR-0029 B)
import pls_hooks as HK                                      # noqa: E402 — Claude Code hooks of a project (ADR-0029 C)
import pls_framework_pin as FP                              # noqa: E402 — the framework version a project pinned (ADR-0022)
import pls_profile_records as PR                            # noqa: E402 — profile records (I4)
import pls_as_is_review_records as AR                       # noqa: E402 — as-is review records (I4, I5)
import pls_no_conversion as NC                            # noqa: E402 — migration folder that converts no value (ADR-0004)
import pls_migrate as MI                                    # noqa: E402 — data migrations over HTTP (ADR-0004)
import pls_test_users as TU                                 # noqa: E402 — test users for role tests (ADR-0018/0019)
import pls_test_users_removal as TR                         # noqa: E402 — removing them again (TD-24)
import pls_package as PK                                    # noqa: E402 — release package for the customer (ADR-0003)
import pls_release_digest as RD                             # noqa: E402 — content a G4 approval covers
import pls_log as LG                                        # noqa: E402 — run log and step markers (ADR-0013)
import pls_usage as US                                      # noqa: E402 — LLM token usage per step (ADR-0013)
import pls_spec as SP                                       # noqa: E402 — as-is specification skeleton
import pls_status as ST                                     # noqa: E402 — where the project stands, next command
import pls_report as RP                                     # noqa: E402 — operator part of the release report
import pls_address_principals as AP                         # noqa: E402 — principals inside mail addresses
import pls_secret_fields as SF                              # noqa: E402 — credential fields of notifications (I7)
import pls_drift_watch as DW                                # noqa: E402 — scheduled drift check (team rollout A1)
import pls_drift_watch_schedule as DS                       # noqa: E402 — its job, notification, session start

SITE_VOLATILE = {"ApiKey", "SiteId", "ParentId", "InheritPermission", "TenantId", "Ver", "Creator", "Updator",
                 "CreatedTime", "UpdatedTime", "Timestamp", "ApiCountDate", "ApiCount", "LockedTime", "LockedUser",
                 "ApiVersion", "Comments", "Permissions", "ClassHash", "NumHash", "DateHash", "DescriptionHash",
                 "CheckHash", "AttachmentsHash", "Publish", "DisableCrossSearch"}
META_FIELDS = ["ReferenceType", "Body", "SiteName", "SiteGroupName"]
SCRIPT_KINDS = {"ServerScripts": ("server-scripts", ".js"), "Scripts": ("scripts", ".js"), "Styles": ("styles", ".css"),
                "Htmls": ("htmls", ".html")}
REF_RE = re.compile(r"\$\{(site|env|principal):([A-Za-z0-9_\-]+)\}")
SECRET_RES = {
    "anthropic-key": re.compile(r"sk-ant-[A-Za-z0-9_\-]{10,}"),
    "aws-access-key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "bearer-token": re.compile(r"(?i)bearer\s+[A-Za-z0-9\-\._~\+/]{20,}"),
    # one quoted literal right after the name (the blob is JSON-escaped: quotes may be \"): the value has no blank
    # and no escape such as \n, and closes with the same quote — so `'…access_token=' + encode(accessToken)` spanning
    # lines is not a secret (false alarm on a brownfield trial app, 2026-11-08). A value made of letters and `_` only that
    # itself names a credential (`PLEASANTER_API_KEY: 'pleasanterApiKey'`, a map from config keys to property names) is a
    # key name, not a key: skipped (false alarm on the tenant scripts of a taken-over app, 2026-12-08). A value with a
    # digit, or one that does not hold the word, is still flagged.
    "assigned-secret": re.compile(
        r"""(?i)(api[_-]?key|secret|password|token)\\?["']?\s*[:=]\s*\\?(["'])"""
        r"""(?![A-Za-z_]*(?:api[_-]?key|secret|password|token)[A-Za-z_]*\\?\2)[^"'\s\\]{12,}\\?\2"""),
}


def secrets_in(obj: Any) -> list[str]:
    """Names of the secret-like patterns (L-SEC-01) found in obj, read as its JSON text, and of the notification and
    reminder fields that hold a credential whatever it looks like (pls_secret_fields)."""
    blob = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    return [n for n, rx in SECRET_RES.items() if rx.search(blob)] + SF.secret_fields(obj)


def refuse_secrets(obj: Any, what: str, then: str) -> None:
    """L-SEC-01 as a refusal: commands that write configuration or payloads into the repository stop before writing,
    so a secret-like literal from a live export never lands in config/ or releases/ (I7, ADR-0005)."""
    found = secrets_in(obj)
    if found:
        hint = f". {SF.HINT}" if set(found) & SF.NAMES else ""
        raise Fail(f"{what}: secret-like values in the configuration ({', '.join(found)}) — nothing written. Secrets must "
                   f"not reach git (I7, ADR-0005): {then}{hint}")


# Output is UTF-8 on every console: a Windows console with cp932 cannot encode "—" and labels in other
# scripts, which made pls (and its tests) fail before printing (TD-12).
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


class Fail(Exception):
    pass


class BadFile(Fail, ValueError):
    """A project file that cannot be read or has the wrong shape. Also a ValueError, so the places that already
    turn a damaged file into their own refusal keep doing so."""


# ---------------------------------------------------------------- project / io

def root() -> Path:
    p = Path.cwd()
    for d in [p, *p.parents]:
        if (d / "environments.json").exists():
            return d
    raise Fail("environments.json not found (run inside a project repository)")


def rj(p: Path) -> Any:
    """Read a JSON file. A missing, unreadable, non-UTF-8 or non-JSON file is a refusal that names the file, never a
    traceback. A BOM is tolerated (files edited on Windows)."""
    try:
        return json.loads(Path(p).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise BadFile(f"{p}: file not found")
    except OSError as ex:
        raise BadFile(f"{p}: cannot be read ({ex.strerror or ex})")
    except UnicodeDecodeError:
        raise BadFile(f"{p}: not UTF-8 text — save it as UTF-8")
    except json.JSONDecodeError as ex:
        raise BadFile(f"{p}: not valid JSON (line {ex.lineno}, column {ex.colno}: {ex.msg})")


def wj(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def _shape(doc: Any, fields: dict) -> str | None:
    """First field of `doc` whose type is not the expected one (fields: name → (type, element type or None)).
    Only fields that are present are checked; which ones a command needs is that command's refusal."""
    if not isinstance(doc, dict):
        return "must be a JSON object"
    for name, (kind, element) in fields.items():
        v = doc.get(name)
        if v is None:
            continue
        if isinstance(v, bool) or not isinstance(v, kind):
            return f"{name} must be {_KIND[kind]}, not {type(v).__name__}"
        if element:
            items = v.items() if isinstance(v, dict) else enumerate(v)
            for k, x in items:
                if isinstance(x, bool) or not isinstance(x, element):
                    return f"{name}[{k!r}] must be {_KIND[element]}, not {type(x).__name__}"
    return None


_KIND = {dict: "an object", list: "a list", str: "text", int: "a number"}
_ENVIRONMENTS = {"envs": (dict, dict), "managed_sites": (list, str)}
_ENVIRONMENT = {"role": (str, None), "sites": (dict, dict), "principals": (dict, str), "values": (dict, None),
                "side_effects": (dict, None), "connection": (str, None), "sandbox_of": (str, None), "parent_id": (int, None)}
_RELEASE = {"env": (str, None), "release": (str, None), "status": (str, None), "sites": (list, str), "per_site": (dict, dict),
            "steps": (list, dict), "rollback": (list, dict), "created": (dict, None)}


def envs(r: Path) -> dict:
    """environments.json, with the shape every guard relies on (objects where objects are read)."""
    f = r / "environments.json"
    ev = rj(f)
    bad = _shape(ev, _ENVIRONMENTS)
    if not bad and not isinstance(ev.get("envs"), dict):
        bad = "envs must be an object"
    if not bad:
        for name, e in ev["envs"].items():
            bad = _shape(e, _ENVIRONMENT)
            if bad:
                bad = f"envs.{name} {bad}" if bad.startswith("must") else f"envs.{name}.{bad}"
                break
    if bad:
        raise BadFile(f"{f.name}: {bad}")
    return ev


def load_plan(p: Path) -> dict:
    """A release record (plan.json, bootstrap.json) with the shape the checks before a write read."""
    plan = rj(p)
    bad = _shape(plan, _RELEASE)
    if bad:
        raise BadFile(f"{'/'.join(Path(p).parts[-3:])}: {bad} — the record is damaged; make a new plan")
    return plan


def env_conf(r: Path, env: str) -> dict:
    e = envs(r)["envs"].get(env)
    if not e:
        raise Fail(f"unknown environment '{env}'")
    bad = env_values_problem(e)
    if bad:
        raise Fail(f"environments.json envs.{env}.{bad}")
    bad = role_record_problem(r, env, e)
    if bad:
        raise Fail(bad)
    return e


def role_record_problem(r: Path, env: str, e: dict) -> str | None:
    """A role that differs from its `pls profile set role` record: the file was edited by hand. The write guard and
    the G4 requirement read the role, so a hand edit (stg → dev) would drop G4 — refuse until the person restores the
    file or records the role (owner only, ADR-0020). An environment without a role record (dev entries made by setup,
    init or sandbox create) is read from the file, as before."""
    try:
        rec = PR.latest(r, PR.ROLE, env)
    except GT.GateError as ex:
        return f"the role record of {env} cannot be read ({ex})"
    if rec and e.get("role") != rec["value"]:
        return (f"environments.json envs.{env}.role is {e.get('role')!r} but its record says {rec['value']!r} "
                f"(edited by hand?) — restore the file, or the G4 owner records the role: pls profile set role "
                f"<role> --env {env} --approver <owner> --quote \"<their words>\"")
    if e.get("role") == "dev":                       # a stg/prod environment turned into dev drops G4 and --yes rules
        import pls_records_shared as RS
        reviewed = (RS.reviewed_roles(r) or {}).get(env)   # local git only, read once per process (no network)
        if reviewed and reviewed != "dev":
            return (f"{env} has the role {reviewed!r} on the reviewed main of the shared remote, and 'dev' here (a record "
                    "added or removed, or environments.json edited) — a role lowered to dev counts only once it is "
                    "merged into main through a reviewed pull request and fetched (ADR-0014 TB-1)")
    return None


def env_values_problem(e: dict) -> str | None:
    """`values` hold text or a number (null = not set yet: the reference stays unresolved). Anything else (a list, an
    object, true/false) would be written into the configuration as Python text by ${env:x}; refuse it by name before
    any command reads or writes with it."""
    vals = e.get("values")
    if vals is None:
        return None
    if not isinstance(vals, dict):
        return "values must be an object of name → text or number"
    for k, v in sorted(vals.items()):
        if v is not None and (isinstance(v, bool) or not isinstance(v, (str, int, float))):
            return f"values.{k} must be text or a number, not {type(v).__name__}"
    return None


def site_data(export: Any) -> dict:
    d = export.get("Response", export) if isinstance(export, dict) else export
    d = d.get("Data", d) if isinstance(d, dict) else d
    if isinstance(d, list):
        d = d[0]
    if not isinstance(d, dict) or "SiteSettings" not in d:
        raise Fail("export does not look like a getsite response")
    return d


# ---------------------------------------------------------------- references

def id_maps(e: dict) -> tuple[dict, dict]:
    ids = {str(v["id"]): k for k, v in e["sites"].items() if v.get("id")}   # sites not created yet have no id (ADR-0007)
    # only text values can appear inside config text; a number (e.g. kb_probe_parent) is never replaced
    vals = {v: k for k, v in (e.get("values") or {}).items() if isinstance(v, str) and v}
    return ids, vals


def to_refs(obj: Any, ids: dict, vals: dict, key: str = "", literal: dict | None = None,
            reference: dict | None = None) -> Any:
    """Replace env-specific values with ${site:x} / ${env:x} references. Site ids in strings only where they are
    written as site ids (pls_scripts.ID_CONTEXT). `literal` / `reference`: a person's decisions for numbers in the
    script bodies of one site (BR7)."""
    if isinstance(obj, dict):
        return {k: to_refs(v, ids, vals, k, literal, reference) for k, v in obj.items()}
    if isinstance(obj, list):
        return [to_refs(v, ids, vals, key, literal, reference) for v in obj]
    if isinstance(obj, int) and not isinstance(obj, bool) and key.endswith("SiteId") and str(obj) in ids:
        return "${site:%s}" % ids[str(obj)]
    if isinstance(obj, str):
        if obj in vals:                                     # the whole value: always the reference
            return "${env:%s}" % vals[obj]
        s = obj
        for v, name in sorted(vals.items(), key=lambda x: -len(x[0])):
            if env_value_embeddable(v):                     # inside longer text: distinctive values, whole tokens only
                s = re.sub(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(v), lambda _m, n=name: "${env:%s}" % n, s)
        return SX.replace_ids(s, ids, literal, reference)   # id contexts only; a person's decisions (BR7)
    return obj


ENV_VALUE_MIN = 6


def env_value_embeddable(v: Any) -> bool:
    """True when a value may be mapped back to ${env:x} where it appears inside longer text (a URL in a script body,
    one address in a list). A short or all-digit value also occurs by chance inside labels, numbers and code, where
    replacing it would rewrite them on the next environment; such a value maps back only as a whole value."""
    return isinstance(v, str) and len(v) >= ENV_VALUE_MIN and not v.isdigit()


def embedded_env_refs(obj: Any) -> set:
    """Names of ${env:x} references written inside longer text (not as the whole value)."""
    if isinstance(obj, dict):
        return set().union(*[embedded_env_refs(v) for v in obj.values()]) if obj else set()
    if isinstance(obj, list):
        return set().union(*[embedded_env_refs(v) for v in obj]) if obj else set()
    if isinstance(obj, str) and not REF_RE.fullmatch(obj):
        return {m.group(2) for m in REF_RE.finditer(obj) if m.group(1) == "env"}
    return set()


def without_live_only(settings: dict) -> dict:
    """SiteSettings without the keys that never go to git (HTTP.LIVE_ONLY_KEYS: customer mail addresses, I7)."""
    return {k: v for k, v in settings.items() if k not in HTTP.LIVE_ONLY_KEYS}


def site_id_of(e: dict, name: str) -> int:
    """This environment's id of a logical site (the same refusals as ${site:x} in from_refs)."""
    if name not in e["sites"]:
        raise Fail(f"unresolved reference ${{site:{name}}}")
    if not e["sites"][name].get("id"):
        raise Fail(f"site '{name}' is not created in this environment yet — pls bootstrap-plan, then pls bind (ADR-0007)")
    return int(e["sites"][name]["id"])


def from_refs(obj: Any, e: dict, key: str = "") -> Any:
    if isinstance(obj, dict):
        return {k: from_refs(v, e, k) for k, v in obj.items()}
    if isinstance(obj, list):
        return [from_refs(v, e, key) for v in obj]
    if isinstance(obj, str):
        def sub(m):
            kind, name = m.group(1), m.group(2)
            if kind == "site":
                if name not in e["sites"]:
                    raise Fail(f"unresolved reference ${{site:{name}}}")
                if not e["sites"][name].get("id"):
                    raise Fail(f"site '{name}' is not created in this environment yet — pls bootstrap-plan, then pls bind (ADR-0007)")
                return str(e["sites"][name]["id"])
            if kind == "principal":
                val = (e.get("principals") or {}).get(name)
                if val is None:
                    raise Fail(f"unresolved reference ${{principal:{name}}} — add it to environments.json principals")
                return val
            val = (e.get("values") or {}).get(name)
            if val is None:
                raise Fail(f"unresolved reference ${{env:{name}}}")
            return str(val)
        s = REF_RE.sub(sub, obj)
        if key.endswith("SiteId") and REF_RE.fullmatch(obj):
            return int(s)
        return s
    return obj


# ---------------------------------------------------------------- canonical form (S1, D8)

DEFAULTS_FILE = Path(__file__).resolve().parent / "canonical-defaults.json"


def _select(node: Any, parts: list[str]) -> list[dict]:
    """Resolve a rule path like 'Processes[].DataChanges[]' to the dicts it designates."""
    if not parts:
        return [node] if isinstance(node, dict) else []
    head, rest = parts[0], parts[1:]
    many = head.endswith("[]")
    key = head[:-2] if many else head
    child = node.get(key) if isinstance(node, dict) else None
    if child is None:
        return []
    if many:
        return [x for item in (child if isinstance(child, list) else []) for x in _select(item, rest)]
    return _select(child, rest)


def canonicalize(settings: dict) -> dict:
    """Apply Pleasanter's observed save-time normalisation so git holds what Pleasanter will store."""
    s = copy.deepcopy(settings)
    for rule in rj(DEFAULTS_FILE)["rules"]:
        for obj in _select(s, rule["path"].split(".")):
            for k, v in (rule.get("set_default") or {}).items():
                obj.setdefault(k, v)
            for k, v in (rule.get("drop_if") or {}).items():
                if k in obj and obj[k] == v:
                    del obj[k]
    return s


# ---------------------------------------------------------------- unpack / pack

def logical(export: Any, e: dict) -> dict:
    """Export → environment-independent logical model (what lives in git)."""
    d = copy.deepcopy(site_data(export))
    ids, vals = id_maps(e)
    ss = d["SiteSettings"]
    for k in HTTP.LIVE_ONLY_KEYS:                  # customer mail addresses: never in git (I7); kept live on every write
        ss.pop(k, None)
    scripts = {}
    for kind in SCRIPT_KINDS:
        scripts[kind] = ss.pop(kind, None) or []
    model = {
        "meta": to_refs({k: d.get(k) for k in META_FIELDS if k in d}, ids, vals),
        "settings": to_refs(ss, ids, vals),
        "scripts": to_refs(scripts, ids, vals, literal=SX.for_site(ids.get(str(d.get("SiteId")))),
                           reference=SX.references_for(ids.get(str(d.get("SiteId"))), ids)),
    }
    acl_to_refs(model["settings"], e)
    SL.to_refs(model["settings"], ids)          # MoveTargets, IntegratedSites, dashboard site lists
    AP.to_refs(model["settings"], e.get("principals") or {})
    if "Permissions" in d or "InheritPermission" in d:
        model["permissions"] = perms_to_refs(d, e)
    if "Title" in d:      # per environment (environments.json title): compared on read-back, never written to git
        model["title"] = d["Title"]
    return model


ACL_KEYS = (("Groups", "Group"), ("Users", "User"), ("Depts", "Dept"))
# SiteSettings lists whose items carry Groups / Users / Depts lists of principal ids (Pleasanter_1.5.2.0 classes Process,
# View, Export, DashboardPart, StatusControl, ColumnAccessControl). A fixed table, never a deep walk: text is not touched.
ACL_LISTS = (("Processes", "process"), ("Views", "view"), ("Exports", "export"), ("DashboardParts", "dashboard part"),
             ("StatusControls", "status control"), ("CreateColumnAccessControls", "create column access"),
             ("ReadColumnAccessControls", "read column access"), ("UpdateColumnAccessControls", "update column access"))


# Users -1 means every authenticated user (Pleasanter_1.5.2.0 ColumnAccessControl.cs l.144, source-derived): the same
# on every environment, so it is kept as it is and is never an environment-specific id.
ACL_FIXED = {("Users", -1)}


def acl_fixed(key: str, x) -> bool:
    return (key, x) in ACL_FIXED or (key, str(x)) in {(k, str(v)) for k, v in ACL_FIXED}


def acl_items(settings: dict):
    """(label, item) for every item of ACL_LISTS, e.g. ("process 'approve'", {...})."""
    for lst, what in ACL_LISTS:
        for it in settings.get(lst) or []:
            if isinstance(it, dict):
                yield f"{what} '{it.get('Name') or it.get('ColumnName') or it.get('Title') or it.get('Id')}'", it


def acl_to_refs(settings: dict, e: dict) -> None:
    """Access lists (1.5.2): Groups/Users/Depts of processes (PR-4, D20), views, exports, dashboard parts, status
    controls and column access controls are lists of principal IDs. Replace them with ${principal:x} (environments.json
    principals); unmapped IDs stay raw (L-PERM-01)."""
    rev = {v: k for k, v in (e.get("principals") or {}).items()}
    for _, it in acl_items(settings):
        for key, typ in ACL_KEYS:
            if isinstance(it.get(key), list):
                it[key] = ["${principal:%s}" % rev[f"{typ},{i}"] if f"{typ},{i}" in rev else i for i in it[key]]


def acl_from_refs(settings: dict, e: dict, site: str) -> None:
    for label, it in acl_items(settings):
        for key, typ in ACL_KEYS:
            if not isinstance(it.get(key), list):
                continue
            out = []
            for x in it[key]:
                if acl_fixed(key, x):
                    out.append(int(x))
                    continue
                m = REF_RE.fullmatch(str(x))
                if not m or m.group(1) != "principal":
                    raise Fail(f"{site}: {label} {key} uses an environment-specific id {x} (L-PERM-01) — write "
                               "${principal:<name>} for it (pls unpack / harvest does, once environments.json principals "
                               "maps the name)")
                val = (e.get("principals") or {}).get(m.group(2))
                if val is None:
                    raise Fail(f"unresolved reference ${{principal:{m.group(2)}}} — add it to environments.json principals")
                vtyp, _, vid = str(val).partition(",")
                if vtyp != typ:
                    raise Fail(f"{site}: {label} {key} expects a {typ}, but principal '{m.group(2)}' is {val}")
                vid = vid.split(",")[0]
                if not vid.isdigit():                    # a setup placeholder such as "Group,<id>" (L-ENV-01 names it)
                    raise Fail(f"{site}: {label} {key}: principal '{m.group(2)}' has no id yet ({val})")
                out.append(int(vid))
            it[key] = out


def perms_to_refs(d: dict, e: dict) -> dict:
    """Site permissions (InheritPermission + "Type,Id,Value" entries) with environment-specific IDs replaced:
    sites → ${site:x}, principals → ${principal:x} via environments.json "principals" ({"name": "Group,2"}).
    Unmapped IDs stay raw and are reported by lint L-PERM-01."""
    ids, _ = id_maps(e)
    rev = {v: k for k, v in (e.get("principals") or {}).items()}
    inh = d.get("InheritPermission")
    inherit = "${site:%s}" % ids[str(inh)] if str(inh) in ids else inh
    entries = []
    for x in d.get("Permissions") or []:
        typ, pid, val = (str(x).split(",") + ["", "", ""])[:3]
        key = f"{typ},{pid}"
        entries.append("${principal:%s},%s" % (rev[key], val) if key in rev else str(x))
    return {"inherit": inherit, "entries": sorted(entries)}


def write_tree(model: dict, out: Path) -> None:
    if out.exists():
        for f in sorted(out.rglob("*"), reverse=True):
            if f.is_file():
                f.write_text("", encoding="utf-8", newline="\n")  # truncate; stale files reported by lint
    wj(out / "meta.json", model["meta"])
    wj(out / "site.json", model["settings"])
    if model.get("permissions") is not None:
        wj(out / "permissions.json", model["permissions"])
    for kind, (folder, ext) in SCRIPT_KINDS.items():
        items = model["scripts"].get(kind) or []
        if not items:
            continue
        index, used = [], set()
        for it in items:
            base = it.get("Name") or f"script-{it.get('Id')}"
            name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base).replace("..", "_").strip(" .") or "script"
            if name != base or name.lower() in used:       # unsafe on disk or duplicate: make it unique with the Id
                name = f"{name}-{it.get('Id')}"
                while name.lower() in used:
                    name += "_"
            used.add(name.lower())
            (out / folder).mkdir(parents=True, exist_ok=True)
            (out / folder / f"{name}{ext}").write_text(it.get("Body", ""), encoding="utf-8", newline="")   # keep CRLF (S7)
            index.append({k: v for k, v in it.items() if k != "Body"} | {"File": f"{name}{ext}"})
        wj(out / folder / "_index.json", index)


def read_tree(d: Path) -> dict:
    if not (d / "site.json").exists():
        raise Fail(f"no unpacked site at {d}")
    scripts = {}
    for kind, (folder, _) in SCRIPT_KINDS.items():
        idx = d / folder / "_index.json"
        items = []
        if idx.exists() and idx.read_text(encoding="utf-8").strip():
            for it in rj(idx):
                it = dict(it)
                f = it.pop("File")
                with open(d / folder / f, encoding="utf-8", newline="") as fh:     # keep CRLF as stored (S7)
                    it["Body"] = fh.read()
                items.append(it)
        scripts[kind] = items
    pf = d / "permissions.json"
    perms = rj(pf) if pf.exists() and pf.read_text(encoding="utf-8").strip() else None
    model = {"meta": rj(d / "meta.json"), "settings": rj(d / "site.json"), "scripts": scripts}
    if perms is not None:
        model["permissions"] = perms
    return model


def payload(model: dict, e: dict, site: str) -> dict:
    raw = [x for x in ((model.get("permissions") or {}).get("entries") or []) if not str(x).startswith("${principal:")]
    if raw:
        raise Fail(f"{site}: permissions use environment-specific principal ids {raw} (L-PERM-01) — map them in environments.json principals")
    if "_pls_conflicts" in model["settings"]:
        raise Fail(f"{site}: unresolved merge conflicts in config/{site}/site.json (_pls_conflicts) — resolve them first")
    m0 = copy.deepcopy(model)
    m0["settings"] = without_live_only(m0["settings"])   # never in a payload file: the write takes the live values
    acl_from_refs(m0["settings"], e, site)       # before from_refs: principal refs → typed integer IDs
    SL.from_refs(m0["settings"], lambda name: site_id_of(e, name), site, Fail)   # site lists (MoveTargets as integers)
    AP.from_refs(m0["settings"], e.get("principals") or {}, site, Fail)   # [${principal:x}] → [Group<id>] in addresses
    m = from_refs(m0, e)
    ss = m["settings"]
    for kind, items in m["scripts"].items():
        if items:
            ss[kind] = items
    p = {"Title": e["sites"][site].get("title", site), "ReferenceType": m["meta"].get("ReferenceType"),
         "Body": m["meta"].get("Body", ""), "SiteSettings": ss}
    if m.get("permissions") is not None:
        # Permission keys are optional in updatesite: omitted → live permissions untouched (D15, probe 2026-11-05).
        inh = m["permissions"].get("inherit")
        if not str(inh).isdigit():
            raise Fail(f"{site}: permissions.inherit '{inh}' is not resolvable in this environment")
        p["InheritPermission"] = int(inh)
        p["Permissions"] = list(m["permissions"].get("entries") or [])
    return p


# ---------------------------------------------------------------- diff

def flat_diff(a: Any, b: Any, path: str = "") -> list[dict]:
    out: list[dict] = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            p = f"{path}.{k}" if path else k
            if k not in b:
                out.append({"path": p, "kind": "removed", "before": a[k], "after": None})
            elif k not in a:
                out.append({"path": p, "kind": "added", "before": None, "after": b[k]})
            else:
                out += flat_diff(a[k], b[k], p)
    elif isinstance(a, list) and isinstance(b, list) and all(isinstance(x, dict) for x in a + b) and \
            any(("ColumnName" in x or "Id" in x or "Name" in x) for x in a + b):
        def k0(x):
            return str(x.get("ColumnName", x.get("Name", x.get("Id"))))
        # Names can repeat (server scripts, processes in real sites). A repeated name is keyed "Name@Id" when every
        # item with that name on both sides has an Id (stable within a site), else by occurrence "Name#2", "Name#3" …
        # Decided on both lists together, so both sides use the same keys; no item is ever hidden behind another.
        repeated = {k for lst in (a, b) for k, n in Counter(map(k0, lst)).items() if n > 1}
        by_id = {k for k in repeated if all("Id" in x for x in a + b if k0(x) == k)}

        def keyed(items):
            out_, seen = {}, Counter()
            for x in items:
                k = k0(x)
                seen[k] += 1
                if k in by_id:
                    k = f"{k}@{x['Id']}"
                elif k in repeated and seen[k] > 1:
                    k = f"{k}#{seen[k]}"
                while k in out_:                 # a real name such as "init#2" must not overwrite a suffixed one
                    k += "#"
                out_[k] = x
            return out_
        ka, kb = keyed(a), keyed(b)
        for k in sorted(set(ka) | set(kb), key=str):
            p = f"{path}[{k}]"
            if k not in kb:
                out.append({"path": p, "kind": "removed", "before": ka[k], "after": None})
            elif k not in ka:
                out.append({"path": p, "kind": "added", "before": None, "after": kb[k]})
            else:
                out += flat_diff(ka[k], kb[k], p)
        if [k for k in ka if k in kb] != [k for k in kb if k in ka]:
            out.append({"path": path, "kind": "reordered", "before": list(ka), "after": list(kb)})
    elif a != b:
        out.append({"path": path, "kind": "changed", "before": a, "after": b})
    return out


def short(v: Any, n: int = 70) -> str:
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    s = s.replace("\n", "⏎").replace("|", "\\|")
    return s if len(s) <= n else s[: n - 1] + "…"


def labels(model: dict) -> dict:
    return {c["ColumnName"]: c.get("LabelText", c["ColumnName"]) for c in model["settings"].get("Columns", [])}


def _withheld(d: dict) -> list[str]:
    """L-SEC-01 names for one diff row: its values are read under the key they belong to (`…Notifications[1]` →
    `{"Notifications": [value]}`), so a credential field is found whatever its text looks like (pls_secret_fields)."""
    last = d["path"].rsplit(".", 1)[-1]
    key, listed = last.split("[", 1)[0], "[" in last
    names = set()
    for v in (d.get("before"), d.get("after")):
        if v is not None:
            names |= set(secrets_in({key: [v] if listed else v}))
    item_field = re.search(r"(?i)(notifications|reminders)\[[^\]]*\]\.(\w+)$", d["path"])
    field = item_field.group(2).casefold() if item_field else ""
    values = [str(v) for v in (d.get("before"), d.get("after")) if v not in (None, "")]
    if field in ("token", "headers") and values:
        names.add("notification-credential")             # read without its item: always a credential field
    elif field in ("address", "to") and any("://" in v for v in values):
        names.add("notification-target")                 # a webhook or HttpClient target; mail recipients stay shown
    return sorted(names)


def md_diff(diffs: list[dict], lab: dict, title: str, right: str = "After (git)", kinds: dict | None = None) -> str:
    """`kinds` renames the kind column for the reader (drift: what exists where, not what a release would do). A row
    whose value is secret-like shows the names of what it holds instead of the value (L-SEC-01, I7)."""
    kinds = kinds or {}
    rows = [f"### {title}", "", f"{len(diffs)} difference(s).", ""]
    if diffs:
        rows += [f"| Path | Kind | Label | Before (live) | {right} |", "|---|---|---|---|---|"]
        for d in diffs:
            m = re.search(r"\[(\w+)\]", d["path"])
            hidden = _withheld(d)
            before = (f"(withheld: {', '.join(hidden)})" if hidden else short(d["before"])) if d["before"] is not None else ""
            after = (f"(withheld: {', '.join(hidden)})" if hidden else short(d["after"])) if d["after"] is not None else ""
            rows.append(f"| `{d['path']}` | {kinds.get(d['kind'], d['kind'])} | {lab.get(m.group(1), '') if m else ''} | "
                        f"{before} | {after} |")
    return "\n".join(rows) + "\n"


# ---------------------------------------------------------------- classify (ADR-0004)

def _lookup_json(text: Any) -> Any:
    """A ChoicesText that is a JSON lookup / link definition (`[{"SiteId": …}]`), normalised for comparison: layout,
    and numbers versus strings (`"Status": 1` / `"1"`, as a site package import re-serialises it), do not count.
    None when the text is a list of choices."""
    s = str(text or "").strip()
    if not s.startswith(("[", "{")) or s.startswith("[["):
        return None
    try:
        lenient = re.sub(r",(\s*[}\]])", r"\1", SX.REF_TOKEN.sub(lambda m: json.dumps(m.group(0)), s))
        doc = json.loads(lenient)                       # Pleasanter accepts trailing commas; an import drops them
    except ValueError:
        return None

    def norm(v: Any) -> Any:
        if isinstance(v, dict):
            return {k: norm(x) for k, x in v.items()}
        if isinstance(v, list):
            return [norm(x) for x in v]
        return v if isinstance(v, (bool, type(None))) else str(v)
    return norm(doc)


def _names_principals(d: dict) -> bool:
    """A whole item (or list) added, removed or changed whose before or after names Groups / Users / Depts."""
    return any(isinstance(y, dict) and (y.get("Groups") or y.get("Users") or y.get("Depts"))
               for x in (d["before"], d["after"]) for y in (x if isinstance(x, list) else [x]))


def classify(diffs: list[dict]) -> dict:
    data, perm, cfg = [], [], []
    rules: list[dict] = []   # rule ids of tools/pls/pls_impact_rules.py (ADR-0029)
    DATA, PERM, CFG = "data-impacting", "permission-impacting", "config-only"

    def hit(rule: str, bucket: list, msg: str) -> None:
        bucket.append(msg)
        # "id", not "rule": the architecture test reads every "rule" key in tools/pls as a lint rule code
        rules.append({"id": rule, "path": d["path"],
                      "class": DATA if bucket is data else PERM if bucket is perm else CFG})
    for d in diffs:
        p = d["path"]
        if re.fullmatch(r"settings\.Columns\[\w+\]\.MultipleSelections", p) and bool(d["before"]) != bool(d["after"]):
            # stored values of a multi-select column are read as a JSON array of choices, of a single-select one as the
            # value itself (Pleasanter_1.5.2.0 ToExportExtensions.cs l.23-39, ToDisplayExtensions.cs l.35; source-derived,
            # not probed): switching it changes how every existing value of the column is read
            hit("CL-MULTISELECT-SWITCH", data, f"{p}: multiple selection switched — existing values are read as a JSON array when it is on and as "
                        "one value when it is off (source-derived, not verified); migration: convert the stored values, or "
                        "nothing to convert only on an empty site and never for production")
        elif re.fullmatch(r"settings\.Columns\[\w+\]\.MultipleSelections", p):
            hit("CL-MULTISELECT-EXPLICIT-FALSE", cfg, p)                               # an explicit false added or removed: Pleasanter records only true
        elif re.fullmatch(r"settings\.Columns\[\w+\]\.ChoicesControlType", p):
            # radio buttons ignore MultipleSelections and tick a choice only when the stored value equals its key
            # (HtmlFields.cs l.573-592, HtmlControls.cs l.589): a stored JSON array shows as nothing selected, and a
            # save may replace it (save path not read, not probed)
            hit("CL-CHOICE-CONTROL", data, f"{p}: choice control changed (drop-down / radio) — on a multi-select column radio buttons show "
                        "stored values as empty and a save may overwrite them (source-derived, not verified); migration: "
                        "check the column's stored values, or nothing to convert when the column is single-select or empty")
        elif p.startswith("settings.Columns[") and d["kind"] == "removed" and p.count("[") == 1:
            hit("CL-COLUMN-REMOVED", data, f"{p}: column definition removed")
        elif re.match(r"settings\.Columns\[\w+\]\.ChoicesText", p) and d["kind"] in ("changed", "removed"):
            before = set(str(d["before"] or "").splitlines())
            after = set(str(d["after"] or "").splitlines())
            jb, ja = _lookup_json(d["before"]), _lookup_json(d["after"])
            if jb is not None and ja is not None:       # a lookup / link definition, not a list of choices
                if jb == ja:
                    hit("CL-LOOKUP-UNCHANGED", cfg, p)
                else:
                    hit("CL-LOOKUP-CHANGED", data, f"{p}: lookup / link definition changed")
            elif before - after:
                hit("CL-CHOICES-REMOVED", data, f"{p}: choices removed {sorted(before - after)}")
            else:
                hit("CL-CHOICES-ADDED", cfg, p)
        elif re.match(r"settings\.Columns\[\w+\]\.DefaultInput", p):
            hit("CL-DEFAULT-INPUT", data, f"{p}: formula/default changed")
        elif re.match(r"settings\.Formulas(\[|$)", p):  # 1.5.2 keeps calculations in SiteSettings.Formulas, not in a column
            hit("CL-FORMULAS", data, f"{p}: formula changed (added, removed, reordered, enabled or edited) — existing "
                        "records keep their stored values: the settings save does not recompute them, a record is "
                        "recomputed only when it is next updated (observed on 1.5.2, KB D49); the screen also has "
                        "SynchronizeFormulas (source-derived, no API route). Migration: the recomputed values as data, "
                        "or the screen's synchronise; nothing to convert only on an empty site and never for production")
        elif p.startswith("settings.Summaries"):
            hit("CL-SUMMARIES", data, f"{p}: summary added/changed — existing destination values are NOT recalculated (D16); "
                        "after the release a user with the site's manage permission presses 同期 on the site's サマリ tab (Summaries, not "
                        "集計) for this summary in each environment, check that a parent's value was recalculated "
                        "(observed on 1.5.2, D16) and record it with pls step (ADR-0028; pls summaries sync is not "
                        "built); updating one child per parent also recalculates (observed, D16) but rewrites "
                        "business records")
        # site switches that turn off guards or let records carry other people's names (Pleasanter_1.5.2.0 source,
        # read 2026-11-18; stored shape verified by KB D44 / D46 / D47, their effect not probed)
        elif p == "settings.ServerScriptsAllDisabled":
            hit("CL-SERVER-SCRIPTS-OFF", perm, f"{p}: every server script of the site is switched off or on — guards "
                        "written as server scripts (D25, D42) stop with them (ServerScriptUtilities.cs; source-derived)")
        elif p == "settings.AllowMigrationMode":
            hit("CL-MIGRATION-MODE", perm, f"{p}: migration mode — an API create / update or an import with "
                        "MigrationMode may then set Creator, Updator, CreatedTime and UpdatedTime of records (IssueModel / "
                        "ResultModel SetByApi, HtmlImports.cs; source-derived): who may write the record's history")
        elif p == "settings.AllowPhysicalDeleteHistories":
            hit("CL-PHYSICAL-DELETE-HISTORIES", perm, f"{p}: physical deletion of history versions allowed or refused "
                        "(also needs the server parameter History.PhysicalDelete; *Validators.cs, source-derived): who "
                        "may remove a record's history for good")
        elif p in ("settings.ScriptsAllDisabled", "settings.HtmlsAllDisabled"):
            hit("CL-CLIENT-CODE-OFF", cfg, f"{p}: every client script / HTML part of the site is switched off or on "
                        "(HtmlScripts.cs, HtmlTemplates.cs; source-derived) — a screen behaviour they carry stops with them")
        elif p == "settings.ExtendedHeader":
            raw = str(d["after"] or "")                 # only what the release writes
            # a pointer for the reader, not a check: encoded or unusual markup can pass unnamed
            code = " — it looks like it holds a script or an event handler, which no lint checks" if re.search(
                r"(?i)<(script|iframe|object|embed)\b|\son[a-z]+\s*=|javascript:|data:text/html|&#", raw) else ""
            hit("CL-EXTENDED-HEADER", cfg, f"{p}: free HTML written into the page head of the site as it is "
                        f"(HtmlTemplates.cs; source-derived){code}")
        elif p.startswith("permissions") or "Permission" in p or "AccessControl" in p:
            hit("CL-PERMISSIONS", perm, p)
        # items are keyed by Name (free text, may hold "]"): anchor on the end of the path, not on the key
        elif re.fullmatch(r"settings\.Processes\[.+\]\.(Groups|Users|Depts)(\[[^\]]*\])?", p) or (
                re.fullmatch(r"settings\.Processes(\[.+\])?", p) and _names_principals(d)):
            hit("CL-PROCESS-ACCESS", perm, f"{p}: process access control (D20)")
        elif re.match(r"settings\.StatusControls(\[|$)", p):   # who may change a record in a status (D42)
            hit("CL-STATUS-CONTROL", perm, f"{p}: status control")
        elif re.fullmatch(r"settings\.(Views|Exports|DashboardParts)\[.+\]\.(Groups|Users|Depts)(\[[^\]]*\])?", p) or (
                re.fullmatch(r"settings\.(Views|Exports|DashboardParts)(\[.+\])?", p) and _names_principals(d)):
            hit("CL-ACCESS-LIST", perm, f"{p}: access list of a view / export / dashboard part")
        else:
            hit("CL-OTHER", cfg, p)
    cls = "data-impacting" if data else "permission-impacting" if perm else "config-only"
    return {"classification": cls, "data_impacting": data, "permission_impacting": perm, "config_only": cfg,
            "rules": rules}


# ---------------------------------------------------------------- lint (architecture §7.2)

VIEW_DEFAULTS = {"Id", "ApiColumnKeyDisplayType", "ApiColumnValueDisplayType", "ApiDataType", "CalendarSiteId"}


def unconditioned_processes(settings: dict, view_missing_only: bool = False) -> list[str]:
    """Processes without a display condition. view_missing_only=True: only those with no View object at all (D21: API
    execution fails with HTTP 500 and opening the site's records fails in the UI). Otherwise also those whose View holds
    only defaults (they work, through the UI and the API; the button shows in every record of their CurrentStatus)."""
    out = []
    for p in settings.get("Processes") or []:
        view = p.get("View")
        if not isinstance(view, dict):
            out.append(str(p.get("Name") or p.get("DisplayName") or p.get("Id")))
        elif not view_missing_only and not {k: v for k, v in view.items() if k not in VIEW_DEFAULTS and v not in (None, {}, [], "")}:
            out.append(str(p.get("Name") or p.get("DisplayName") or p.get("Id")))
    return out


TOP_LEVEL_DECL = re.compile(r"(?m)^\s*(const|let)\s+\w")


def lint_jobs(r: Path, e_all: dict, all_ids: set) -> list[dict]:
    """The server-script rules on the bodies of scheduled scripts (ADR-0012 decision 2): L-REF-01 (no raw site id in
    an id context), L-SEC-01, L-SCR-01 (top-level const/let in a shared script, D7) and L-SCR-02 (`node --check` of
    the body as deployed: resolved for every environment that can receive it; sandboxes never do). A bad layout is
    L-JOB-01's job, so it is skipped here."""
    issues: list[dict] = []

    def add(rule: str, msg: str) -> None:
        issues.append({"rule": rule, "site": "_tenant", "msg": f"scheduled script {msg}"})
    try:
        raw = SE.load_jobs(r)
    except ValueError:
        return issues
    for name, j in raw.items():
        body = j["body"] or ""
        for i in sorted(all_ids):
            if SX.literal_left(body, i):
                add("L-REF-01", f"{name}: site id {i} written as a site id; use ${{site:…}}")
        for sname in secrets_in(j):
                add("L-SEC-01", f"{name}: secret-like value ({sname})")
        entry = j["entry"] if isinstance(j["entry"], dict) else {}
        if (entry.get("shared") or entry.get("Shared")) and TOP_LEVEL_DECL.search(body):
            add("L-SCR-01", f"{name}: shared script declares top-level const/let (D7)")
    code: dict[str, list[str]] = {}                               # resolved body → "<name> (<env>)" labels
    for env_name, ec in sorted(e_all["envs"].items()):
        if ec.get("sandbox_of"):
            continue
        try:
            jobs = SE.load_jobs(r, lambda x, ec=ec: from_refs(x, ec))
        except Fail as ex:
            add("L-REF-02", f"references cannot be resolved for env '{env_name}': {ex}")
            continue
        for name, j in jobs.items():
            if j["body"] is not None:
                code.setdefault(j["body"], []).append(f"{name} ({env_name})")
    if code and not SX.node_available():
        print("warning: _tenant: L-SCR-02 skipped for scheduled scripts — node not found", file=sys.stderr)
    elif code:
        try:
            for err in SX.syntax_errors([(f"scheduled/{', '.join(labels)}", body, True) for body, labels in code.items()]):
                add("L-SCR-02", f"{err['label']} line {err['line']}: {err['message']}")
        except RuntimeError as ex:
            add("L-SCR-02", f"syntax check not run: {ex}")
    return issues


def lint(r: Path) -> list[dict]:
    issues: list[dict] = []
    e_all = envs(r)
    all_ids = {str(s["id"]) for e in e_all["envs"].values() for s in e["sites"].values() if s.get("id")}
    ledger = rj(r / "design/slot-ledger.json") if (r / "design/slot-ledger.json").exists() else None
    decided = AR.ladder_decided(r)                              # L-LAD-01: a reviewed as-is counts only via its record
    for env_name, ec in e_all["envs"].items():                   # L-ENV-01: setup not finished
        for n, v in (ec.get("principals") or {}).items():
            if "<" in str(v):
                issues.append({"rule": "L-ENV-01", "site": "-", "msg": f"envs.{env_name}.principals.{n} = {v!r}: fill in the id (docs/setup.md)"})
        if ec.get("parent_id") == 0:                              # template value, never a real folder
            issues.append({"rule": "L-ENV-01", "site": "-", "msg": f"envs.{env_name}.parent_id: set the folder id for the app (docs/setup.md)"})
        try:                                                      # L-ENV-02: side effects declared with a known value
            SE.effects(ec)
        except ValueError as ex:
            issues.append({"rule": "L-ENV-02", "site": "-", "msg": f"envs.{env_name}.{ex} (ADR-0010)"})
    for x in SE.job_problems(r):                                  # L-JOB-01: scheduled scripts declared consistently (ADR-0012)
        issues.append({"rule": "L-JOB-01", "site": "_tenant", "msg": f"{SE.JOBS_DIR.as_posix()}/{x}"})
    issues += lint_jobs(r, e_all, all_ids)
    config_dirs = sorted((r / "config").iterdir()) if (r / "config").is_dir() else []   # none before bootstrap (P3)
    for site_dir in config_dirs:
        if not site_dir.is_dir():
            continue
        site = site_dir.name
        if not (site_dir / "site.json").exists():
            continue      # new site designed in P2 (meta.json only) — unpacked after bootstrap in P3 (S5)
        m = read_tree(site_dir)
        blob = json.dumps(m, ensure_ascii=False)
        managed = set(e_all.get("managed_sites") or [])
        for kind_, name_ in sorted(set(REF_RE.findall(blob))):     # L-REF-02: every reference resolves (S5, B2)
            for env_name, ec in e_all["envs"].items():
                known = {"site": set(ec.get("sites") or {}) | managed, "principal": set(ec.get("principals") or {}),
                         "env": set(ec.get("values") or {})}[kind_]
                if name_ not in known:
                    issues.append({"rule": "L-REF-02", "site": site, "msg": f"${{{kind_}:{name_}}} is not defined for env '{env_name}' "
                                   f"({'principals in environments.json - run pls principals after creating the group' if kind_ == 'principal' else 'sites/managed_sites in environments.json' if kind_ == 'site' else 'values in environments.json'})"})
        for name_ in sorted({n for k, n in REF_RE.findall(blob) if k == "env"}):   # address ids belong in principals
            for env_name, ec in e_all["envs"].items():
                tok = AP.TOKEN.search(str((ec.get("values") or {}).get(name_, "")))
                if tok:
                    issues.append({"rule": "L-PERM-01", "site": site, "msg": f"${{env:{name_}}} holds the mail address id {tok.group(0)} "
                                   f"for env '{env_name}': write [${{principal:<name>}}] in the address and map the principal in "
                                   "environments.json principals instead (ADR-0023)"})
        for name_ in sorted(embedded_env_refs(m)):                 # L-REF-04: an embedded value must map back at unpack
            weak = sorted(env_name for env_name, ec in e_all["envs"].items()
                          if name_ in (ec.get("values") or {}) and not env_value_embeddable(ec["values"][name_]))
            if weak:
                issues.append({"rule": "L-REF-04", "site": site, "msg": f"${{env:{name_}}} is written inside longer text, but its "
                               f"value for {', '.join(weak)} is a number or shorter than {ENV_VALUE_MIN} characters: unpack maps "
                               "such a value back only as a whole value, so every export of this site will differ from git. "
                               "Make the reference the whole value of its field, or put the surrounding text into the value"})
        for path, addr in SE.literal_addresses(m["settings"]):     # L-MAIL-01: no literal addresses (ADR-0010)
            issues.append({"rule": "L-MAIL-01", "site": site, "msg": f"{path}: literal mail address {addr}; use ${{env:…}} or ${{principal:…}}"})
        for name in secrets_in(blob):
            issues.append({"rule": "L-SEC-01", "site": site, "msg": f"secret-like value ({name}) in configuration"})
        for k in HTTP.LIVE_ONLY_KEYS:                                # customer mail addresses never go to git (I7)
            if k in m["settings"]:
                issues.append({"rule": "L-SEC-01", "site": site, "msg": f"{k} holds customer mail addresses and is kept out "
                               "of git — remove it from site.json; every write keeps the value the site holds"})
        for env_name in sorted(e_all["envs"]):                   # the same, after environment values are resolved
            if site not in ((e_all["envs"][env_name] or {}).get("sites") or {}):
                continue                                         # not deployed to this environment: no payload for it
            try:
                resolved = payload(m, env_conf(r, env_name), site)
            except (Fail, KeyError, ValueError) as ex:           # unresolved references, raw ids, conflicts: other rules
                issues.append({"rule": "L-SEC-01", "site": site, "msg": f"not checked for env '{env_name}' after its values "
                               f"are resolved: {ex}"})
                continue
            for name in sorted(set(secrets_in(resolved)) - set(secrets_in(blob))):
                issues.append({"rule": "L-SEC-01", "site": site, "msg": f"secret-like value ({name}) in the payload for "
                               f"env '{env_name}': an environments.json value holds it"})
        for kind, items in m["scripts"].items():
            for it in items:
                body, nm = it.get("Body", ""), it.get("Name")
                for i in all_ids:
                    if SX.literal_left(body, i, SX.for_site(site)):
                        issues.append({"rule": "L-REF-01", "site": site, "msg": f"{kind}/{nm}: site id {i} written as a site id; "
                                       "use ${site:…}, or record it as a literal number (pls refs --keep)"})
                for name in sorted(set(SX.unstable_refs(body, site))):        # L-REF-03: round trip would lose it
                    issues.append({"rule": "L-REF-03", "site": site, "msg": f"{kind}/{nm}: ${{site:{name}}} outside a site-id context "
                                   "becomes a plain number on the next unpack; write it as a site id (…SiteId = ${site:…}) "
                                   "or record it (pls refs --ref)"})
                if kind == "ServerScripts" and it.get("Shared") and TOP_LEVEL_DECL.search(body):
                    issues.append({"rule": "L-SCR-01", "site": site, "msg": f"shared server script '{nm}' declares top-level const/let (D7)"})
                if kind == "ServerScripts" and not it.get("Shared") and nm and not decided(nm, site):
                    issues.append({"rule": "L-LAD-01", "site": site, "msg": f"server script '{nm}' has no design decision: no "
                                   f"design/decisions/DES-*.md names both the script and the site '{site}' (ladder reason, I5)"})
        for name in unconditioned_processes(m["settings"], view_missing_only=True):   # L-PRC-01 (D21)
            issues.append({"rule": "L-PRC-01", "site": site, "msg": f"process '{name}' has no View object: API execution fails "
                           "(HTTP 500) and opening the site's records fails in the UI (D21) — give it a View with its display "
                           "condition, at least the status it starts from"})
        for label, it in acl_items(m["settings"]):
            for key, _ in ACL_KEYS:
                for x in (it.get(key) if isinstance(it.get(key), list) else []):
                    if not str(x).startswith("${principal:") and not acl_fixed(key, x):
                        issues.append({"rule": "L-PERM-01", "site": site, "msg": f"{label} {key} uses an environment-specific id {x}; map it in environments.json principals, then pls unpack / harvest again (or write ${{principal:<name>}})"})
        for x in SL.raw_ids(m["settings"]):
            issues.append({"rule": "L-PERM-01", "site": site, "msg": f"{x} — an environment-specific site id (or text whose "
                           "site ids cannot be read); name the site in environments.json and unpack / harvest again, or "
                           "write ${site:<name>}"})
        for path, tok in AP.raw_tokens(m["settings"]):
            issues.append({"rule": "L-PERM-01", "site": site, "msg": f"{path}: mail address {tok} uses an environment-specific id; "
                           "map the principal in environments.json principals (git holds [${principal:<name>}])"})
        perms = m.get("permissions")
        if perms is not None:
            if not str(perms.get("inherit", "")).startswith("${site:"):
                issues.append({"rule": "L-PERM-01", "site": site, "msg": f"permissions.inherit '{perms.get('inherit')}' is an environment-specific id; map the site in environments.json"})
            for x in perms.get("entries") or []:
                if not str(x).startswith("${principal:"):
                    issues.append({"rule": "L-PERM-01", "site": site, "msg": f"permission entry '{x}' uses an environment-specific principal id; map it in environments.json principals"})
        code = [(f"{k}/{it.get('Name') or it.get('Title') or it.get('Id')}", it.get("Body") or "", k == "ServerScripts")
                for k in ("ServerScripts", "Scripts") for it in m["scripts"].get(k) or []]
        if code and not SX.node_available():                      # L-SCR-02: scripts compile (nothing is run)
            print(f"warning: {site}: L-SCR-02 skipped — node not found, scripts were not compiled", file=sys.stderr)
        elif code:
            try:
                for err in SX.syntax_errors(code):
                    issues.append({"rule": "L-SCR-02", "site": site, "msg": f"{err['label']} line {err['line']}: {err['message']}"})
            except RuntimeError as ex:
                issues.append({"rule": "L-SCR-02", "site": site, "msg": f"syntax check not run: {ex}"})
        if "_pls_conflicts" in m["settings"]:
            issues.append({"rule": "L-MRG-01", "site": site, "msg": f"unresolved merge conflicts: {m['settings']['_pls_conflicts']}"})
        if canonicalize(m["settings"]) != m["settings"]:
            issues.append({"rule": "L-CAN-01", "site": site, "msg": "configuration is not in canonical form; run `pls canon` (D8)"})
        if ledger is not None:
            slots = ledger.get(site, {})
            used = set(slots_in_use(m["settings"]))       # defined or placed — as the collision check sees it (A2)
            for col in sorted(used - set(slots)):
                issues.append({"rule": "L-SLOT-01", "site": site, "msg": f"column slot {col} is not in design/slot-ledger.json"})
            for col, info in slots.items():
                if info.get("status") == "allocated" and col not in used:
                    issues.append({"rule": "L-SLOT-01", "site": site, "msg": f"ledger allocates {col} but configuration does not define it"})
    issues += GT.lint(r)                                          # L-GATE-01: approvals in documents have records (I4)
    issues += PR.lint(r)                                          # L-PRF-01: guard inputs set through pls profile set
    return issues


# ---------------------------------------------------------------- slot collisions (A2, ADR-0002)

SLOT_RX = re.compile(r"^(Class|Num|Date|Description|Check|Attachments)[A-Z0-9]\w*$")


def slots_in_use(settings: dict) -> dict:
    """Column slots a site uses: defined in Columns, or placed on the editor, grid or filters.
    Pleasanter stores only non-default column attributes (D8), so a slot the customer enabled
    by just adding it to the editor appears in EditorColumnHash without a Columns entry."""
    used = {c["ColumnName"]: c.get("LabelText", "") for c in settings.get("Columns", []) if SLOT_RX.match(c.get("ColumnName", ""))}
    placed = [settings.get("GridColumns") or [], settings.get("FilterColumns") or []]
    placed += [v for v in (settings.get("EditorColumnHash") or {}).values() if isinstance(v, list)]
    for names in placed:
        for n in names:
            if isinstance(n, str) and SLOT_RX.match(n):
                used.setdefault(n, "")
    return used


def slot_collisions(live: dict, git: dict, ledger_site: dict) -> list[dict]:
    """Pre-deploy check: live target vs git vs ledger. Any finding blocks the plan.
    - live uses a slot the ledger does not know  → someone (usually the customer) took it outside the ledger;
      if git also defines it, the deploy would overwrite their column and its data (collision)
    - live label of a ledger slot differs from the ledger label → the slot was repurposed on the target
    - git defines a slot the ledger does not know → allocation skipped (P2 must record it)"""
    out = []
    lv, gv = slots_in_use(live), slots_in_use(git)
    for col in sorted(lv):
        if col not in ledger_site:
            clash = col in gv
            out.append({"slot": col, "kind": "collision" if clash else "unledgered-live",
                        "msg": (f"{col} is used on the target (label '{lv[col]}') but not in the slot ledger"
                                + (f"; git also defines it (label '{gv[col]}') — deploying would overwrite it" if clash
                                   else "; deploying would drop it — record it in the ledger (zone: customer) and fold it into git, or remove it in its own release"))})
        else:
            want = ledger_site[col].get("label", "")
            if lv[col] and want and lv[col] != want:
                out.append({"slot": col, "kind": "repurposed", "msg": f"{col} is labelled '{lv[col]}' on the target but '{want}' in the ledger"})
    for col in sorted(set(gv) - set(ledger_site) - set(lv)):
        out.append({"slot": col, "kind": "unledgered-git", "msg": f"git defines {col} but the slot ledger does not allocate it (record it in P2)"})
    return out


# ---------------------------------------------------------------- coverage (I8)

_PATH_RE = re.compile(r"^(\w+)(?:\[(.+)\])?$")
_LIST_KEYS = {"Columns": "ColumnName", "Processes": "Name", "Views": "Id", "Summaries": "Id", "Links": "ColumnName",
              "Notifications": "Id", "Reminders": "Id", "ServerScripts": "Name"}


def config_path_exists(r: Path, ref: str) -> bool:
    """'config/s/site.json#Columns[ClassA]' → the file exists AND the element exists (TD-14a)."""
    file, _, frag = ref.partition("#")
    f = r / file
    if not f.exists():
        return False
    if not frag or f.suffix != ".json":
        return True
    m = _PATH_RE.match(frag)
    if not m:
        return False
    data = rj(f)
    obj = data.get(m.group(1)) if isinstance(data, dict) else None
    if obj is None:
        return False
    if m.group(2) is None:
        return True
    key = _LIST_KEYS.get(m.group(1))
    if isinstance(obj, list):
        return any(str(x.get(key) if key else x) == m.group(2) or str(x.get("Name")) == m.group(2) for x in obj if isinstance(x, dict))
    if isinstance(obj, dict):
        return m.group(2) in obj
    return False


def test_results(r: Path, env: str) -> dict:
    """Latest status per test id among the result files of ONE environment. A pass on dev never stands in for a
    failure on stg. Latest = `executed_at` of the file, then the file name (files without it sort first)."""
    files = []
    for f in sorted((r / "tests/results").glob("*.json")) if (r / "tests/results").exists() else []:
        doc = rj(f)
        if isinstance(doc, dict) and doc.get("env") == env and isinstance(doc.get("tests"), list):
            files.append((str(doc.get("executed_at") or ""), f.name, doc["tests"]))
    results = {}
    for _, _, tests in sorted(files, key=lambda x: x[:2]):
        for t in tests:
            if isinstance(t, dict) and t.get("id"):
                results[str(t["id"])] = t.get("status")
    return results


def design_link_exists(r: Path, ref: str) -> bool:
    """'DES-001' → a decision document design/decisions/DES-001*.md exists."""
    return bool(re.fullmatch(r"DES-\d+", str(ref))) and any((r / "design/decisions").glob(f"{ref}*.md"))


def coverage(r: Path, env: str = "dev") -> dict:
    """REQ → design → configuration → tests, for one environment. A requirement is covered only when its design
    documents and configuration elements exist and every linked test passed in that environment. Failed, errored
    and never-run tests are counted apart; `pass-api-only` (UI step skipped over HTTP) counts as passed and is shown."""
    tr = rj(r / "traceability.json")
    if not isinstance(tr, dict) or not all(isinstance(v, dict) for v in tr.values()):
        raise BadFile("traceability.json: must be an object of requirement id → {design, config, tests}")
    results = test_results(r, env)
    rows = []
    for req, links in sorted(tr.items()):
        des, cfg, tests = (list(links.get(k) or []) for k in ("design", "config", "tests"))
        count = {k: 0 for k in ("passed", "api_only", "failed", "error", "not_run")}
        for t in tests:
            st = results.get(str(t))
            count["passed" if st == "pass" else "api_only" if st == "pass-api-only" else "failed" if st == "fail"
                  else "not_run" if st is None else "error"] += 1
        missing_cfg = [c for c in cfg if not config_path_exists(r, c)]
        missing_des = [d for d in des if not design_link_exists(r, d)]
        why = []
        if not des:
            why.append("no design link")
        if not cfg:
            why.append("no config path")
        if not tests:
            why.append("no test")
        good = not why and not missing_cfg and not missing_des and count["passed"] + count["api_only"] == len(tests)
        rows.append({"req": req, "design": len(des), "missing_design": missing_des, "config": len(cfg),
                     "missing_config": missing_cfg, "tests": len(tests), **count, "why": why,
                     "status": "covered" if good else "GAP"})
    # no requirement traced is not "everything covered"
    return {"ok": bool(rows) and all(x["status"] == "covered" for x in rows), "env": env, "rows": rows}


# ---------------------------------------------------------------- releases and drift baseline (S2, S3, D11)

APPLIED = ("applied", "applied-differs")   # applied-differs: live differs from the payload (D8) — baseline = live-<site>.json (S2)


def releases_for(r: Path, env: str, site: str, status: str | None = None) -> list[tuple[Path, dict]]:
    """status "applied" matches every applied state (APPLIED)."""
    out = []
    for p in sorted((r / "releases").glob("*/plan.json")) if (r / "releases").exists() else []:
        plan = load_plan(p)
        in_plan = plan.get("site") == site or site in (plan.get("sites") or [])
        st = plan.get("status")
        if plan.get("env") == env and in_plan and (status is None or st == status or (status == "applied" and st in APPLIED)):
            out.append((p.parent, plan))
    return sorted(out, key=lambda x: (_applied_key(x[1].get("applied_at")), x[1]["release"]))


def _jobs_verified_holds(r: Path, v, env: str) -> bool:
    """A `jobs.verified` entry counts only as `pls jobs-verified` writes it: the person's words, and a name the profile
    still accepts for this environment (a hand-written entry by anyone else is not a confirmation)."""
    if not isinstance(v, dict) or not isinstance(v.get("quote"), str) or not v["quote"].strip() or v.get("env") != env:
        return False
    try:
        GT.job_verifier(r, str(v.get("by") or ""), env, v.get("approved_by"), at=GT._instant(v.get("at")))
    except GT.GateError:
        return False
    return True


def last_applied_jobs(r: Path, env: str) -> dict | None:
    """Scheduled-script fingerprints of the last applied release of env whose jobs are known to be on the tenant
    (ADR-0012): it changed none, or a person recorded the manual deploy (`pls jobs-verified`). None when there is no
    such release (releases made before the jobs check, adoption records, sandboxes, hand-broken records)."""
    best = None
    for p in sorted((r / "releases").glob("*/plan.json")) if (r / "releases").exists() else []:
        plan = load_plan(p)
        jobs = plan.get("jobs")
        if plan.get("env") != env or plan.get("status") not in APPLIED or SE.bad_plan_jobs(jobs) or jobs.get("fingerprints") is None:
            continue
        if jobs["changed"] and not _jobs_verified_holds(r, jobs.get("verified"), env):
            continue                                   # manual deploy not confirmed: its changes are listed again
        key = (_applied_key(plan.get("applied_at")), plan.get("release") or "")
        if best is None or key > best[0]:
            best = (key, jobs["fingerprints"])
    return best[1] if best else None


CHANGE_PHASES = ("P1", "P2", "P3", "P4", "P5", "G1", "G2", "G3", "G4")   # change work; onboarding, P6 and other are not


def need_onboarding(r: Path, what: str) -> None:
    """Change work on a taken-over app (Origin `existing`) waits for its onboarding summary (lifecycle section 0)."""
    try:
        GT.require_onboarding(r, what)
    except GT.GateError as ex:
        raise Fail(str(ex))


def jobs_verified(r: Path, release: str, by: str, quote: str, approved_by: str | None = None) -> int:
    """Record the person's check of the manual scheduled-script deploy (ADR-0012 option B): an operator of the
    release's environment or a G4 approver, in their own words (I4). Until it is recorded, the release is not a
    baseline for jobs and the next release lists the same changes again."""
    p = r / "releases" / release / "plan.json"
    if not p.exists():
        raise Fail(f"releases/{release}/plan.json not found")
    plan = rj(p)
    jobs = plan.get("jobs")
    if SE.bad_plan_jobs(jobs) or not jobs["changed"]:
        raise Fail(f"{release} records no scheduled-script changes — nothing to verify")
    if plan.get("status") not in APPLIED:
        raise Fail(f"{release} has status {plan.get('status')!r}: apply and mark-applied it first")
    if not quote.strip():
        raise Fail("--quote: the person's own words are required (I4)")
    try:
        rec = GT.job_verifier(r, by, plan.get("env") or "", approved_by)
    except GT.GateError as ex:
        raise Fail(str(ex))
    jobs["verified"] = {**rec, "quote": quote.strip(), "at": datetime.now().astimezone().isoformat(timespec="seconds")}
    wj(p, plan)
    print(f"{release}: scheduled scripts on {rec['env']} verified by {rec['by']} ({rec['role']})"
          + (f", approved by {rec['approved_by']}" if rec.get("approved_by") else "") + f": {'; '.join(jobs['changed'])}")
    return 0


def rendered_jobs(r: Path, e: dict) -> dict[str, dict]:
    """The project's scheduled scripts with references resolved for one environment (raises ValueError / Fail)."""
    return SE.load_jobs(r, lambda x: from_refs(x, e))


def env_effects(r: Path, e: dict) -> dict:
    """Declared side effects of an environment; a sandbox shares its base's server and tenant (ADR-0011), so the riskier
    of its own copy and the base's current value counts. Raises ValueError on an unknown value."""
    eff = SE.effects(e)
    return SE.cautious(eff, SE.effects(env_conf(r, e["sandbox_of"]))) if e.get("sandbox_of") else eff


def _applied_key(ts: str | None) -> float:
    """Sort key for applied_at. Timestamps carry different UTC offsets (+09:00 written by hand, +00:00 by
    mark-applied), so they must be compared as instants, not as strings. Missing/naive -> oldest/UTC."""
    if not ts:
        return float("-inf")
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def payload_model(pl: dict, e: dict, site: str | None) -> dict:
    """A release payload read back as the logical model. The payload carries no SiteId, but per-site decisions on
    script numbers (pls refs --ref / --keep) are keyed by the site, so its id in `e` is passed along — without it a
    recorded reference renders as a plain number and every round trip shows false differences."""
    d = {"SiteSettings": pl["SiteSettings"], "ReferenceType": pl.get("ReferenceType"), "Body": pl.get("Body", "")}
    # everything the payload writes is read back: the title and, when git manages them, the permissions (D15)
    d.update({k: pl[k] for k in ("Title", "InheritPermission", "Permissions") if k in pl})
    sid = ((e.get("sites") or {}).get(site) or {}).get("id") if site else None
    if sid:
        d["SiteId"] = sid
    return logical(d, e)


def baseline(r: Path, e: dict, env: str, site: str, explicit: str | None) -> tuple[dict, str]:
    """Desired state that the environment SHOULD currently have: the last applied release, not git HEAD."""
    if explicit:
        src = Path(explicit)
    else:
        applied = releases_for(r, env, site, "applied")
        if not applied:
            return read_tree(r / "config" / site), "git HEAD (no applied release recorded for this env/site)"
        src = release_source(*applied[-1], site)
    pl = rj(src)
    return payload_model(pl, e, site), str(src.relative_to(r) if src.is_absolute() and r in src.parents else src)


def release_source(rel_dir: Path, rel_plan: dict, site: str) -> Path:
    """The file that holds what an applied release gave the site: its payload, or what the environment really held
    after it when the read-back differed (S2)."""
    src = rel_dir / ((rel_plan.get("per_site") or {}).get(site, {}).get("payload_file") or "payload.json")
    live_f = rel_dir / f"live-{site}.json"
    return live_f if rel_plan.get("status") == "applied-differs" and live_f.exists() else src


def carried_by(git: dict, base: dict, plan: dict) -> dict:
    """The build restricted to what the baseline record can hold, so a part it never stores is not read as a change.
    Meta keys a payload does not carry (SiteName, SiteGroupName: a release writes only ReferenceType / Body) are left
    out. An adoption record (`pls adopt`) stores Title, Body, ReferenceType and SiteSettings only, never permissions:
    against it git's permissions are left out (`release-plan` compares git with the fresh export of the site)."""
    out = dict(git, meta={k: v for k, v in (git.get("meta") or {}).items() if k in (base.get("meta") or {})})
    if plan.get("kind") == "adopt" and base.get("permissions") is None:
        out.pop("permissions", None)
    return out


def des_agreement(r: Path, env: str, des_ids: list[str], releases: list[str]) -> list[dict]:
    """Findings of the built change against the named DES (ADR-0029 B, TD-67): per site of config/, the change from the
    last release applied on `env` before the earliest G2 approval of these DES (never one of `releases`, the releases a
    G3 approves) to git, classified, and the components `pls scope` reports — compared by pls_des_agreement."""
    e = env_conf(r, env)
    des, since, out = DA.designs(r, des_ids)
    cfg = r / "config"
    for d in sorted(cfg.iterdir() if cfg.is_dir() else []):
        if not (d / "site.json").exists():
            continue
        git = read_tree(d)
        before = [x for x in releases_for(r, env, d.name, "applied") if x[1].get("release") not in releases
                  and (since is None or _applied_key(x[1].get("applied_at")) < since.timestamp())]
        change, label = None, None
        if before:
            src = release_source(*before[-1], d.name)
            label = f"{before[-1][1].get('release')} on {env}"
            base = payload_model(rj(src), e, d.name)
            built = carried_by(git, base, before[-1][1])
            diffs = flat_diff(same_meta(base, built), built)
            change = classify(diffs) if diffs else None
        out += DA.compare(r, d.name, change, label, SC.unverified(git["settings"] | git["scripts"]), des)
    return out


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


# Release states in plan.json after `apply` started writing. Only "planned" may be applied; these need a read-back
# (`pls mark-applied` records what the sites really hold) or, for "rolled-back", a new release plan.
OPEN_STATES = ("applying", "applied-unverified", "uncertain", "recovery-required")


def plan_steps_problem(plan: dict) -> str | None:
    """`apply` writes plan["steps"] and plan["rollback"]; the environment check reads plan["per_site"]. Both must
    name the same sites, ids and files, each site once, in the planned order, so no edited step writes elsewhere."""
    sites, per = plan.get("sites") or [], plan.get("per_site") or {}
    if not isinstance(sites, list) or not sites or not isinstance(per, dict) or set(per) != set(sites):
        return "plan.json sites and per_site do not name the same sites"
    for part, file_key, prefix, order in (("steps", "payload_file", "payload", sites),
                                          ("rollback", "rollback_file", "rollback", sites[::-1])):
        steps = plan.get(part)
        if not isinstance(steps, list) or [s.get("site") if isinstance(s, dict) else None for s in steps] != order:
            return f"plan.json {part} do not list exactly the sites {order}"
        for s in steps:
            ps = per.get(s["site"]) or {}
            file_ = ps.get(file_key) or f"{prefix}-{s['site']}.json"      # release-plan names them so
            if s.get("op") != "updatesite" or s.get("site_id") != ps.get("site_id") or s.get("payload_file") != file_:
                return f"plan.json {part} entry for {s['site']} does not match per_site (site id, file or op)"
            if part == "steps" and "snapshot_updated_time" in ps and s.get("expect_updated_time") != ps["snapshot_updated_time"]:
                return f"plan.json steps entry for {s['site']}: expect_updated_time is not the planned snapshot's UpdatedTime"
    return None


def bootstrap_steps_problem(plan: dict, e: dict) -> str | None:
    """`bootstrap` creates what bootstrap.json lists: each step must be a createsite of a site of this environment
    (environments.json), under the environment's folder — never a site elsewhere."""
    parent = e.get("parent_id")
    if plan.get("parent_id") != parent:
        return f"bootstrap.json parent_id {plan.get('parent_id')} is not envs.{plan.get('env')}.parent_id {parent}"
    steps = plan.get("steps")
    if not isinstance(steps, list) or not all(isinstance(s, dict) for s in steps):
        return "bootstrap.json steps is not a list of steps"
    names = [s.get("site") for s in steps]
    if len(set(names)) != len(names):
        return "bootstrap.json lists a site twice"
    for s in steps:
        conf = (e.get("sites") or {}).get(s.get("site"))
        if s.get("op") != "createsite" or conf is None or s.get("parent_id") != parent:
            return f"bootstrap.json step for {s.get('site')!r} is not a createsite of a site of this environment under {parent}"
    return None


def readback_state(rel: Path, plan: dict, step: dict, export: Any, e: dict) -> tuple[str, list[dict]]:
    """Classify one site of a multi-site release from its export: "applied" (live == payload), "not applied"
    (live == rollback file, or the site was not written since the plan) or "differs" (written, equals neither)."""
    site = step["site"]
    want = payload_model(rj(rel / step["payload_file"]), e, site)
    diffs = flat_diff(same_meta(logical(export, e), want), want)
    if not diffs:
        return "applied", []
    back_file = next((s["payload_file"] for s in plan["rollback"] if s["site"] == site), None)
    if back_file is None:
        raise Fail(f"plan.json has no rollback step for {site}")
    back = payload_model(rj(rel / back_file), e, site)
    if not flat_diff(same_meta(logical(export, e), back), back):
        return "not applied", diffs
    updated = site_data(export).get("UpdatedTime")
    if updated is not None and updated == step.get("expect_updated_time"):
        return "not applied", diffs
    return "differs", diffs


def readback_evidence(rel: Path, step: dict, export: Any, state: str) -> dict:
    """What `mark-applied` read for one site: the state, the digest of the live content a release manages and of the
    payload it was compared with. The export itself stays in .pls/exports (local, not in git)."""
    d = site_data(export)
    live = {k: d[k] for k in ("Title", "Body", "ReferenceType", "SiteSettings", "InheritPermission", "Permissions") if k in d}
    return {"state": state, "site_id": d.get("SiteId"), "live_updated_time": d.get("UpdatedTime"),
            "live_sha256": hashlib.sha256(json.dumps(live, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest(),
            "payload_sha256": hashlib.sha256((rel / step["payload_file"]).read_bytes()).hexdigest()}


def record_readback(rel: Path, plan: dict) -> None:
    """Write the plan after a read-back and bring apply-log.json in line with it: the log keeps the outcome of the
    apply (`status`) and gains the state the read-back established (`final_status`)."""
    wj(rel / "plan.json", plan)
    log = rel / "apply-log.json"
    if log.exists():
        doc = rj(log)
        if isinstance(doc, dict):
            wj(log, dict(doc, final_status=plan.get("status"), readback_at=_now(),
                         readback={s_: v["state"] for s_, v in (plan.get("readback_evidence") or {}).items()}))


def restore_readback(client, plan: dict, files: dict, e: dict, touched: list[str]) -> list[str]:
    """After a rollback: export every touched site and compare it with its rollback file. Returns problems."""
    rel_plan = {s["site"]: s for s in plan["rollback"]}
    bad = []
    for site in touched:
        step = rel_plan[site]
        try:
            live = client.export_site(step["site_id"])
            back = payload_model(files[step["payload_file"]], e, site)
            diffs = flat_diff(same_meta(logical(live, e), back), back)
        except HTTP.TransportError as ex:
            bad.append(f"read-back {site}: {ex}")
            continue
        except Exception as ex:                      # a malformed answer or file: whatever it raises, the sites after
            bad.append(f"read-back {site}: could not be compared ({type(ex).__name__}: {ex})")   # it are still read
            continue                                 # and the caller still records the recovery state
        if diffs:
            bad.append(f"read-back {site}: {len(diffs)} difference(s) from {step['payload_file']} after the restore")
    return bad


def records_shared_or_refuse(r: Path) -> None:
    """Before a write outside dev, and before its confirmation: every gate record is committed and on the branch's
    upstream (pls_records_shared, ADR-0014 TB-3). Checked once at the start, never between two writes: a record made
    by a parallel command must not stop a run half-way or a restore."""
    import pls_http as H
    import pls_records_shared as RS
    RS.FRAMEWORK = FRAMEWORK
    not_shared = RS.problem(r)
    if not_shared:
        raise H.TransportError(f"REFUSED: {not_shared} (ADR-0014 TB-3)")
    line = RS.checked_against(r)                     # the person sees which remote and commit were trusted
    if line:
        print(line)


def write_guard_now(r: Path, env: str, release: str, what: str = "applying") -> None:
    """The write guard, read again from the files before every site's write and every restore of `apply`, every
    `createsite` of `bootstrap` and every migration of `migrate`:
    role and allow_write (`assert_writable`) and, outside dev, the G4 record of the release. Anything that stops the
    check — an unreadable or changed environments.json, a missing record — is a TransportError: writing stops."""
    import pls_http as H
    try:
        e = env_conf(r, env)
    except (Fail, ValueError, OSError) as ex:
        raise H.TransportError(f"environments.json cannot be checked ({ex})")
    H.assert_writable(e, H.load_connection(r, env), env)
    pin_guard(r, e, env)
    if e.get("role") != "dev":
        try:
            GT.require(r, "G4", release, f"{what} in {env}")
        except (GT.GateError, Fail, ValueError, OSError) as ex:
            raise H.TransportError(str(ex))


_PIN_WARNED: set = set()


def pin_guard(r: Path, e: dict, env: str) -> None:
    """The framework running must be the version the project pinned (ADR-0022, team rollout phase 4): outside dev a
    difference refuses the write (TransportError); on dev it is a warning, once per run."""
    import pls_http as H
    bad = FP.problem(r, FRAMEWORK)
    if not bad:
        return
    if e.get("role") != "dev":
        raise H.TransportError(f"REFUSED: {bad} — writes to {env} run only the framework version the project pinned "
                               "(ADR-0022)")
    if bad not in _PIN_WARNED:
        _PIN_WARNED.add(bad)
        print(f"WARNING: {bad} — allowed on dev only")


def not_planned_message(release: str, plan: dict) -> str:
    """Refusal for a release that is no longer 'planned', with what the person does next: a release that started
    writing is read back (`pls mark-applied`), never applied again; any other one is replaced by a new plan."""
    st = plan.get("status")
    sites = plan.get("sites") if isinstance(plan.get("sites"), list) else []
    exports = " ".join(f"--export {s}=<file>" for s in sites) or "--export <site>=<file> …"
    if st in OPEN_STATES:
        return (f"{release} has status {st!r}, not 'planned' — it already wrote to the environment; do not apply it "
                f"again. Export every site of the release (pls export), then pls mark-applied {release} {exports} "
                f"records what each site holds.")
    return (f"{release} has status {st!r}, not 'planned' — a release plan is used once. For another change make a "
            f"new release plan (pls release-plan with a new id).")


def stale_site_message(release: str, site: str, site_id, env: str) -> str:
    """Refusal for a plan whose site id is not one this environment may write (ADR-0011), with the next action."""
    return (f"{release}: {site} → site {site_id} is not a site this release may write in {env} (stale plan, or a "
            f"shared site). Check envs.{env}.sites in environments.json, then make a new release plan "
            f"(pls release-plan with a new id).")


def apply_outcome_message(release: str, plan: dict, res: dict) -> str:
    """What happened and what the person does next, for every apply result except success."""
    st, site = res["status"], res.get("failed_site")
    exports = " ".join(f"--export {s}=<file>" for s in plan["sites"])
    if res.get("guard_stop"):
        written = res.get("touched") or []
        where = f"after the failed write of {site}" if res.get("guard_at") == "after" else f"before {site}"
        head = f"{release}: STOPPED {where} — the write guard no longer holds ({res['guard_stop']}); nothing more was written"
        if not written:
            return head + ". The release is still planned: fix the guard and run apply again."
        if st == "rolled-back":
            return (head + f" and no restore was sent, yet {', '.join(written)} read back equal to the rollback files: "
                    f"the environment holds the previous state. Make a new release plan (pls release-plan with a new id).")
        return (head + f" and {', '.join(written)} was NOT restored. Restore it from releases/{release}/rollback-<site>.json "
                f"(a person, in Pleasanter), then export every site and run pls mark-applied {release} {exports} to record "
                f"the state.")
    if st == "refused":
        return f"{release}: refused — nothing was written"
    if st == "rolled-back":
        return (f"{release}: ROLLED BACK after {site} failed — every touched site was restored and read back equal to "
                f"its rollback file. Fix the cause, then make a new release plan (pls release-plan with a new id).")
    if st == "uncertain":
        return (f"{release}: OUTCOME UNKNOWN — {site} got no answer and may or may not have been written; nothing was "
                f"restored. Do not re-run apply. Export every site of the release (pls export), then "
                f"pls mark-applied {release} {exports} records what each site holds.")
    if not res.get("failed_restores"):
        return (f"{release}: RECOVERY REQUIRED — {site} failed; every restore was accepted, but the check afterwards did not "
                f"pass (see read-back lines above). Export every site of the release and run pls mark-applied {release} "
                f"{exports} to record the state; restore from releases/{release}/rollback-<site>.json only a site that differs.")
    return (f"{release}: RECOVERY REQUIRED — {site} failed and the restore did not complete "
            f"({', '.join(res['failed_restores'])}). Restore those sites from "
            f"releases/{release}/rollback-<site>.json, then export every site and run pls mark-applied {release} {exports} "
            f"to record the state.")


def same_meta(live: dict, base: dict) -> dict:
    """Release payloads carry only ReferenceType/Body; compare meta on the keys the baseline has."""
    out = dict(live, meta={k: v for k, v in live["meta"].items() if k in base["meta"]})
    if base.get("permissions") is None:
        out.pop("permissions", None)   # permissions not managed in git for this site (opt-in)
    if base.get("title") is None:
        out.pop("title", None)         # git holds no title; a release payload does (environments.json)
    return out


def drift_report(r: Path, e: dict, env: str, site: str, export: Any, explicit: str | None) -> tuple[list[dict], str]:
    base, label = baseline(r, e, env, site, explicit)
    live = same_meta(logical(export, e), base)
    diffs = flat_diff(live, base)
    text = md_diff(diffs, labels(base) | labels(live), f"{env}/{site}: live vs baseline ({label})", "Baseline (last release)",
                   {"removed": f"only on {env} (live)", "added": "only in the baseline", "changed": "changed on live"})
    if diffs:
        rev = classify(diffs)
        text += (f"\n**Reverting this drift would be: {rev['classification']}.**"
                 + ("".join(f"\n- {x}" for x in rev["data_impacting"] + rev["permission_impacting"]))
                 + "\nResolve by accepting (fold into git + requirement) or reverting (via a release with its own gate); see D11.\n"
                 + ("A title lives in environments.json (envs.<env>.sites.<site>.title), not in config/: accept a title "
                    "change there.\n" if any(d["path"] == "title" for d in diffs) else ""))
    return diffs, text


# ---------------------------------------------------------------- multi-site release plan (A3)

def site_deps(model: dict, site: str, known: set) -> set:
    """Sites this site's desired state references (${site:x} in settings or scripts)."""
    blob = json.dumps(model, ensure_ascii=False)
    return {m.group(2) for m in REF_RE.finditer(blob) if m.group(1) == "site" and m.group(2) in known and m.group(2) != site}


def order_sites(deps: dict) -> tuple[list, list]:
    """Topological order, referenced sites first (ties by name). Returns (order, sites in a cycle).
    Sites in a cycle are appended by name: all sites already exist, so updatesite order only matters
    for readability of the failure point and for rollback order, not for ID resolution."""
    pending = {k: set(v) & set(deps) for k, v in deps.items()}
    order = []
    while True:
        ready = sorted(k for k, v in pending.items() if not v)
        if not ready:
            break
        for k in ready:
            order.append(k)
            del pending[k]
        for v in pending.values():
            v.difference_update(ready)
    cyc = sorted(pending)
    return order + cyc, cyc


SEVERITY = ["config-only", "permission-impacting", "data-impacting"]
MIGRATION_FILES = ("migration.json", "backup", "dry-run.md")


def migration_problems(r: Path, migs: Any) -> list[str]:
    """Accepts one folder or a list (a release may carry several migrations)."""
    if isinstance(migs, (list, tuple)):
        return [p for m in migs for p in _migration_problems(r, m)] if migs else _migration_problems(r, None)
    return _migration_problems(r, migs)


def _migration_problems(r: Path, mig: str | None) -> list[str]:
    """Data-impacting gate (ADR-0004): a migration folder with the conversion (migration.json: site, keys,
    bulkupsert data or mapping), the backup of the affected records taken before (folder `backup/`,
    exported with the runner's backupRecords) and the log of a dry run on a copy (dry-run.md)."""
    if mig is None:
        return ["data-impacting change without --migration DIR (ADR-0004)"]
    if not mig:
        return ["--migration names no folder (empty value)"]
    d = (r / mig) if not Path(mig).is_absolute() else Path(mig)
    try:
        doc = MI.read_file(r, mig)
    except MI.MigrateError:
        doc = None                                   # reported below with the JSON error
    if NC.declared(doc):                             # no value is converted: nothing to dry-run, the design is the decision
        out = [f"{mig}/{f} is missing" for f in ("backup",) if not (d / f).exists()] + NC.problems(r, mig, doc)
    else:
        out = [f"{mig}/{f} is missing" for f in MIGRATION_FILES if not (d / f).exists()]
    if (d / "backup").is_dir() and not any(f for f in (d / "backup").iterdir() if not f.name.startswith(".")):
        out.append(f"{mig}/backup/ is empty")
    if (d / "migration.json").exists() and not NC.declared(doc):
        try:
            m = rj(d / "migration.json")
            # nothing-to-convert (empty site): no keys or rollback data exist; migrate checks emptiness live
            for k in (("site",) if MI.is_nothing_to_convert(m) else ("site", "keys", "rollback")):
                if k not in m:
                    out.append(f"{mig}/migration.json lacks '{k}'")
        except json.JSONDecodeError as ex:
            out.append(f"{mig}/migration.json is not JSON: {ex}")
    return out


def nothing_to_convert_problems(r: Path, migs: Any, impacted: set, role: str | None) -> list[str]:
    """A nothing-to-convert folder (ADR-0004) is allowed only for a site of the release with a data-impacting change,
    and never for production: there `pls migrate` / `apply` do not run, so its emptiness check would never run."""
    out = []
    for mig in MI.dirs({"migration": migs}):
        try:
            m = MI.read_nothing_to_convert(r, mig)
        except MI.MigrateError as ex:
            out.append(str(ex))
            continue
        if m is None:
            continue
        if role == "prod":
            out.append(f"{mig}: a nothing-to-convert migration is not allowed for production (its emptiness check runs only "
                       "through pls migrate / apply) — prepare a full migration with keys, data and rollback")
        elif not isinstance(m.get("site"), str):
            out.append(f"{mig}/migration.json: 'site' (logical site name) is missing or not a name")
        elif m.get("site") not in impacted:
            out.append(f"{mig}: nothing to convert names site {m.get('site')!r}, which has no data-impacting change in this release")
    return out


def no_conversion_problems(r: Path, migs: Any, impacted: set, role: str | None) -> list[str]:
    """Release-wide checks of `no_conversion` folders (ADR-0004); an unreadable folder is a problem, never skipped."""
    folders, out = [], []
    for mig in MI.dirs({"migration": migs}):
        try:
            folders.append((mig, MI.read_file(r, mig)))
        except MI.MigrateError as ex:
            out.append(str(ex))
    return out + NC.plan_problems(r, folders, impacted, role)


def planned_no_conversion_problems(r: Path, plan: dict, role: str | None) -> list[str]:
    """The same checks again before `migrate` and `apply`, against the classification in plan.json: a folder edited
    after the plan must still cover every data-impacting site. A site without a classification counts as not impacted,
    which refuses a folder naming it."""
    cls = {s: v.get("classification") for s, v in (plan.get("per_site") or {}).items() if isinstance(v, dict)}
    return no_conversion_problems(r, plan.get("migration"), {s for s, c in cls.items() if isinstance(c, dict)
                                                             and c.get("classification") == "data-impacting"}, role)


def first_release_of_new_site(c: dict) -> None:
    """A classification on the first release of a new site: its data-impacting items become notes, and so do their
    rule ids (ADR-0007; ADR-0029 rules)."""
    c["new_site_notes"] = [f"{x} — not applicable: first release of a new site (ADR-0007)" for x in c["data_impacting"]]
    c["data_impacting"] = []
    c["rules"] = [x for x in c.get("rules", []) if x["class"] != "data-impacting"]
    c["classification"] = "permission-impacting" if c["permission_impacting"] else "config-only"


def live_only_in_git_refusal(site: str, git: dict) -> str | None:
    """L-SEC-01 before anything reaches releases/: the payload drops the mail address settings (ADR-0010), but the
    raw diff is built from config/, so a hand-typed copy would land in a committed release file and show as a change
    that is never deployed."""
    found = [k for k in HTTP.LIVE_ONLY_KEYS if k in (git.get("settings") or {})]
    if not found:
        return None
    return (f"{site}: REFUSED — L-SEC-01 config/{site}/site.json holds {', '.join(found)} (customer mail addresses, kept "
            "out of git, ADR-0010) — nothing written to releases/. Remove them from site.json; every pls apply keeps the "
            "values the site holds")


def plan_site(r: Path, e: dict, env: str, site: str, export: Any, accept_drift: str | None,
              accept_unverified: str | None = None) -> tuple[bool, list, dict]:
    """All pre-deploy checks for one site. Returns (ok, messages, result)."""
    msgs = []
    live = logical(export, e)
    git = read_tree(r / "config" / site)
    refusal = live_only_in_git_refusal(site, git)
    if refusal:
        return False, [refusal], {}
    scope = SC.site_findings(live["settings"] | live["scripts"], git["settings"] | git["scripts"])
    raw_live = site_data(export).get("SiteSettings") or {}       # logical() drops the live-only keys; pls still sends them
    # all live-only keys are verified today (KB D47); the guard stays for a key added to LIVE_ONLY_KEYS later
    scope = sorted(set(scope) | {f"{k} (no round-trip evidence; kept from the live site on every write)"
                                 for k in HTTP.LIVE_ONLY_KEYS if k in raw_live and k not in SC.VERIFIED_KEYS})
    held = [k for k in HTTP.LIVE_ONLY_KEYS if k in raw_live]
    if held:
        msgs.append(f"NOTE {site}: the site holds {', '.join(held)} (kept out of git, ADR-0010): pls apply keeps them; a "
                    "browser-runner or hand-applied payload file erases them (TD-59); a production package's checklist "
                    "copies them (TD-60)")
    if scope and not accept_unverified:
        return False, [f"SCOPE {site}: {x}" for x in scope] + [
            f"{site}: REFUSED — components without round-trip evidence (ADR-0001); updatesite could change or drop them (D4). "
            "Probe them on a copy in dev, or pass --accept-unverified <decision record>"], {}
    drift_note = "no applied release recorded: first release, drift not checkable"
    if releases_for(r, env, site, "applied"):
        ddiffs, dtext = drift_report(r, e, env, site, export, None)
        if ddiffs and not accept_drift:
            return False, [dtext, f"{site}: REFUSED — the environment drifted from its last release (I2, D11)"], {}
        drift_note = "clean" if not ddiffs else f"drift accepted by {accept_drift}"
    ledger_p = r / "design/slot-ledger.json"
    if not ledger_p.exists():
        return False, [f"{site}: REFUSED — design/slot-ledger.json is missing (A2)"], {}
    coll = slot_collisions(live["settings"], git["settings"], rj(ledger_p).get(site, {}))
    if coll:
        return False, [f"SLOT {c['kind']:15} {site}: {c['msg']}" for c in coll] + [f"{site}: REFUSED — column-slot check failed (A2)"], {}
    live_site = site_data(export)
    new = payload(git, e, site)
    missing = sorted(set(live_site["SiteSettings"]) - set(new["SiteSettings"]) - {"ServerScripts", "Scripts", "Styles", "Htmls"}
                     - set(HTTP.LIVE_ONLY_KEYS))
    if missing:
        return False, [f"{site}: REFUSED — L-DEP-01 payload misses {missing}"], {}
    rollback = {k: without_live_only(live_site[k]) if k == "SiteSettings" else live_site[k]
                for k in ("Title", "Body", "ReferenceType", "SiteSettings")
                + (("InheritPermission", "Permissions") if "Permissions" in new or "InheritPermission" in new else ())
                if k in live_site}
    found = {part: secrets_in(obj) for part, obj in (("payload (config/)", new), ("rollback (live)", rollback))}
    if any(found.values()):
        return False, [f"{site}: REFUSED — L-SEC-01 secret-like values in the " + "; ".join(
            f"{part}: {', '.join(n)}" for part, n in found.items() if n) + " — nothing written to releases/. Secrets must "
            "not reach git (I7, ADR-0005): move them out of the configuration (and out of the live site), then plan again"
            + (f". {SF.HINT}" if {n for v in found.values() for n in v} & SF.NAMES else "")], {}
    diffs = flat_diff(same_meta(live, git), git)
    snap = json.dumps(export, ensure_ascii=False, sort_keys=True)
    return True, msgs, {
        "site_id": e["sites"][site]["id"], "changes": len(diffs), "classification": classify(diffs),
        "snapshot_sha256": hashlib.sha256(snap.encode()).hexdigest(),
        "snapshot_updated_time": live_site.get("UpdatedTime"),
        "checks": {"L-DEP-01_complete_payload": True, "drift_vs_last_release": drift_note, "slot_collisions": "clean",
                   "scope": "verified" if not scope else {
                       "accepted_by": accept_unverified, "unverified": scope,
                       "record_sha256": hashlib.sha256(Path(accept_unverified).read_bytes()).hexdigest()}},
        "payload": new,
        "rollback": rollback,
        "raw_diff": md_diff(diffs, labels(git) | labels(live), f"{env}/{site}: live (before) vs git (after)"),
        "deps": site_deps(git, site, set(e["sites"])),
        "side_effects": SE.changed_mail_elements(live["settings"], git["settings"]),
    }


def summarize_scope(site: str, msgs: list[str], top: int = 5) -> list[str]:
    """`--summary` of the scope refusal: one line per site (count and the first names) instead of one line per
    component; every other message is kept as it is, and the full list is one command away (without --summary)."""
    prefix = f"SCOPE {site}: "
    names = list(dict.fromkeys(re.sub(r" \(no round-trip evidence[^)]*\)$", "", m[len(prefix):])
                               for m in msgs if m.startswith(prefix)))
    if not names:
        return msgs
    line = (f"SCOPE {site}: {len(names)} component(s) without round-trip evidence: {', '.join(names[:top])}"
            f"{' …' if len(names) > top else ''} (all of them: run again without --summary)")
    return [line] + [m for m in msgs if not m.startswith(prefix)]


def release_plan(r: Path, env: str, release: str, exports: dict, accept_drift: str | None, migration: str | None = None,
                 accept_unverified: str | None = None, summary: bool = False) -> int:
    need_onboarding(r, "release-plan")
    e = env_conf(r, env)
    if (r / "releases" / release / "plan.json").exists():
        raise Fail(f"releases/{release}/plan.json exists — a release id is used once; choose the next id (S3)")
    if accept_drift and not Path(accept_drift).is_file():
        raise Fail(f"--accept-drift must name the drift decision record (file not found: {accept_drift})")
    if accept_unverified and not Path(accept_unverified).is_file():
        raise Fail(f"--accept-unverified must name the decision record (file not found: {accept_unverified})")
    if e.get("role") == "prod":
        print("note: production plans are executed by the customer-side runner (ADR-0003)")
    gate_error = None                                  # reported together with every other refusal reason
    if e.get("role") != "dev":
        try:
            GT.require(r, "G3", release, f"a release plan for {env}")
            g3_env = (GT.latest(r, "G3", release=release) or {}).get("env")
            if g3_env and g3_env != env:      # the build was compared with the designs for another target
                raise GT.GateError(f"the G3 approval of {release} compared the build for {g3_env}, not {env} — "
                                   f"record G3 again with --env {env}")
        except GT.GateError as ex:
            gate_error = str(ex)
    results, failed = {}, False
    for site, path in sorted(exports.items()):
        if site not in e["sites"]:
            raise Fail(f"site '{site}' is not in environments.json for {env}")
        conf = e["sites"][site]
        if conf.get("shared_from") or (e.get("sandbox_of") and not conf.get("sandbox")):
            raise Fail(f"{env}/{site} points to the {conf.get('shared_from') or e.get('sandbox_of')} site (shared, read only) — "
                       "a sandbox deploys only its own copies (ADR-0011)")
        ok, msgs, res = plan_site(r, e, env, site, rj(Path(path)), accept_drift, accept_unverified)
        shared = shared_write_refusals(e, env, site, read_tree(r / "config" / site))
        for m in (summarize_scope(site, msgs) if summary else msgs) + shared:
            print(m)
        failed |= not ok or bool(shared)
        results[site] = res
    jobs_now: dict = {}
    try:                                               # scheduled scripts travel with every release of the env (ADR-0012)
        SE.declared_jobs(r)                            # layout checked for every env, sandboxes included
        if not e.get("sandbox_of"):
            jobs_now = rendered_jobs(r, e)
    except (ValueError, Fail) as ex:
        print(f"JOBS {SE.JOBS_DIR.as_posix()}: {ex} (ADR-0012)")
        failed = True
    if gate_error:
        print(f"GATE {gate_error}")
    if failed or gate_error:
        print("release plan REFUSED: no files written")
        return 1
    fresh = new_sites(r, env)
    for s_, res in results.items():
        c = res["classification"]
        # First release of a site created by a bootstrap (ADR-0007): no records can predate it, and a summary
        # whose destination is also new has no existing values to recalculate (D16). Kept as notes, not gates.
        if s_ in fresh and c["data_impacting"] and all(d in fresh for d in res["deps"]):
            first_release_of_new_site(c)
    order, cyc = order_sites({s: res["deps"] for s, res in results.items()})
    rel = r / "releases" / release
    worst = max((res["classification"]["classification"] for res in results.values()), key=SEVERITY.index)
    if worst == "data-impacting":
        probs = migration_problems(r, migration)
        if probs:
            for s_, res in results.items():
                for x in res["classification"]["data_impacting"]:
                    print(f"DATA {s_}: {x}")
            for x in probs:
                print(f"MIGRATION {x}")
            print("release plan REFUSED: data-impacting change needs a migration (ADR-0004); no files written")
            return 1
    elif migration:                                    # a data load without a data-impacting config change (e.g. the first
        probs = migration_problems(r, migration)       # master load into a new site): same folder checks, and the folder is
        if probs:                                      # kept in the plan, never dropped silently
            for x in probs:
                print(f"MIGRATION {x}")
            print("release plan REFUSED: the --migration folder is incomplete (ADR-0004); no files written")
            return 1
    ntc = nothing_to_convert_problems(r, migration, {s for s, res in results.items()
                                                     if res["classification"]["classification"] == "data-impacting"}, e.get("role"))
    if ntc:
        for x in ntc:
            print(f"MIGRATION {x}")
        print("release plan REFUSED: nothing-to-convert migration not allowed here (ADR-0004); no files written")
        return 1
    nc = no_conversion_problems(r, migration, {s for s, res in results.items()
                                               if res["classification"]["classification"] == "data-impacting"}, e.get("role"))
    if nc:
        for x in nc:
            print(f"MIGRATION {x}")
        print("release plan REFUSED: no_conversion migration not allowed here (ADR-0004); no files written")
        return 1
    per_site = {}
    for s in order:
        res = results[s]
        wj(rel / f"payload-{s}.json", res["payload"])
        wj(rel / f"rollback-{s}.json", res["rollback"])
        (rel / f"raw-diff-{s}.md").write_text(res["raw_diff"], encoding="utf-8", newline="\n")
        per_site[s] = {k: res[k] for k in ("site_id", "changes", "classification", "snapshot_sha256", "snapshot_updated_time", "checks",
                                           "side_effects")}
        for x in res["side_effects"]:
            print(f"MAIL {s}: {x}")
        per_site[s].update(payload_file=f"payload-{s}.json", rollback_file=f"rollback-{s}.json", depends_on=sorted(res["deps"] & set(results)))
    plan = {
        "release": release, "env": env, "env_role": e.get("role"), "status": "planned", "sites": order,
        "classification": worst, "dependency_cycle": cyc, "per_site": per_site,
        "steps": [{"op": "updatesite", "site": s, "site_id": per_site[s]["site_id"], "payload_file": per_site[s]["payload_file"],
                   "expect_updated_time": per_site[s]["snapshot_updated_time"]} for s in order],
        "rollback": [{"op": "updatesite", "site": s, "site_id": per_site[s]["site_id"], "payload_file": per_site[s]["rollback_file"]}
                     for s in reversed(order)],
        "on_failure": "stop; restore every site already touched (including the failing one) from its rollback payload, in reverse order",
        "preflight": "every site's UpdatedTime must equal expect_updated_time, otherwise nothing is applied",
        "migration": migration or None,
        "version_check": version_check(r, env),
    }
    if e.get("sandbox_of"):                            # the tenant is the base env's: a sandbox never deploys jobs (ADR-0011)
        jobs_changed: list[str] = []
        plan["jobs"] = {"fingerprints": None, "changed": [], "deploy": None, "manual_step": None,
                        "note": f"sandbox: scheduled scripts are tenant-wide; they are deployed through {e['sandbox_of']} releases only"}
    else:
        fps = SE.fingerprints(jobs_now)
        jobs_changed = SE.changed_jobs(last_applied_jobs(r, env), fps)
        plan["jobs"] = {"fingerprints": fps, "changed": jobs_changed, "deploy": "manual" if jobs_changed else None,
                        "manual_step": SE.manual_job_step(env, jobs_changed, release)}
        if jobs_changed:                               # what the operator copies into the tenant, resolved for this env
            jd = rel / "scheduled-scripts"
            jd.mkdir(parents=True, exist_ok=True)
            for n, j in jobs_now.items():
                if j["body"] is not None:
                    (jd / f"{n}.js").write_bytes(j["body"].encode("utf-8"))
            wj(jd / SE.JOBS_INDEX, [j["entry"] for j in jobs_now.values() if j["entry"] is not None])
    for x in plan["version_check"]["differences"]:
        print(f"VERSION {x}")
    wj(rel / "plan.json", plan)
    for x in jobs_changed:
        print(f"JOB {x}")
    if plan["jobs"]["manual_step"]:
        print(plan["jobs"]["manual_step"])
    if e.get("role") != "prod":
        eff = env_effects(r, e)
        if any(per_site[s]["side_effects"] for s in order) and eff["mail"] == "unknown":
            print(f"note: envs.{env}.side_effects.mail is 'unknown' — `pls apply` will refuse this release until a person records it (ADR-0010)")
        if jobs_changed and eff["jobs"] == "unknown":
            print(f"note: envs.{env}.side_effects.jobs is 'unknown' — `pls apply` will refuse this release until a person records it (ADR-0010)")
    LG.record_metric(sites=len(order), changes=sum(p["changes"] for p in per_site.values()), classification=worst)
    (rel / "diff-report.operator.md").write_text(
        RP.operator_report(plan, {n: c.get("title") or n for n, c in e["sites"].items()}), encoding="utf-8", newline="\n")
    print(f"release plan written to releases/{release}/ — order: {' → '.join(order)}"
          + (f" (cycle: {cyc})" if cyc else "") + f"; {sum(p['changes'] for p in per_site.values())} change(s), {worst}")
    return 0


def version_check(r: Path, env: str, tested_env: str = "dev") -> dict:
    """Version of the target vs the environment releases are tested on (ADR-0009). Shown at G4, never a refusal."""
    all_envs = envs(r)["envs"]
    target, tested = all_envs.get(env, {}).get("pleasanter"), all_envs.get(tested_env, {}).get("pleasanter")
    if env != tested_env:
        diffs = PV.compare(target, tested, env, tested_env)
    elif not target:
        diffs = [f"version of {env} not recorded — run `pls version --env {env}` (ADR-0009)"]
    elif target.get("app") in (None, PV.UNKNOWN):
        diffs = [f"application version not known for {env} — record it with `pls version --env {env} --app …` (ADR-0009)"]
    else:
        diffs = []
    labels = {e_: (v_ or {}).get("app") for e_, v_ in ((tested_env, tested), (env, target))}
    kb, lines = kb_check(labels)
    return {"target": target, "tested_on": {tested_env: tested}, "differences": diffs + lines, "kb_unverified": kb}


def kb_check(labels: dict) -> tuple[dict, list[str]]:
    """KB entries not verified on the application version of each environment (ADR-0009 point 5)."""
    f = FRAMEWORK / "skills" / "pls-kb-pleasanter" / "references" / "probes" / "index.json"
    try:
        return PV.kb_lines(rj(f), labels)
    except ValueError as ex:                           # BadFile included: say so, never treat the version as verified
        return {}, [f"knowledge base index not readable ({ex}) — which entries are verified on these versions is unknown"]


def _adopted(r: Path, site: str) -> bool:
    """True when the site came into the project through `pls adopt` (an adoption record exists in any env)."""
    for p in (r / "releases").glob("A-*/plan.json") if (r / "releases").exists() else []:
        plan = load_plan(p)
        if plan.get("kind") == "adopt" and site in (plan.get("sites") or []):
            return True
    return False


def adopt_package(r: Path, a) -> int:
    """Adopt every site of a UI site package in one run (read only: one getsite per site). Names come from the
    project (same title on another environment) or from the person's --names file; nothing is adopted while a site
    has no name. Referenced sites first; a site that fails (e.g. a secret) does not stop the others; configs created
    in this run are re-mapped at the end, so references between them resolve."""
    import contextlib
    import io
    try:
        pkg = json.loads(Path(a.package).read_text(encoding="utf-8-sig"))
        names = json.loads(Path(a.names).read_text(encoding="utf-8-sig")) if a.names else {}
    except (OSError, ValueError) as ex:
        raise Fail(f"cannot read the package or the names file: {ex}")
    ev = rj(r / "environments.json")
    known: dict[str, set[str]] = {}
    for ec in ev["envs"].values():
        for n, c in (ec.get("sites") or {}).items():
            if c.get("title"):
                known.setdefault(c["title"], set()).add(n)
    plan = AD.package_plan(pkg, known, names)
    for sid, title in plan["missing"]:
        print(f"NAME NEEDED  {sid}  {title}")
    if plan["missing"]:
        print(f"{len(plan['missing'])} site(s) without a logical name — nothing adopted. A person names them in a JSON "
              'file {"<site id or title>": "<name>" | null} (null skips the site) and passes it with --names')
        LG.record_metric(missing_names=len(plan["missing"]))
        return 1
    env_conf(r, a.env)
    _, _, c = _client(r, a.env)
    registered = {n: conf.get("id") for n, conf in (ev["envs"][a.env].get("sites") or {}).items()}
    today, created, done, failed = datetime.now().astimezone().date().isoformat(), [], [], []
    for sid, name, title in plan["order"]:
        if registered.get(name) == sid:
            print(f"already   {sid:>7}  {name:24} {title}")
            continue
        try:
            adopt_check_name(name)
            exp = c.export_site(sid)                                  # the only call to Pleasanter: getsite (read)
            stamp = _stamp()
            out = r / ".pls" / "exports" / f"{a.env}-{name}-adopt-{stamp}.json"
            wj(out, exp)
            new = not (r / "config" / name / "site.json").exists()
            with contextlib.redirect_stdout(io.StringIO()):
                adopt(r, a.env, name, exp, today, stamp)
            if new:
                created.append((name, out))
            done.append(name)
            print(f"adopted   {sid:>7}  {name:24} {title}{'' if new else '  (id registered; config exists)'}")
        except Exception as ex:                                       # noqa: BLE001 — one site never stops the others
            failed.append(name)
            print(f"FAILED    {sid:>7}  {name:24} {title}: {(str(ex) or type(ex).__name__).splitlines()[0][:160]}")
    for sid, title in plan["skipped"]:
        print(f"skipped   {sid:>7}  {'(null in --names)':24} {title}")
    for name, out in created:                                         # every id is known now: map references again
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                unpack(r, a.env, out, name)                           # adopt wrote this folder in this run
                ok = main(["canon", "--site", name]) == 0
        except Exception:                                             # noqa: BLE001
            ok = False
        if not ok:                                                    # a rerun prints "already": say how to finish
            failed.append(name)
            print(f"REMAP FAILED  {name}: run `pls unpack {out.relative_to(r).as_posix()} --env {a.env} --site {name}` "
                  f"then `pls canon --site {name}`")
    LG.record_metric(adopted=len(done), failed=len(failed), skipped=len(plan["skipped"]), remapped=len(created))
    print(f"{len(done)} adopted, {len(failed)} failed, {len(plan['skipped'])} skipped — reports in ops/adopt/; "
          f"read only, nothing written to Pleasanter")
    return 1 if failed else 0


def adopt_check_name(name: str) -> None:
    if not AD.SAFE_NAME.fullmatch(name):
        raise Fail(f"--name {name!r}: use a stable lower-case logical name (letters, digits, - and _)")


def adopt(r: Path, env: str, name: str, export: dict, today: str, stamp: str) -> int:
    """Local side of `pls adopt` (the export was read by one getsite). Never overwrites anything.
    First adoption of a name: config, ledger, adoption record, report, then environments.json (last, so a failure
    leaves nothing registered; files this run created are removed). Same name on another environment that has no id
    for it yet: only the id, that environment's adoption record and a report of how it differs from config/."""
    adopt_check_name(name)
    ev = rj(r / "environments.json")
    if env not in ev["envs"]:
        raise Fail(f"environment '{env}' is not in environments.json")
    d = site_data(export)
    sid = int(d["SiteId"])
    e = ev["envs"][env]
    known = e.setdefault("sites", {})
    for env_name, ec in ev["envs"].items():
        for other, conf in (ec.get("sites") or {}).items():
            if conf.get("id") == sid and (other != name or env_name == env):
                raise Fail(f"site {sid} is already registered as '{other}' in {env_name}")
    managed = name in (ev.get("managed_sites") or [])
    has_config = (r / "config" / name / "site.json").exists()
    second_env = managed and has_config and not (known.get(name) or {}).get("id")
    if not second_env and (managed or has_config or name in known):
        raise Fail(f"'{name}' is already in this project — adopt never overwrites; choose another name")
    ledger_p = r / "design" / "slot-ledger.json"
    ledger = rj(ledger_p) if ledger_p.exists() else {}
    if not second_env and name in ledger:
        raise Fail(f"design/slot-ledger.json already has '{name}'")

    # ---- compute everything before writing anything
    e_new = copy.deepcopy(e)
    e_new["sites"][name] = {"id": sid, "title": d.get("Title")}
    model = logical(export, e_new)
    model["settings"] = canonicalize(model["settings"])
    ss = d.get("SiteSettings") or {}
    refuse_secrets({k: d[k] for k in ("Title", "Body", "SiteSettings") if k in d}, f"site {sid}",
                   "move them out of the site configuration (and its title / description) first, then adopt")
    placed = slots_in_use({k: v for k, v in ss.items() if k != "FilterColumns"})
    entries = AD.slot_entries(slots_in_use(ss), today, set(slots_in_use(ss)) - set(placed))
    nf = sum(1 for v in entries.values() if v.get("placement") == "filter-only")
    rel = f"A-{stamp}-{env}-{name}"
    payload_a = {k: without_live_only(d.get(k) or {}) if k == "SiteSettings" else d.get(k)
                 for k in ("Title", "Body", "ReferenceType", "SiteSettings")}
    plan_a = {"release": rel, "env": env, "status": "applied", "kind": "adopt", "sites": [name],
              "applied_at": datetime.now().astimezone().isoformat(timespec="seconds"),
              "per_site": {name: {"site_id": sid, "payload_file": f"payload-{name}.json"}},
              "note": "adoption record: the state found on the environment — a drift baseline, not a release (no gate)"}
    ids_all = {str(v["id"]): k for k, v in e_new["sites"].items() if v.get("id")}
    raw_scripts = {k: ss.get(k) or [] for k in SCRIPT_KINDS}
    perms = model.get("permissions") or {}
    principals = AD.raw_principals(perms) + [
        f"{label} {key}: {x}" for label, p in acl_items(model["settings"])
        for key, _ in ACL_KEYS for x in (p.get(key) if isinstance(p.get(key), list) else [])
        if not str(x).startswith("${principal:") and not acl_fixed(key, x)]
    if perms and not str(perms.get("inherit", "")).startswith("${site:"):
        principals.insert(0, f"permissions inherited from site {perms.get('inherit')} (not managed) — L-PERM-01")
    decided = AR.ladder_decided(r)                              # L-LAD-01: a reviewed as-is counts only via its record
    undecided = [it.get("Name") or f"(no name, Id {it.get('Id')})" for it in ss.get("ServerScripts") or []
                 if not it.get("Shared") and not decided(it.get("Name"), name)]
    counts = {"slots used": len(entries) - nf, "slots only in filters": nf}
    counts |= {k: len(ss.get(k) or []) for k in ("Columns", "Processes", "Views", "Notifications", "Reminders", "Summaries",
                                                  "Links", "ServerScripts", "Scripts", "Styles", "Htmls", "DashboardParts")}
    extra = {
        "Literal mail addresses (L-MAIL-01)": [f"{p}: {a}" for p, a in SE.literal_addresses(ss)],
        "Processes with no View object (L-PRC-01, D21: API and record screen fail)": unconditioned_processes(ss, True),
        "Processes whose View has no filter (they work; the button shows in every record of their CurrentStatus — review)":
            [x for x in unconditioned_processes(ss) if x not in unconditioned_processes(ss, True)],
        "Numbers equal to a site id inside script bodies (written as a site id → ${site:x}; POSSIBLE lines stay as written)": AD.script_id_uses(raw_scripts, ids_all),
    }
    if second_env:
        git = read_tree(r / "config" / name)
        dd = flat_diff(git["settings"] | git["scripts"], model["settings"] | model["scripts"])
        extra[f"Differences from config/{name} (this environment vs git)"] = [
            f"{x['path']}: {short(x.get('before'))} → {short(x.get('after'))}" for x in dd[:40]] + (
            [f"… {len(dd) - 40} more"] if len(dd) > 40 else [])
    text = AD.report(name, env, sid, d.get("Title", ""), d.get("ReferenceType", ""), counts, SC.unverified(ss),
                     sorted(AD.referenced_sites(ss) - {v.get("id") for v in e_new["sites"].values() if v.get("id")}),
                     principals, undecided, f"releases/{rel}/", today, extra)

    # ---- write; environments.json last; on failure remove what this run created
    created: list[Path] = []
    ledger_before = ledger_p.read_text(encoding="utf-8") if ledger_p.exists() else None
    try:
        if not second_env:
            created.append(r / "config" / name)
            write_tree(model, r / "config" / name)
            ledger[name] = entries
            wj(ledger_p, ledger)
        created.append(r / "releases" / rel)
        wj(r / "releases" / rel / f"payload-{name}.json", payload_a)
        wj(r / "releases" / rel / "plan.json", plan_a)
        out = r / "ops" / "adopt" / f"{today}-{env}-{name}.md"
        created.append(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")
        ev["envs"][env] = e_new
        if not managed:
            ev.setdefault("managed_sites", []).append(name)
        wj(r / "environments.json", ev)
    except Exception:
        import shutil
        for p in created:
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
        if ledger_before is None:
            ledger_p.unlink(missing_ok=True)
        else:
            ledger_p.write_text(ledger_before, encoding="utf-8", newline="\n")
        raise
    n_sus = sum(1 for x in extra["Numbers equal to a site id inside script bodies (written as a site id → ${site:x}; POSSIBLE lines stay as written)"] if x.startswith("POSSIBLE"))
    print(f"adopted site {sid} as '{name}' ({d.get('ReferenceType')}) from {env} — read only; nothing written to Pleasanter")
    if second_env:
        print(f"  second environment: id registered, config/{name} unchanged; "
              f"{len(extra[f'Differences from config/{name} (this environment vs git)'])} difference line(s) in the report")
    else:
        print(f"  config/{name}/, slot ledger: {len(entries) - nf} slot(s) defined or placed + {nf} only in the filter list "
              f"(zone customer)")
    print(f"  record releases/{rel}/ (drift baseline, not a release)")
    print(f"  findings: {len(SC.unverified(ss))} unverified component(s), {len(principals)} unmapped principal(s), "
          f"{len(undecided)} server script(s) without a decision, {n_sus} possible site id(s) in scripts kept as written (pls refs)")
    print(f"  report: {out.relative_to(r)}")
    return 0


def load_source(r: Path, env: str, path: str, site: str) -> tuple[dict, dict]:
    """(logical model, info) of one comparison source: `git` (config/<site>), a getsite export or a site package."""
    if path == "git":
        model = read_tree(r / "config" / site)
        model["settings"] = canonicalize(model["settings"])       # same form as the exports below (D8)
        return model, {"missing": [], "label": "git"}
    e = env_conf(r, env)
    info = {"missing": [], "label": f"{env}:{Path(path).name}"}
    try:
        doc = rj(Path(path))
        if CMP.is_package(doc):
            doc, pinfo = CMP.from_package(doc, (e["sites"].get(site) or {}).get("id"))
            info |= pinfo
        model = logical(doc, e)
    except (OSError, ValueError, TypeError, KeyError) as ex:
        raise Fail(f"--source {env}={path}: {ex}")
    model["settings"] = canonicalize(model["settings"])
    return model, info


def env_compare(r: Path, site: str, sources: list[str], today: str) -> int:
    """Compare every source with the first one after mapping ids to logical names (read-only, local files)."""
    if len(sources) < 2:
        raise Fail("give at least two --source ENV=FILE (or --source git)")
    loaded = []
    for s_ in sources:
        env, _, path = s_.partition("=") if s_ != "git" else ("", "", "git")
        if s_ != "git" and (not path or path == "git"):
            raise Fail(f"--source {s_!r}: use ENV=FILE, or git on its own")
        loaded.append(load_source(r, env, path, site))
    (m0, i0), rows, notes = loaded[0], [], []
    values = {str(v) for _, ec in envs(r)["envs"].items() for v in (ec.get("values") or {}).values()}
    for m, info in loaded:
        if info.get("site"):
            notes.append(f"{info['label']}: package site {info['site']}")
        if info.get("app"):
            notes.append(f"{info['label']}: site package of Pleasanter {info['app']} ({info.get('package_time')})")
        if info.get("missing"):
            notes.append(f"{info['label']}: package exported without {', '.join(info['missing'])}")
    for m, info in loaded[1:]:
        missing = i0.get("missing", []) + info.get("missing", [])
        perms = m0.get("permissions") is not None and m.get("permissions") is not None and "permissions" not in missing
        if not perms:
            notes.append(f"{i0['label']} → {info['label']}: permissions not compared (one side has none)")
        for d_ in flat_diff(CMP.comparable(m0, perms), CMP.comparable(m, perms)):
            rows.append(d_ | {"pair": f"{i0['label']} → {info['label']}", "class": CMP.classify(d_, missing, values)})
    found = {info["label"]: secrets_in(m) for m, info in loaded}
    if any(found.values()):                              # the report quotes values: L-SEC-01 before it is written (I7)
        raise Fail(f"{site}: secret-like values in " + "; ".join(f"{k}: {', '.join(v)}" for k, v in found.items() if v)
                   + " — no report written. Secrets must not reach git (I7, ADR-0005): remove them from that "
                   "environment's site configuration (or from config/), then compare again" + (
                       f". {SF.HINT}" if {n for v in found.values() for n in v} & SF.NAMES else ""))
    out = r / "ops" / "env-compare" / f"{today}-{datetime.now():%H%M%S}-{site}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(CMP.report(site, rows, [i["label"] for _, i in loaded], notes, today, short), encoding="utf-8", newline="\n")
    by = {c: sum(1 for x in rows if x["class"] == c) for c in ("content", "id-like", "not-in-package")}
    print(f"{site}: {len(rows)} difference(s) after mapping ids — content {by['content']}, id-like {by['id-like']}, "
          f"not in package {by['not-in-package']}; report {out.relative_to(r)}")
    for n in notes:
        print(f"  {n}")
    return 1 if by["content"] or by["id-like"] else 0


def refs_cmd(r: Path, a) -> int:
    """List site ids inside the scripts of a site, or keep one as a literal number (a person's decision, BR7)."""
    e = env_conf(r, a.env)
    resolve = {k: str(v["id"]) for k, v in e["sites"].items() if v.get("id")}
    d = r / "config" / a.site
    model = read_tree(d)
    if a.ref:
        return _record_reference(r, a, d, resolve)
    if not a.keep:
        uses = SX.site_refs(model["scripts"], resolve)
        for u in uses:
            print(f"{u['kind']}/{u['script']} line {u['line']}: ${{site:{u['site']}}} = {u['number']} … `{u['context']}`")
        possible, groups, raw = 0, Counter(), 0
        literal = SX.for_site(a.site)
        for kind, items in model["scripts"].items():
            for it in items or []:
                body = it.get("Body") or ""
                for name, num in resolve.items():              # lint L-REF-01: written as a site id, still a number
                    for pos in SX.literal_left(body, num, literal):
                        raw += 1
                        ls, le = body.rfind("\n", 0, pos) + 1, body.find("\n", pos)
                        ctx = body[max(ls, pos - 30):(le if le != -1 else len(body))][:70].replace("\r", "")
                        print(f"RAW {kind}/{it.get('Name') or it.get('Title')} line {body.count(chr(10), 0, pos) + 1}: "
                              f"{num} (= {name}) written as a site id (lint L-REF-01) … `{ctx}` — write ${{site:{name}}}; "
                              "to keep the number instead, write the reference first, then a person records "
                              "--keep \"<context>\" --reason … --by <name> --quote \"<their words>\"")
                for name, num in resolve.items():
                    for pos in SX.possible_ids(body, num):
                        possible += 1
                        ls, le = body.rfind("\n", 0, pos) + 1, body.find("\n", pos)
                        group = SX.possible_group(body[ls:(le if le != -1 else len(body))])
                        groups[group] += 1
                        if a.summary and group != "other":
                            continue                    # summary: only the lines a person has to read
                        ctx = body[max(ls, pos - 30):(le if le != -1 else len(body))][:70].replace("\r", "")
                        print(f"POSSIBLE [{group}] {kind}/{it.get('Name') or it.get('Title')} line "
                              f"{body.count(chr(10), 0, pos) + 1}: {num} (= {name}?) … `{ctx}`")
        LG.record_metric(references=len(uses), raw=raw, possible=possible, possible_groups=dict(groups))
        if a.summary:
            print("POSSIBLE by group: " + ", ".join(f"{g} {n}" for g, n in groups.most_common()))
        print(f"{a.site}: {len(uses)} site reference(s) in scripts; {raw} site id(s) written as a number (RAW, lint "
              f"L-REF-01); {possible} number(s) equal to a site id kept as written — mark a real one with --ref "
              "\"<context>\" --reason … --by <name> --quote \"<their words>\"")
        return 0
    if not (a.reason and (a.by or "").strip() and (a.quote or "").strip()):
        raise Fail("--keep needs --reason, --by (the person who decided) and --quote (their own words)")
    found = [(name, num) for name, num in resolve.items() if re.search(SX.id_pattern(num), a.keep)]
    if len(found) != 1:
        raise Fail(f"the context must contain exactly one site id of {a.env} (found {[n for _, n in found] or 'none'})")
    name, num = found[0]
    why = SX.check_context(a.keep, num)
    if why:
        raise Fail(f"--keep {a.keep!r}: {why}")
    targets = []
    for kind, (folder, _ext) in SCRIPT_KINDS.items():
        idx = d / folder / "_index.json"
        for entry in rj(idx) if idx.exists() else []:
            path = d / folder / entry["File"]
            with open(path, encoding="utf-8", newline="") as fh:     # keep CRLF as stored (S7)
                body = fh.read()
            new, n = SX.keep_literal(body, name, num, a.keep, resolve)
            if n:
                targets.append((path, new, n))
    changed = sum(n for _, _, n in targets)
    if not changed:
        raise Fail(f"context {a.keep!r} not found around a ${{site:{name}}} in config/{a.site} scripts (copy it from `pls refs`)")
    f = r / "design" / "refs-literal.json"                  # the decision first: a later unpack applies it anyway
    doc = rj(f) if f.exists() else {"literal": []}
    doc["literal"].append({"site": a.site, "number": num, "context": a.keep, "reason": a.reason, "by": a.by.strip(),
                           "quote": a.quote.strip(),
                           "date": datetime.now().astimezone().date().isoformat()})
    wj(f, doc)
    SX.load_literal(r)
    for path, new, _n in targets:
        path.write_text(new, encoding="utf-8", newline="")
    print(f"kept {changed} occurrence(s) of {num} as a literal number in config/{a.site}; decision recorded in design/refs-literal.json")
    return 0


def _record_reference(r: Path, a, d: Path, resolve: dict) -> int:
    """A person says: this number, in this context, is a site id. Recorded first, then the git scripts change."""
    if not (a.reason and (a.by or "").strip() and (a.quote or "").strip()):
        raise Fail("--ref needs --reason, --by (the person who decided) and --quote (their own words)")
    found = [(name, num) for name, num in resolve.items() if re.search(SX.id_pattern(num), a.ref)]
    if len(found) != 1:
        raise Fail(f"the context must contain exactly one site id of {a.env} (found {[n for _, n in found] or 'none'})")
    name, num = found[0]
    why = SX.check_context(a.ref, num)
    if why:
        raise Fail(f"--ref {a.ref!r}: {why}")
    targets = []
    for kind, (folder, _ext) in SCRIPT_KINDS.items():
        idx = d / folder / "_index.json"
        for entry in rj(idx) if idx.exists() else []:
            path = d / folder / entry["File"]
            with open(path, encoding="utf-8", newline="") as fh:     # keep CRLF as stored (S7)
                body = fh.read()
            new = SX.replace_ids(body, {num: name}, None, {num: [a.ref]})
            if new != body:
                targets.append((path, new))
    if not targets:
        raise Fail(f"context {a.ref!r} not found as written in config/{a.site} scripts (copy it from `pls refs`)")
    f = r / "design" / "refs-literal.json"
    doc = rj(f) if f.exists() else {"literal": []}
    doc.setdefault("reference", []).append({"site": a.site, "target": name, "number": num, "context": a.ref, "reason": a.reason,
                                            "by": a.by.strip(), "quote": a.quote.strip(), "date": datetime.now().astimezone().date().isoformat()})
    wj(f, doc)
    SX.load_literal(r)                                       # the decision holds for the rest of this run too
    for path, new in targets:
        path.write_text(new, encoding="utf-8", newline="")
    print(f"{num} in {a.ref!r} is now ${{site:{name}}} in config/{a.site} ({len(targets)} file(s)); decision recorded")
    return 0


# ---------------------------------------------------------------- sandboxes, harvest, merge (ADR-0011)

def _git(r: Path, *args: str) -> str:
    import subprocess
    try:
        res = subprocess.run(["git", *args], cwd=r, capture_output=True, text=True, encoding="utf-8")
    except OSError as ex:
        raise Fail(f"git not available: {ex}")
    if res.returncode != 0:
        raise Fail(f"git {' '.join(args)}: {res.stderr.strip()[:200]}")
    return res.stdout


def _writes_to(model: dict, dep: str) -> list[str]:
    """Places where a site's configuration may WRITE to site `dep` when records are saved: summaries aggregate into
    the parent, records may be moved into a move target, scripts may call items.Update/Create on it (a reference in
    a script counts, read or write)."""
    ref = "${site:%s}" % dep
    out = [f"Summaries[{x.get('Id')}]" for x in model["settings"].get("Summaries") or [] if str(x.get("SiteId")) == ref]
    out += ["MoveTargets"] if ref in (model["settings"].get("MoveTargets") or []) else []   # records moved into dep
    out += [f"{k}/{it.get('Name') or it.get('Title') or it.get('Id')}" for k in ("ServerScripts",)
            for it in model["scripts"].get(k) or [] if ref in (it.get("Body") or "")]
    return out


def shared_writes(e: dict, site: str, model: dict) -> dict[str, list[str]]:
    """For a sandbox env: the sites `site` may write to that are not the sandbox's own copies, with the places
    (see _writes_to). Those sites are the base environment's: a record saved in the copy would change base data."""
    out = {}
    for dep in sorted(site_deps(model, site, set(e["sites"]))):
        if not e["sites"][dep].get("sandbox"):
            places = _writes_to(model, dep)
            if places:
                out[dep] = places
    return out


def shared_write_refusals(e: dict, env: str, site: str, model: dict) -> list[str]:
    """Writes to shared sites that no person accepted for this sandbox (envs.<env>.shared_writes). The check runs
    for every plan, not only at `sandbox create`: a summary or script added later is refused the same way."""
    if not e.get("sandbox_of"):
        return []
    accepted = (e.get("shared_writes") or {}).get(site) or {}
    out = []
    for dep, places in shared_writes(e, site, model).items():
        new = [x for x in places if x not in (accepted.get(dep) or [])]
        if new:
            out.append(f"SHARED {site}: may write to {dep} ({', '.join(new)}); in sandbox {env} that would change "
                       f"{e['sandbox_of']} data. Remove it, or copy {dep} into the sandbox, or — after a person checked "
                       f"it — pls sandbox refresh --name {env[4:]} --allow-shared-writes (ADR-0011)")
    return out


def sandbox_create(r: Path, name: str, sites: list[str], parent: int, base: str = "dev", allow_shared_writes: bool = False) -> int:
    """Register env dev-<name> with copies of `sites` (to be created by the normal bootstrap) and plan their
    bootstrap. Sites they reference but that are not copied point to the base environment's sites (read only).
    Nothing is written to Pleasanter here."""
    if not AD.SAFE_NAME.fullmatch(name):
        raise Fail(f"--name {name!r}: lower-case letters, digits, - and _")
    ev = rj(r / "environments.json")
    env = f"dev-{name}"
    if env in ev["envs"]:
        raise Fail(f"environment {env} exists — use pls sandbox refresh, or drop it first")
    b = ev["envs"].get(base)
    if not b or b.get("role") != "dev":
        raise Fail(f"base environment {base!r} must exist with role dev")
    managed = ev.get("managed_sites") or []
    unknown = [s for s in sites if s not in managed or not (r / "config" / s / "site.json").exists()]
    if unknown:
        raise Fail(f"not managed sites with config: {unknown}")
    e = {"role": "dev", "connection": base, "sandbox_of": base, "parent_id": parent,
         "principals": dict(b.get("principals") or {}), "values": dict(b.get("values") or {}),
         "side_effects": dict(b.get("side_effects") or {}), "sites": {}}
    if b.get("pleasanter"):                                # same server as the base: same version (ADR-0009)
        e["pleasanter"] = dict(b["pleasanter"])
    for s in sites:
        e["sites"][s] = {"title": f"{name}_{(b['sites'].get(s) or {}).get('title') or s}", "sandbox": True}
    for s in sites:                                        # references to sites that are not copied
        model = read_tree(r / "config" / s)
        for dep in sorted(site_deps(model, s, set(managed))):
            if dep not in e["sites"]:
                writes = _writes_to(model, dep)
                if writes and allow_shared_writes:         # the accepted places, checked again by every plan
                    e.setdefault("shared_writes", {}).setdefault(s, {})[dep] = writes
                if writes and not allow_shared_writes:
                    raise Fail(f"{s} may write to {dep} ({', '.join(writes)}); in a sandbox that would change {base} data. "
                               f"Copy {dep} too (--sites {s},{dep}), or pass --allow-shared-writes after checking")
                bid = (b["sites"].get(dep) or {}).get("id")
                if not bid:
                    raise Fail(f"{s} references {dep}, which has no id in {base}: add it to --sites")
                e["sites"][dep] = {"id": bid, "title": b["sites"][dep].get("title"), "shared_from": base}
    ev["envs"][env] = e
    wj(r / "environments.json", ev)
    release = f"B-{_stamp()}-{env}"
    bootstrap_plan(r, env, release)
    shared = [k for k, v in e["sites"].items() if v.get("shared_from")]
    print(f"sandbox {env}: copies of {', '.join(sites)} under folder {parent}"
          + (f"; references to {', '.join(shared)} point to {base} (read only)" if shared else ""))
    print(f"next: pls bootstrap {release}   (creates the sites; asks for confirmation)\n"
          f"      pls sandbox refresh --name {name}   (deploys the git configuration to them)")
    return 0


def sandbox_sites(e: dict) -> dict:
    return {k: v for k, v in e["sites"].items() if v.get("sandbox")}


def sandbox_refresh(r: Path, name: str, allow_shared_writes: bool = False) -> tuple[int, str]:
    """Plan a release of the current git configuration to the sandbox sites (exports read, nothing written).
    Returns the exit code and the release id."""
    env = f"dev-{name}"
    e = env_conf(r, env)
    if not e.get("sandbox_of"):
        raise Fail(f"{env} is not a sandbox")
    own = sandbox_sites(e)
    missing = [s for s, v in own.items() if not v.get("id")]
    if missing:
        raise Fail(f"{env}: {missing} not created yet — run the bootstrap first")
    if allow_shared_writes:                                # a person accepts the places as they are now
        ev = rj(r / "environments.json")
        found = {s: w for s in own if (w := shared_writes(e, s, read_tree(r / "config" / s)))}
        if found != (e.get("shared_writes") or {}):
            ev["envs"][env]["shared_writes"] = e["shared_writes"] = found
            wj(r / "environments.json", ev)
            print(f"{env}: writes to shared {e['sandbox_of']} sites accepted: "
                  + ("; ".join(f"{s} -> {d} ({', '.join(p)})" for s, w in found.items() for d, p in w.items()) or "none"))
    _, _, c = _client(r, env)
    exports = {}
    for s, v in own.items():
        out = r / ".pls" / "exports" / f"{env}-{s}-{_stamp()}.json"
        wj(out, c.export_site(v["id"]))
        exports[s] = str(out)
    release = f"R-{_stamp()}-{env}"
    code = release_plan(r, env, release, exports, None)
    if code == 0:
        print(f"next: pls apply {release}   (asks for confirmation)")
    else:
        print(f"{env}: if the sandbox drifted, harvest it first: pls harvest --env {env} --site <site>")
    return code, release


def sandbox_sync(r: Path, name: str, allow_shared_writes: bool = False, yes: bool = False) -> int:
    """Bring the sandbox up to the current git configuration in one command (team rollout A3): `refresh` plans the
    release — refused when the sandbox holds UI edits not harvested yet (drift), so they are never overwritten — then
    `apply` writes it with its own confirmation (typed release id, --yes, or the sandbox's standing permission). Git
    stays with the person: harvest, commit and merging the shared branch are not done here. Writes not allowed are
    refused before the plan, so a refused sync leaves no planned release behind."""
    import pls_http as H
    env = f"dev-{name}"
    try:
        H.assert_writable(env_conf(r, env), H.load_connection(r, env), env)
    except H.TransportError as ex:
        raise Fail(str(ex))
    code, release = sandbox_refresh(r, name, allow_shared_writes)
    if code != 0:
        return code
    return main(["apply", release] + (["--yes"] if yes else []))


def sandbox_drop(r: Path, name: str) -> int:
    """Forget a sandbox environment. Its sites stay in Pleasanter: a person deletes them (agents never delete)."""
    env = f"dev-{name}"
    ev = rj(r / "environments.json")
    e = ev["envs"].get(env)
    if not e or not e.get("sandbox_of"):
        raise Fail(f"{env} is not a sandbox")
    own = {s: v.get("id") for s, v in sandbox_sites(e).items()}
    del ev["envs"][env]
    wj(r / "environments.json", ev)
    print(f"{env} removed from environments.json. Delete its sites in Pleasanter by hand: "
          + ", ".join(f"{s} ({i})" for s, i in own.items() if i))
    return 0


def unpack(r: Path, env: str, export: Path, site: str) -> None:
    """Write the export of a site into config/<site> (its whole tree is replaced)."""
    raw = rj(export)
    refuse_secrets(raw, f"unpack {site}", "move them out of the site configuration in Pleasanter, export again, then unpack")
    model = logical(raw, env_conf(r, env))
    refuse_secrets(model, f"unpack {site}", "move them out of the site configuration in Pleasanter, export again, then unpack")
    write_tree(model, r / "config" / site)


def refuse_uncommitted_site(r: Path, site: str) -> None:
    """`pls unpack` replaces config/<site>: refused while it holds uncommitted edits or new files (as `harvest` is),
    so work nobody committed is never overwritten. Outside a git repository there is nothing to compare with: said
    and allowed (`pls init` does not create the repository)."""
    import subprocess
    try:
        inside = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=r, capture_output=True, text=True,
                                encoding="utf-8").stdout.strip() == "true"
    except OSError:
        inside = False
    if not inside:
        print(f"note: {r} is not a git repository - config/{site} is replaced without checking for uncommitted edits")
        return
    if _git(r, "status", "--porcelain", "--untracked-files=all", "--", f"config/{site}").strip():
        raise Fail(f"config/{site} has uncommitted changes — commit or stash them before unpacking (unpack replaces "
                   "the whole folder)")


def harvest(r: Path, env: str, site: str) -> int:
    """Bring the configuration of a site as it is on `env` into config/<site> (read only towards Pleasanter).
    Refuses when config/<site> has uncommitted changes, so a harvest never mixes with unsaved work."""
    e = env_conf(r, env)
    if e.get("role") == "prod":
        raise Fail("harvest reads development environments (dev, sandboxes, stg); prod changes come through drift (P6)")
    if not (e["sites"].get(site) or {}).get("id"):
        raise Fail(f"{site} has no id in {env}")
    if _git(r, "status", "--porcelain", "--", f"config/{site}").strip():
        raise Fail(f"config/{site} has uncommitted changes — commit or stash them before harvesting")
    _, _, c = _client(r, env)
    exp = c.export_site(e["sites"][site]["id"])
    out = r / ".pls" / "exports" / f"{env}-{site}-harvest-{_stamp()}.json"
    wj(out, exp)
    refuse_secrets(exp, f"harvest {site} from {env}", f"move them out of the site configuration on {env}, then harvest")
    model = logical(exp, e)
    model["settings"] = canonicalize(model["settings"])
    pf = r / "config" / site / "permissions.json"
    perms_before = pf.read_bytes() if pf.exists() else None
    model["permissions"] = None             # permissions are designed (P2) and opt-in (ADR-0006): never harvested
    refuse_secrets(model, f"harvest {site} from {env}", f"move them out of the site configuration on {env}, then harvest")
    write_tree(model, r / "config" / site)
    if perms_before is not None:
        pf.write_bytes(perms_before)
    stat = _git(r, "status", "--porcelain", "--", f"config/{site}").strip()
    print(f"harvested {site} from {env} (read only) → config/{site}")
    print(stat and f"changes:\n{stat}\nreview with `git diff config/{site}`, commit on the ticket branch" or "no changes")
    return 0


def merge_site_files(base: str, ours: str, theirs: str) -> int:
    """git merge driver: merged result written to `ours` (%A); exit 1 with the conflicts listed when any."""
    conflicts: list[str] = []
    merged = MG.merge(rj(Path(base)) if Path(base).stat().st_size else {}, rj(Path(ours)), rj(Path(theirs)),
                      conflicts=conflicts)
    if conflicts:                   # visible in the file: lint and pack refuse it until a person resolves them
        merged["_pls_conflicts"] = conflicts
    wj(Path(ours), merged)
    for c in conflicts:
        print(f"pls merge-site: CONFLICT {c}", file=sys.stderr)
    return 1 if conflicts else 0


def merge_install(r: Path) -> int:
    """Register the semantic merge for config/*/site.json in this repository (local git config + .gitattributes;
    ADR-0011, ADR-0022)."""
    if not (r / "pls.py").exists():
        raise Fail("merge-install runs in a project repository (pls.py launcher at its root)")
    ga = r / ".gitattributes"
    line = "config/*/site.json merge=pls-site"
    text = ga.read_text(encoding="utf-8") if ga.exists() else ""
    if line not in text:
        ga.write_text(text + ("" if text.endswith("\n") or not text else "\n") + line + "\n", encoding="utf-8", newline="\n")
    _git(r, "config", "merge.pls-site.name", "pls semantic merge of site.json (ADR-0011)")
    _git(r, "config", "merge.pls-site.driver", f'"{Path(sys.executable).as_posix()}" "{(r / "pls.py").as_posix()}" merge-site %O %A %B')
    print("merge driver installed: .gitattributes (commit it) + .git/config (every clone runs pls merge-install once)")
    return 0


# ---------------------------------------------------------------- new sites (ADR-0007)

def bootstrap_plan(r: Path, env: str, release: str) -> int:
    """Phase 1 of a first release: empty skeleton sites for every managed site that has no id in `env` yet.
    Phase 2 is the normal release-plan (updatesite with the complete payload) once the ids are bound, so every
    ${site:x} reference — also between new sites and inside scripts (D3) — resolves before anything is configured."""
    need_onboarding(r, "bootstrap-plan")
    e = env_conf(r, env)
    if e.get("role") == "prod":
        raise Fail("production sites are created by the customer-side runner (ADR-0003)")
    parent = e.get("parent_id")
    if not isinstance(parent, int) or parent <= 0:
        raise Fail(f"environments.json envs.{env}.parent_id (folder for new sites) is missing")
    steps = []
    for site in envs(r).get("managed_sites", []):
        conf = e["sites"].get(site) or {}
        if conf.get("id"):
            continue
        if e.get("sandbox_of") and not conf.get("sandbox"):
            continue                                       # a sandbox holds copies of the chosen sites only (ADR-0011)
        if _adopted(r, site):
            print(f"{site}: adopted from another environment — not created here; adopt its copy in {env} "
                  f"(pls adopt --env {env} --site <id> --name {site})")
            continue
        if not conf.get("title"):
            raise Fail(f"envs.{env}.sites.{site}.title is missing")
        mp = r / "config" / site / "meta.json"
        if not mp.exists():
            raise Fail(f"config/{site}/meta.json is missing (ReferenceType comes from the design, ADR-0007)")
        rt = rj(mp).get("ReferenceType")
        if rt not in ("Sites", "Issues", "Results", "Wikis", "Dashboards"):
            raise Fail(f"config/{site}/meta.json: ReferenceType '{rt}' is not a site type")
        steps.append({"op": "createsite", "site": site, "parent_id": parent,
                      "payload": {"Title": conf["title"], "ReferenceType": rt, "Body": "", "SiteSettings": {}}})
    if not steps:
        print(f"{env}: every managed site already has an id — nothing to bootstrap")
        return 0
    plan = {"release": release, "env": env, "env_role": e.get("role"), "status": "planned", "parent_id": parent, "steps": steps,
            "next": f"pls bootstrap {release} (HTTP; binds the ids) — or runner bootstrapSites + pls bind --env {env} --release {release} --created SITE=ID …",
            "undo": "a person deletes the created sites in Pleasanter (agents never delete); then remove their ids"}
    wj(r / "releases" / release / "bootstrap.json", plan)
    print(f"bootstrap plan written to releases/{release}/bootstrap.json — create {', '.join(s['site'] for s in steps)} under {parent}")
    return 0


def new_sites(r: Path, env: str) -> set:
    """Sites created by a bootstrap in `env` that have no applied release yet."""
    out = set()
    for bp in sorted((r / "releases").glob("*/bootstrap.json")) if (r / "releases").exists() else []:
        b = load_plan(bp)
        if b.get("env") == env:
            out |= set(b.get("created", {}))
    return {s for s in out if not releases_for(r, env, s, "applied")}


def bind(r: Path, env: str, release: str, created: dict) -> int:
    bp = r / "releases" / release / "bootstrap.json"
    plan = load_plan(bp)
    if plan.get("env") != env:
        raise Fail(f"{bp.name} is for env '{plan.get('env')}', not '{env}'")
    want = {s["site"] for s in plan["steps"]}
    if set(created) - want:
        raise Fail(f"not in the bootstrap plan: {sorted(set(created) - want)}")
    allenv = envs(r)
    used = {str(s.get("id")) for x in allenv["envs"].values() for s in x["sites"].values() if s.get("id")}
    for site, sid in created.items():
        if not str(sid).isdigit():
            raise Fail(f"{site}: id '{sid}' is not a number")
        if str(sid) in used:
            raise Fail(f"{site}: id {sid} is already used in environments.json")
        allenv["envs"][env]["sites"][site]["id"] = int(sid)
        used.add(str(sid))
    wj(r / "environments.json", allenv)
    plan["created"] = {**plan.get("created", {}), **{k: int(v) for k, v in created.items()}}
    plan["status"] = "created" if set(plan["created"]) == want else "partial"
    plan["created_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    wj(bp, plan)
    print(f"bound {', '.join(f'{k}={v}' for k, v in created.items())} in environments.json ({env}); bootstrap {plan['status']}")
    return 0


# ---------------------------------------------------------------- project scaffold and skills (Step 4b D3, ADR-0022)

FRAMEWORK = Path(__file__).resolve().parents[2]
LAUNCHER = """#!/usr/bin/env python3
\"\"\"Project launcher for the framework's pls (generated by `pls init`).
Framework path: env PLS_HOME, else "path" in .claude/framework.lock (relative to this folder).\"\"\"
import json
import os
import runpy
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
lock = here / ".claude" / "framework.lock"
home = os.environ.get("PLS_HOME")
if not home:
    try:
        home = json.loads(lock.read_text(encoding="utf-8-sig"))["path"]
    except (OSError, ValueError, KeyError, TypeError):
        home = None
    if not isinstance(home, str) or not home:
        sys.exit(f"pls: no framework path - {lock} is missing or has no 'path'. Restore it (pls init writes it) "
                 "or set the PLS_HOME environment variable to the framework folder")
tool = (here / home).resolve() / "tools" / "pls" / "pls.py"
if not tool.exists():
    sys.exit(f"pls not found at {tool} - set 'path' in .claude/framework.lock or the PLS_HOME environment variable")
sys.argv[0] = str(tool)
sys.path.insert(0, str(tool.parent))
runpy.run_path(str(tool), run_name="__main__")
"""
PROJECT_DIRS = ["requirements/sources", "design/decisions", "design/probes", "config", "tests/api", "tests/results",
                "releases", "ops/drift", "migrations"]


def _tree_sha(d: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(x for x in d.rglob("*") if x.is_file()):
        h.update(f.relative_to(d).as_posix().encode() + b"\0" + f.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def _skill_versions(fw: Path) -> dict:
    out = {}
    readme = fw / "skills" / "README.md"
    for line in (readme.read_text(encoding="utf-8").splitlines() if readme.exists() else []):
        m = re.match(r"\|\s*`([a-z0-9-]+)`\s*\|[^|]*\|\s*([0-9.]+)\s*\|", line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def _framework_skills(fw: Path) -> dict[str, Path]:
    return {d.name: d for d in sorted((fw / "skills").iterdir()) if (d / "SKILL.md").exists()}


def _framework_commit(fw: Path) -> str:
    import subprocess
    try:
        p = subprocess.run(["git", "-C", str(fw), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
        return p.stdout.strip() if p.returncode == 0 and FP.valid_commit(p.stdout.strip()) else "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _relpath(target: Path, base: Path) -> str:
    import os
    try:
        return Path(os.path.relpath(target, base)).as_posix()
    except ValueError:            # other drive on Windows
        return target.as_posix()


def _template_hashes(fw: Path) -> dict[str, str]:
    """sha256 of each file of templates/project (line endings normalised), by its path in the project."""
    tpl = fw / "templates" / "project"
    return {f.relative_to(tpl).as_posix(): hashlib.sha256(f.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for f in sorted(tpl.rglob("*")) if f.is_file()} if tpl.is_dir() else {}


def template_changes(lock: dict, fw: Path) -> list[str]:
    """Template files changed or added in the framework since the hashes in the lock. The project owns its copies
    after `pls init` (profile, environments), so they are never copied over: a person merges them by hand. A lock
    without template hashes (made before they were recorded) reports nothing until the next sync records them."""
    seen = lock.get("template")
    if not isinstance(seen, dict):
        return []
    return [f"templates/project/{f}: {'added' if f not in seen else 'changed'} in the framework since the last sync - "
            f"compare it with the project's {f} and merge by hand (never copied over)"
            for f, h in _template_hashes(fw).items() if seen.get(f) != h]


def _foreign_skill_dirs(proj: Path, lock: dict, fw_skills: dict) -> list[str]:
    d = proj / ".claude" / "skills"
    known = set(lock.get("skills") or {}) | set(fw_skills)
    return sorted(x.name for x in d.iterdir() if x.is_dir() and x.name not in known) if d.is_dir() else []


def _remove_skill_dir(dest: Path, name: str) -> None:
    """Empty .claude/skills/<name>. Refused when it, or anything in it, is a link (symlink or junction) or resolves
    outside .claude/skills: a sync deletes only files that are really in the project's skill folder."""
    import os
    tgt, base = dest / name, os.path.realpath(dest)
    inner = sorted(tgt.rglob("*"), reverse=True)
    for p in [tgt, *inner]:
        inside = os.path.normcase(os.path.join(base, os.path.relpath(p, dest)))
        if p.is_symlink() or os.path.normcase(os.path.realpath(p)) != inside:       # a junction resolves elsewhere
            raise Fail(f".claude/skills/{name}: {p.relative_to(dest).as_posix()} is a link or points outside "
                       ".claude/skills - pls skills sync deletes nothing there; remove the link by hand, then sync")
    for f in inner:
        f.unlink() if f.is_file() else f.rmdir()


def sync_skills(proj: Path, fw: Path = FRAMEWORK) -> dict:
    """Install the framework's skills and launcher into the project. Skills pls installed that the framework no longer
    has are removed; folders pls did not install are left alone; template files are only reported (`template_notes`)."""
    dest = proj / ".claude" / "skills"
    try:                                     # the hooks are part of a sync: a settings file it cannot update refuses
        sf = proj / ".claude" / "settings.json"         # before anything is written, never half a sync
        HK._merge(sf, HK._read(sf))                     # in memory only
    except ValueError as ex:
        raise Fail(f"{ex} — nothing was synced; after the fix, run pls skills sync again")
    vers, skills = _skill_versions(fw), {}
    lock_p = proj / ".claude" / "framework.lock"
    lock = rj(lock_p) if lock_p.exists() else {}
    lock = lock if isinstance(lock, dict) else {}               # a damaged lock is rewritten by this sync
    fw_skills = _framework_skills(fw)
    for name in sorted(set(lock.get("skills") or {}) - set(fw_skills)):
        if re.fullmatch(r"[a-z0-9-]+", name) and (dest / name).is_dir():   # a lock name never reaches outside
            _remove_skill_dir(dest, name)
            (dest / name).rmdir()
    for name, src in fw_skills.items():
        tgt = dest / name
        if tgt.exists():
            _remove_skill_dir(dest, name)
        for f in src.rglob("*"):
            if f.is_file():
                (tgt / f.relative_to(src)).parent.mkdir(parents=True, exist_ok=True)
                (tgt / f.relative_to(src)).write_bytes(f.read_bytes())
        skills[name] = {"version": vers.get(name, "?"), "sha256": _tree_sha(tgt)}
    (proj / "pls.py").write_text(LAUNCHER, encoding="utf-8", newline="\n")
    hooks = HK.install(proj / ".claude" / "settings.json")    # an upgrade brings the hooks of the same framework
    notes = template_changes(lock, fw)
    now = FP.state(fw)                  # the pin: commit, its release tag, and whether the shipped parts had changes
    lock.update({"framework": "ai-dlc-pleasanter", "path": lock.get("path") or _relpath(fw, proj),
                 "commit": _framework_commit(fw), "tag": now.get("tag"), "dirty": now.get("dirty"),
                 "synced": datetime.now().astimezone().isoformat(timespec="seconds"),
                 "skills": skills, "template": _template_hashes(fw)})
    wj(lock_p, lock)
    return {**lock, "template_notes": notes, "hooks": hooks}


def _version_key(v) -> tuple | None:
    """'0.22' -> (0, 22); None for anything else, so an unknown version is never called older or newer."""
    return tuple(int(x) for x in v.split(".")) if isinstance(v, str) and re.fullmatch(r"\d+(\.\d+)*", v) else None


def _version_direction(project_v, framework_v) -> str:
    """Why a project copy differs from the framework's skill, from the versions (a hash alone cannot tell the direction)."""
    p, f = _version_key(project_v), _version_key(framework_v)
    if p is not None and f is not None and f > p:
        return f"framework has a newer version ({project_v} in the project, {framework_v} in the framework) - `pls skills sync` to upgrade"
    if p is not None and f is not None and f < p:
        return (f"framework has an older version ({project_v} in the project, {framework_v} in the framework) - the framework "
                f"checkout is behind: update it before any sync, or the sync would downgrade the project")
    return (f"framework copy differs at the same version ({framework_v or '?'}) - the framework changed the skill without a "
            f"new version; `pls skills sync` takes it, and the framework should give it a version")


def edited_skill_warning(r: Path) -> str | None:
    """WARNING for `step` / `gate` when a project copy of a skill was edited. It warns and never refuses (Nam's
    decision, 2026-11-12): a project must not be stopped at a gate by a skill copy. Logged on `gate` (`skills_edited`);
    a `step` writes its own marker event first, so the warning is not in it."""
    if not (r / ".claude" / "framework.lock").exists():
        return None
    try:
        edited = sorted(p.split(":")[0] for p in skills_check(r, FRAMEWORK) if "project copy was edited" in p)
    except Exception:                                 # noqa: BLE001 — a check that cannot run never blocks a step
        return None
    if not edited:
        return None
    LG.record_metric(skills_edited=edited)
    return (f"WARNING: project copies of {', '.join(edited)} were edited (differ from .claude/framework.lock) - the rules "
            f"you follow may not be the framework's. Tell the person; skills are changed in the framework, then `pls skills sync`.")


def skills_check(proj: Path, fw: Path = FRAMEWORK) -> list[str]:
    lock = rj(proj / ".claude" / "framework.lock")
    if not isinstance(lock, dict):
        return [".claude/framework.lock is not a JSON object - restore it from git, or run `pls skills sync` to rewrite it"]
    fw_skills, problems = _framework_skills(fw), []
    for name, entry in sorted((lock.get("skills") or {}).items()):
        d = proj / ".claude" / "skills" / name
        if not isinstance(entry, dict) or "sha256" not in entry:
            problems.append(f"{name}: no hash in the lock (old format) - run `pls skills sync`")
        elif not d.exists():
            problems.append(f"{name}: missing in .claude/skills")
        elif _tree_sha(d) != entry["sha256"]:
            problems.append(f"{name}: project copy was edited (differs from the lock) - change skills in the framework, then sync")
        elif name in fw_skills and _tree_sha(fw_skills[name]) != entry["sha256"]:
            problems.append(f"{name}: " + _version_direction(entry.get("version"), _skill_versions(fw).get(name)))
    for name in sorted(set(fw_skills) - set(lock.get("skills") or {})):
        problems.append(f"{name}: in the framework but not installed - `pls skills sync`")
    for name in sorted(set(lock.get("skills") or {}) - set(fw_skills)):
        d = proj / ".claude" / "skills" / name
        entry = (lock.get("skills") or {}).get(name)
        edited = d.is_dir() and isinstance(entry, dict) and entry.get("sha256") not in (None, _tree_sha(d))
        problems.append(f"{name}: no longer in the framework - `pls skills sync` removes it" +
                        (" (its project copy was edited: the sync deletes that edit too; keep what you need first)"
                         if edited else ""))
    for name in _foreign_skill_dirs(proj, lock, fw_skills):
        problems.append(f"{name}: in .claude/skills but not installed by pls (not in the lock) - left alone; skills come "
                        "from the framework, project solutions go to patterns/")
    launcher = proj / "pls.py"
    if not launcher.exists() or launcher.read_bytes().replace(b"\r\n", b"\n") != LAUNCHER.encode("utf-8"):
        problems.append("pls.py: the launcher differs from the framework's (or is missing) - `pls skills sync` rewrites it")
    return problems + HK.problems(proj / ".claude" / "settings.json") + template_changes(lock, fw)


def init_project(target: Path, stage: str, release_target: str, approver: str | None, fw: Path = FRAMEWORK,
                 origin: str = "new") -> None:
    if target.exists() and any(target.iterdir()):
        raise Fail(f"{target} exists and is not empty - pls init only creates new projects")
    tpl = fw / "templates" / "project"
    for f in tpl.rglob("*"):
        if f.is_file():
            out = target / f.relative_to(tpl)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(f.read_bytes())
    for d in PROJECT_DIRS:
        (target / d).mkdir(parents=True, exist_ok=True)
        if not any((target / d).iterdir()):
            (target / d / ".keep").write_text("", encoding="utf-8", newline="\n")
    cm = target / "CLAUDE.md"
    text = cm.read_text(encoding="utf-8")
    text = re.sub(r"\| Origin \|.*\|", f"| Origin | `{origin}` |", text, count=1)
    text = re.sub(r"\| Stage \|.*\|", f"| Stage | `{stage}` |", text, count=1)
    text = re.sub(r"\| Release target \|.*\|", f"| Release target | `{release_target}` |", text, count=1)
    if approver:
        text = re.sub(r"\| Approvers \|.*\|", f"| Approvers | {approver} (all gates) |", text, count=1)
        text = re.sub(r"\| Operators \|.*\|", f"| Operators | dev: {approver}; stg: {approver}; prod: <customer operator> |", text, count=1)
    text = re.sub(r"\| Role tests \|.*\|", "| Role tests | `deferred` |" if stage == "demo" else "| Role tests | `per-role keys` |", text, count=1)
    cm.write_text(text, encoding="utf-8", newline="\n")
    if approver:          # the person running init states these values: recorded so a later hand edit is visible (L-PRF-01)
        said = f"pls init {target.name} --approver {approver} --origin {origin} --stage {stage}"
        for field in ("Approvers", "Operators", "Origin", "Role tests"):
            m = re.search(rf"^\|\s*{field}\s*\|(.*)\|\s*$", text, re.M)
            PR.set_field(target, field, m.group(1).strip(), approver, said, recorded_by="pls init")
    (target / ".claude").mkdir(exist_ok=True)
    wj(target / ".claude" / "framework.lock", {"path": _relpath(fw, target.resolve())})
    HK.install(target / ".claude" / "settings.json")      # guardrails applied by Claude Code itself (ADR-0029 C)
    sync_skills(target, fw)


# ---------------------------------------------------------------- machine profile: one-time setup (D4 simplification, ADR-0021)

def profile_dir() -> Path:
    import pls_http as H
    return H.profile_dir()                         # one definition: key files are allowed only there and in .pls/


def _lookup(client, path: str, column: str, value: str, id_field: str) -> int | None:
    """Exact match by name through /api/groups/get or /api/users/get (1.5.2, verified with an admin user)."""
    try:
        st, js, _ = client.call(path, {"View": {"ColumnFilterHash": {column: value}}})
    except Exception:          # noqa: BLE001 — lookup is a convenience; the person is asked instead
        return None
    hits = [x for x in ((js or {}).get("Response") or {}).get("Data") or [] if x.get(column) == value]
    return int(hits[0][id_field]) if st == 200 and len(hits) == 1 else None


def _lookup_all(client, path: str, column: str, value: str, id_field: str) -> list[int] | None:
    """Every id whose `column` is exactly `value` (the API filter is not proven exact); None when the lookup itself
    failed — a caller that would create on "not found" must treat None as unknown, never as missing."""
    try:
        st, js, _ = client.call(path, {"View": {"ColumnFilterHash": {column: value}}})
    except Exception:          # noqa: BLE001 — reported by the caller as an unknown result
        return None
    if st != 200 or not isinstance(js, dict):
        return None
    resp = js.get("Response") or {}
    data = resp.get("Data") or []
    total = resp.get("TotalCount")
    if (isinstance(total, int) and total > len(data)) or (total is None and len(data) >= 200):
        return None            # one page of several (page size 200, filter maybe a partial match): not the whole answer
    out = []
    for x in data:
        if x.get(column) != value:
            continue
        try:
            out.append(int(x[id_field]))
        except (KeyError, TypeError, ValueError):
            return None
    return sorted(out)


def setup_profile(name: str, ask=input, ask_secret=None) -> dict:
    """Ask once per machine and Pleasanter environment; every `pls init` afterwards reuses the answers (ADR-0021)."""
    import getpass
    import pls_http as H
    ask_secret = ask_secret or getpass.getpass
    d = profile_dir()
    pf = d / f"{name}.json"
    old = rj(pf) if pf.exists() else {}

    def q(prompt, default=None):
        v = ask(f"{prompt}" + (f" [{default}]" if default else "") + ": ").strip()
        return v or (default or "")
    url = q("Pleasanter URL (e.g. https://pleasanter.example.com)", old.get("url")).rstrip("/")
    folder = q("Folder for the apps - its URL or id", str(old.get("parent_id") or "") or None)
    m = re.search(r"/items/(\d+)", folder) or re.fullmatch(r"\s*(\d+)\s*", folder)
    if not m:
        raise Fail(f"cannot read a folder id from {folder!r}")
    parent = int(m.group(1))
    d.mkdir(parents=True, exist_ok=True)
    keyfile = d / f"{name}.admin.key"
    secret = ask_secret("Your API key (hidden; Enter keeps the stored one): ").strip()
    if secret:
        keyfile.write_text(secret + "\n", encoding="utf-8", newline="\n")
        try:
            keyfile.chmod(0o600)
        except OSError:
            pass
    if not keyfile.exists():
        raise Fail("no API key stored yet - create one in Pleasanter (user menu > API settings) and run pls setup again")
    client = H.Client(url, keyfile.read_text(encoding="utf-8").strip())
    st, js, _ = client.call(f"/api/items/{parent}/getsite")
    if st != 200 or not js or js["Response"]["Data"].get("ReferenceType") != "Sites":
        raise Fail(f"folder {parent}: HTTP {st} - check the URL, the key and that the id is a folder")
    print(f"ok: folder {parent} '{js['Response']['Data'].get('Title')}' readable with your key")
    login = q("Your login id", old.get("login"))
    uid = _lookup(client, "/api/users/get", "LoginId", login, "UserId") if login else None
    if uid is None:
        uid = int(q(f"Your user id (login '{login}' not found automatically)", str(old.get("user_id") or "") or None))
    print(f"ok: you = User,{uid} (principal 'admin')")
    principals = {"admin": f"User,{uid}"}
    # The local opt-in for writes is the person's answer, never a default (ADR-0021 option B): pls writes only to
    # environments with role dev (stg after G4) and allow_write true; production is never written.
    # the earlier answer is offered only for the same URL: a new server starts at "n"
    before = "y" if old.get("allow_write") is True and old.get("allow_write_answered") and url == old.get("url") else "n"
    allow = q(f"Allow pls to write to {url} from projects made with this profile? Writes go only to role dev "
              f"(stg after G4), never prod (y/n)", before).lower() in ("y", "yes")
    print(f"ok: writes {'allowed' if allow else 'NOT allowed'} (allow_write {str(allow).lower()}); "
          f"change it with pls setup, or in a project's .pls/connections.json")
    prof = {"url": url, "parent_id": parent, "login": login, "user_id": uid, "principals": principals,
            "keys": {"admin": f"file:{keyfile.as_posix()}"}, "default_key": "admin", "allow_write": allow,
            "allow_write_answered": True, "saved": datetime.now().astimezone().isoformat(timespec="seconds")}
    wj(pf, prof)
    print(f"profile '{name}' saved in {pf} (no key inside; the key file is next to it, outside every repository)")
    return prof


def apply_profile(target: Path, prof: dict, env: str = "dev") -> None:
    """Write the profile into a new project: envs.<env> (role dev) and .pls/connections.json with its allow_write (ADR-0021)."""
    ev = rj(target / "environments.json")
    e = ev["envs"].setdefault(env, {"role": "dev", "sites": {}, "values": {}})
    e["parent_id"] = prof["parent_id"]
    e["principals"] = dict(prof["principals"])
    wj(target / "environments.json", ev)
    # A profile saved before setup asked the question holds allow_write true that nobody chose: it counts as false.
    allow = prof.get("allow_write") is True and prof.get("allow_write_answered") is True
    wj(target / ".pls" / "connections.json", {env: {"url": prof["url"], "keys": prof["keys"], "default_key": prof["default_key"],
                                                    "allow_write": allow}})
    if not allow:
        print(f"note: writes to {env} are not allowed (allow_write false in .pls/connections.json): answer y in "
              f"pls setup, or set it in .pls/connections.json yourself (dev/stg only, never prod)")


def bind_principals(r: Path, env: str, client, create: bool = False, conn: dict | None = None,
                    yes: bool = False) -> list[str]:
    """design/roles.json (written by P2, permission design) → envs.<env>.principals, ids looked up by exact name.
    Returns the groups/users that do not exist yet. A group name that matches more than one group is refused: the
    server does not refuse duplicate names (KB api.md "Users and groups"), so the person removes the extra ones.
    With `create` (ADR-0017): the missing groups are created first — dev environments only (not a sandbox, writes
    allowed), no update or delete of any group, the operator (`admin`) as the only member, one typed confirmation.
    A role with `"principal": "Dept"` is bound to a department by `dept_code` (or `dept_name`), never created."""
    import pls_http as H
    rf = r / "design" / "roles.json"
    if not rf.exists():
        raise Fail("design/roles.json not found - the roles come from the permission design in P2")
    roles = rj(rf).get("roles") or {}
    ev = rj(r / "environments.json")
    e = ev["envs"][env]
    bad = role_record_problem(r, env, e)          # bound ids are written into this environment: never on a hand-edited role
    if bad:
        raise Fail(bad)
    if create:
        if e.get("role") != "dev" or e.get("sandbox_of") or e.get("connection"):
            raise Fail(f"principals --create: only on a dev environment that is not a sandbox ({env}: role "
                       f"{e.get('role')!r}, sandbox of {e.get('sandbox_of')!r}) — groups are tenant-wide; on stg and "
                       "prod they are created by the customer (ADR-0017)")
        try:
            H.assert_writable(e, conn or {}, env)
        except H.TransportError as ex:
            raise Fail(str(ex))
    pr = e.setdefault("principals", {})
    missing, to_create = [], []
    for role, spec in roles.items():
        if pr.get(role) and "<" not in str(pr[role]):
            print(f"{role}: {pr[role]} (already bound)")
            continue
        if spec.get("principal") == "User":
            uid = _lookup(client, "/api/users/get", "LoginId", spec.get("login", ""), "UserId")
            if uid:
                pr[role] = f"User,{uid}"
                print(f"{role}: {pr[role]} (user with login '{spec.get('login')}')")
            else:
                missing.append(f"user with login '{spec.get('login')}'")
                print(f"{role}: MISSING - create the user with login '{spec.get('login')}' in Pleasanter, then run "
                      "pls principals again")
            continue
        if spec.get("principal") == "Dept":
            # departments are the customer's organisation: looked up, never created (ADR-0017 covers groups only).
            # /api/depts/get (Pleasanter_1.5.2.0 DeptsController, source-derived); field names DeptId / DeptCode /
            # DeptName are the Depts table columns, not yet read back from a real server
            col, val = (("DeptCode", str(spec["dept_code"])) if spec.get("dept_code") not in (None, "")
                        else ("DeptName", str(spec.get("dept_name") or role)))
            ids = _lookup_all(client, "/api/depts/get", col, val, "DeptId")
            if ids is None:
                raise Fail(f"{role}: the lookup of department {col} '{val}' failed — check the connection and run pls "
                           "principals again")
            if len(ids) > 1:
                raise Fail(f"{role}: department {col} '{val}' matches {len(ids)} departments (ids "
                           f"{', '.join(map(str, ids))}) — name it by dept_code in design/roles.json")
            if ids:
                pr[role] = f"Dept,{ids[0]}"
                print(f"{role}: {pr[role]} (department {col} '{val}')")
            else:
                missing.append(f"department {col} '{val}'")
                print(f"{role}: MISSING - department {col} '{val}' is not in Pleasanter; departments belong to the "
                      "customer's organisation and are never created by pls")
            continue
        name = spec.get("group_name") or role
        ids = _lookup_all(client, "/api/groups/get", "GroupName", name, "GroupId")
        if ids is None:
            raise Fail(f"{role}: the lookup of group '{name}' failed — nothing created; check the connection and run "
                       "pls principals again")
        if len(ids) > 1:
            raise Fail(f"{role}: group name '{name}' matches {len(ids)} groups (ids {', '.join(map(str, ids))}) — "
                       "Pleasanter allows duplicate names; delete or rename the extra ones, then run pls principals again")
        if ids:
            pr[role] = f"Group,{ids[0]}"
            print(f"{role}: {pr[role]} (group '{name}')")
        elif create:
            gname = spec.get("group_name")
            if spec.get("principal") != "Group" or not isinstance(gname, str) or not gname.strip() \
                    or gname != gname.strip() or "<" in gname or ">" in gname:
                raise Fail(f"principals --create: role '{role}' is not a group with a final name in design/roles.json "
                           f"(principal {spec.get('principal')!r}, group_name {gname!r}) — nothing created; fix the "
                           "permission design first")
            to_create.append((role, name))
        else:
            missing.append(f"group '{name}'")
            print(f"{role}: MISSING - create the group '{name}' in Pleasanter (on dev: pls principals --env {env} "
                  "--create), then run pls principals again")
    created = []
    try:
        if to_create:
            admin = str(pr.get("admin") or "")
            if not re.fullmatch(r"User,\d+", admin):
                raise Fail(f"principals --create: envs.{env}.principals.admin is {admin or 'not set'} — the operator is "
                           "the member of every created group; bind it first (pls init / pls setup)")
            names = ", ".join(f"'{n}'" for _, n in to_create)
            if not _confirm(env, yes, f"creates {len(to_create)} group(s) on {env} (tenant-wide), member {admin}: {names}",
                            "the environment name"):
                raise Fail("not confirmed — no group created")
            for role, name in to_create:
                st, gid, text = client.create_group(name, f"pls: role {role} (design/roles.json)", [f"{admin},False"])
                if st != 200 or not gid:
                    raise Fail(f"{role}: creating group '{name}' answered HTTP {st} {text} — check the groups named "
                               f"'{name}' in Pleasanter before running it again")
                created.append(gid)
                again = _lookup_all(client, "/api/groups/get", "GroupName", name, "GroupId")
                if again != [gid]:
                    raise Fail(f"{role}: after creating group '{name}' (id {gid}) the lookup found {again} — check the "
                               "groups with that name in Pleasanter; nothing is retried")
                pr[role] = f"Group,{gid}"
                print(f"{role}: {pr[role]} (group '{name}' created, member {admin})")
    except H.UncertainOutcome as ex:
        raise Fail(f"{ex} — the group may exist now: run pls principals --env {env} (without --create) to bind it")
    finally:
        if created:
            LG.record_metric(groups_created=created, _env=env)
        wj(r / "environments.json", ev)
    return missing


def test_users(r: Path, env: str, yes: bool = False, remove: bool = False) -> int:
    """`pls test-users --env <dev env>` (ADR-0018 option C, ADR-0019 option B): one test user per Group role of
    design/roles.json, its API key in the operator's .pls/, and its membership of the role's group. Dev only (not a
    sandbox, writes allowed), typed confirmation. Returns 1 when a person must still issue a key (fallback B)."""
    import pls_http as H
    e = env_conf(r, env)
    if e.get("role") != "dev" or e.get("sandbox_of") or e.get("connection"):
        raise Fail(f"test-users: only on a dev environment that is not a sandbox ({env}: role {e.get('role')!r}, "
                   f"sandbox of {e.get('sandbox_of')!r}) — test users exist on dev only (ADR-0018)")
    rf = r / "design" / "roles.json"
    if not rf.exists():
        raise Fail("design/roles.json not found - the roles come from the permission design in P2")
    roles = rj(rf).get("roles") or {}
    _, conn, client = _client(r, env)
    try:
        H.assert_writable(e, conn, env)
    except H.TransportError as ex:
        raise Fail(str(ex))
    app = (e.get("pleasanter") or {}).get("app")
    try:
        index = rj(FRAMEWORK / "skills" / "pls-kb-pleasanter" / "references" / "probes" / "index.json")
        unverified = PV.kb_unverified(index, app)
    except ValueError:
        unverified = None
    may_issue = TU.screen_path_verified(index if unverified is not None else None, unverified)
    cf = H.connections_file(r)
    if cf.resolve().parent != (r / ".pls").resolve():
        raise Fail(f"test-users: the connections file {cf} is not the project's .pls/connections.json (PLS_CONNECTIONS) "
                   "— test users' passwords and keys are kept only under the project's .pls/ (CLAUDE.md Mandatory 1); "
                   "unset PLS_CONNECTIONS to run it")
    if remove:
        return remove_test_users(r, env, yes, roles, conn, client, cf)
    client_for = lambda k: H.Client(conn["url"], k, timeout=H.conn_timeout(conn))   # noqa: E731
    try:
        entries = TU.plan_roles(roles, e.get("principals") or {}, conn, r / ".pls", r.name, env, client, client_for)
    except (TU.TestUsersError, H.TransportError) as ex:
        raise Fail(f"test-users: {ex}")
    if not entries:
        print("no role with principal Group in design/roles.json — nothing to do")
        return 0
    work = [f"{x['role']}: {x['login']} — {', '.join(w)}" for x in entries for w in [TU.pending(x, may_issue)] if w]
    if not work and all(x["key_ok"] and not x["add_ref"] for x in entries):
        for x in entries:
            print(f"{x['role']}: {x['login']} (User,{x['uid']}) ready")
        return 0
    if not may_issue:
        print(f"keys are issued by a person: KB {TU.KB_ENTRY} (screen login and key issue) is not verified on "
              f"Pleasanter {app or 'unknown'} of {env} — record the version with pls version --env {env}")
    if work and not _confirm(env, yes, f"writes on {env} (tenant-wide users and groups):\n  " + "\n  ".join(work),
                             "the environment name"):
        raise Fail("not confirmed — nothing written")
    made: dict = {"test_users_created": [], "group_members_added": []}

    def log(**kw):
        for k, v in kw.items():
            made[k].append(v)

    def add_key_ref(role: str, ref: str) -> None:
        cur = rj(cf)
        keys = cur[env].setdefault("keys", {})
        if keys.get(role) not in (None, ref):          # the value may be a key typed by mistake: never shown
            raise TU.TestUsersError(f"{cf}: keys.{role} was set meanwhile — not replaced")
        keys[role] = ref
        wj(cf, cur)

    try:
        left = TU.write_test_users(entries, client, client_for, lambda: TU.ScreenSession(conn["url"], H.conn_timeout(conn)),
                                   may_issue, add_key_ref, log)
    except H.UncertainOutcome as ex:
        raise Fail(f"test-users: {ex} — run pls test-users --env {env} again: it looks the user and the group up first")
    except (TU.TestUsersError, H.TransportError) as ex:
        raise Fail(f"test-users: {ex}")
    finally:
        LG.record_metric(**{k: v for k, v in made.items() if v}, _env=env)
    for line in left:
        print(f"PERSON STEP — {line}")
    return 1 if left else 0


def remove_test_users(r: Path, env: str, yes: bool, roles: dict, conn: dict, client, cf: Path) -> int:
    """`pls test-users --env <dev env> --remove` (TD-24): delete the test users this machine can prove pls created
    here (password file and a key file whose key the API accepts now), then their key and password files and
    keys.<role>. Called after the guards of test_users (dev, not a sandbox, allow_write, the project's own connections
    file). Returns 1 when something is left for a person."""
    import pls_http as H
    client_for = lambda k: H.Client(conn["url"], k, timeout=H.conn_timeout(conn))   # noqa: E731
    try:
        entries, notes = TR.plan_removals(roles, conn, r / ".pls", r.name, env, client, client_for)
    except (TU.TestUsersError, H.TransportError) as ex:
        raise Fail(f"test-users --remove: {ex}")
    for line in notes:
        print(f"PERSON STEP — {line}")
    if not entries:
        print("no test user or test-user file of this project to remove")
        return 1 if notes else 0
    if not _confirm(env, yes, f"removes on {env} (tenant-wide users) and in .pls/:\n  " +
                    "\n  ".join(TR.what(x) for x in entries), "the environment name"):
        raise Fail("not confirmed — nothing removed")
    made: dict = {"test_users_delete_answered": [], "test_users_removed": []}

    def drop_key_ref(role: str, ref: str) -> None:
        cur = rj(cf)
        keys = cur[env].get("keys") or {}
        if keys.get(role) == ref:                      # only the test user's own reference, never another key
            del keys[role]
            wj(cf, cur)
    try:
        problems = TR.delete_and_clean(entries, client, drop_key_ref,
                                        lambda **kw: [made[k].append(v) for k, v in kw.items()])
    except (TU.TestUsersError, H.TransportError) as ex:
        raise Fail(f"test-users --remove: {ex} — run it again: it looks every user up first")
    finally:
        LG.record_metric(**{k: v for k, v in made.items() if v}, _env=env)
    for line in problems:
        print(f"PERSON STEP — {line}")
    return 1 if problems or notes else 0


def _git_first_commit(target: Path) -> str:
    import subprocess
    try:
        subprocess.run(["git", "init", "-q"], cwd=target, check=True, capture_output=True, timeout=30)
        subprocess.run(["git", "add", "-A"], cwd=target, check=True, capture_output=True, timeout=30)
        c = subprocess.run(["git", "commit", "-qm", "project created by pls init"], cwd=target, capture_output=True, text=True, timeout=30)
        return "git: first commit done" if c.returncode == 0 else "git: initialised; commit it yourself (" + (c.stderr.strip().splitlines() or ["?"])[-1] + ")"
    except (OSError, subprocess.SubprocessError):
        return "git: not found - run git init yourself"


# ---------------------------------------------------------------- HTTP transport commands (ADR-0008)

def _client(r: Path, env: str, key: str | None = None):
    import pls_http as H
    conn = H.load_connection(r, env)
    return H, conn, H.Client(conn["url"], H.resolve_key(conn, key), timeout=H.conn_timeout(conn))


def _confirm(release: str, yes: bool, what: str, token: str = "the release id") -> bool:
    """The person's confirmation of a write: --yes (given on their instruction), or `release` typed at a terminal.
    Typing counts only on a terminal: text piped into stdin is not a person and would be --yes without the flag."""
    if yes:
        return True
    print(what)
    typed = PP.typed(f"type {token} to confirm ({release}): ")
    if typed is None:
        print("not confirmed — nothing written (no terminal to type the confirmation: a person runs this command "
              "in a terminal, or passes --yes themselves)")
        return False
    if typed != release:
        print("not confirmed — nothing written")
        return False
    return True


STANDING_PERMISSION_COMMANDS = ("apply", "bootstrap", "migrate")      # ADR-0024: nothing else, never stg or prod


def _confirm_write(r: Path, cmd: str, env: str, release: str, yes: bool, what: str) -> str | None:
    """How a write to `env` is confirmed, or None when it is not: --yes (on the person's instruction), the standing
    permission for dev writes recorded in the person's words (ADR-0024: apply / bootstrap / migrate on role dev
    only), or the release id typed at a terminal. The result goes into the release records. Outside dev `--yes` is
    refused: a stg write is always typed by the person (Nam, 2026-11-21; re-score N-05)."""
    if yes:
        role = env_conf(r, env).get("role")
        if role != "dev":
            print(f"not confirmed — nothing written: --yes is for dev only; {env} has role {role!r}, where the person "
                  f"runs `pls {cmd} {release}` in their own terminal and types the release id")
            return None
        return "--yes"
    rec = PR.dev_writes(r, env) if cmd in STANDING_PERMISSION_COMMANDS else None
    if rec:
        print(what)
        print(f"confirmed by the standing permission for writes to {env}: {rec['_path']} ({rec['approver']}, "
              f"{rec.get('date')}) — revoke with pls profile set dev-writes off --env {env} (ADR-0024)")
        return f"standing permission ({rec['_path']}, {rec['approver']})"
    return "typed at a terminal" if _confirm(release, False, what) else None


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def http_cmd(r: Path, a) -> int:
    import pls_http as H
    try:
        if a.cmd == "http-check":
            e = env_conf(r, a.env)
            conn = H.load_connection(r, a.env)
            sid = next((v["id"] for v in e["sites"].values() if v.get("id")), None) or e.get("parent_id")
            if not sid:
                raise H.TransportError(f"{a.env}: no site id or parent_id to read")
            bad = 0
            seen: dict = {}
            for k in sorted(conn.get("keys") or {}):
                try:
                    v = H.resolve_key(conn, k)
                except H.TransportError:
                    continue
                if v in seen:
                    bad += 1
                    print(f"{a.env}: keys '{seen[v]}' and '{k}' are the SAME key — role tests would run with one user's rights")
                seen.setdefault(v, k)
            for k in (a.key or sorted(conn.get("keys") or {})):
                try:
                    c = H.Client(conn["url"], H.resolve_key(conn, k), timeout=H.conn_timeout(conn))
                    st, js, _ = c.call(f"/api/items/{sid}/getsite")
                    note = (f" ({js['Response']['Data'].get('Title')})" if st == 200 and js else
                            " — key valid, this user has no access to that site (expected for restricted roles)" if st in (403, 404) else
                            " — key REJECTED" if st == 401 else " — unexpected")
                    print(f"{a.env} key '{k}': getsite {sid} → HTTP {st}{note}")
                    bad += st not in (200, 403, 404)
                except H.TransportError as ex:
                    bad += 1
                    print(f"{a.env} key '{k}': {ex}")
            print(f"writes: {'allowed' if e.get('role') in H.WRITABLE_ROLES and conn.get('allow_write') is True else 'refused'} "
                  f"(role {e.get('role')!r}, allow_write {conn.get('allow_write')!r})")
            pin = FP.problem(r, FRAMEWORK)
            if pin:
                print(f"framework: {pin} — {'writes refused' if e.get('role') != 'dev' else 'a warning on dev'} (ADR-0022)")
            try:
                print(SE.describe(a.env, env_effects(r, e)))
            except ValueError as ex:
                bad += 1
                print(f"{a.env}: {ex} (ADR-0010)")
            rec = e.get("pleasanter") or {}
            build = None
            if rec:
                try:
                    build = PV.build_token(PV.fetch_login_page(conn["url"], timeout=5))
                except PV.PageError:
                    build = None
            if not rec:
                print(f"pleasanter: version not recorded — run `pls version --env {a.env}` (ADR-0009)")
            elif not build:
                print(f"pleasanter: recorded app {rec.get('app')}, build {rec.get('build')} — build NOT verified "
                      "(login page unreachable or token not found)")
            elif rec.get("build") and build != rec["build"]:
                print(f"pleasanter: WARNING build changed {rec['build']} → {build} since {rec.get('checked')} — "
                      f"run `pls version --env {a.env}` and record the new version (ADR-0009)")
            else:
                print(f"pleasanter: app {rec.get('app')}, build {rec.get('build')}, schema {rec.get('schema')} (checked {rec.get('checked')})")
            return 1 if bad else 0

        if a.cmd == "export":
            e = env_conf(r, a.env)
            _, _, c = _client(r, a.env)
            for site in a.site:
                if not e["sites"].get(site, {}).get("id"):
                    raise H.TransportError(f"site '{site}' has no id in {a.env}")
                out = r / ".pls" / "exports" / f"{a.env}-{site}-{_stamp()}.json"
                wj(out, c.export_site(e["sites"][site]["id"]))
                print(f"{site}: {out.relative_to(r)}")
            return 0

        if a.cmd == "migrate":
            rel = r / "releases" / a.release
            plan = load_plan(rel / "plan.json")
            migs = MI.dirs(plan)
            if not migs:
                raise H.TransportError(f"{a.release} carries no migration (release-plan --migration DIR)")
            e = env_conf(r, plan["env"])
            H_, conn, c = _client(r, plan["env"])
            H.assert_writable(e, conn, plan["env"])
            pin_guard(r, e, plan["env"])                  # before the confirmation: the pinned framework (ADR-0022)
            if e.get("role") != "dev":
                try:
                    GT.require(r, "G4", a.release, f"migrating data in {plan['env']}")
                except GT.GateError as ex:
                    raise H.TransportError(str(ex))
                records_shared_or_refuse(r)
            # a rollback skips the folders that sent nothing: a design rejected since must not block the way back
            check = [m for m in migs if not (a.rollback and MI.sent_nothing(MI.last(plan, m, "forward")))]
            probs = migration_problems(r, check) if check else []
            if not probs and not a.rollback:
                probs = planned_no_conversion_problems(r, plan, e.get("role"))
            if probs:
                raise H.TransportError(f"{a.release}: " + "; ".join(probs) + " (ADR-0004)")
            direction = "rollback" if a.rollback else "forward"
            todo, skipped, nothing_sent = [], [], []
            try:
                for m in migs:
                    if a.rollback and MI.sent_nothing(MI.last(plan, m, "forward")):
                        nothing_sent.append(m)           # its run sent no data: nothing of it to roll back; the others still are
                        continue
                    if (not a.rollback and plan.get("status") == "planned"
                            and (MI.last(plan, m, "forward") or {}).get("status") == "migrated"
                            and not MI.last(plan, m, "forward").get(NC.KEY)     # only read: checked again every time
                            and not MI.last(plan, m, "rollback")):  # a rolled-back folder is never skipped as done
                        skipped.append(m)            # done by an earlier run that stopped later: never sent twice
                        continue
                    why = MI.state_problem(plan, m, a.rollback)
                    if why:
                        raise MI.MigrateError(why)
                    mg = MI.load(r, m, a.rollback)
                    todo.append(dict(mg, site_id=MI.target(e, plan["env"], mg["site"])))
                if not todo and a.rollback:
                    raise MI.MigrateError("nothing to roll back: no folder of the release sent data (nothing-to-convert or no_conversion)")
                if not todo:                             # every folder migrated, none rolled back
                    raise MI.MigrateError(MI.state_problem(plan, skipped[0], False) + f" — next: pls apply {a.release}")
            except MI.MigrateError as ex:
                raise H.TransportError(f"{a.release}: {ex}")
            for m in skipped:
                print(f"{m}: already migrated by an earlier run — skipped, never sent twice")
            for m in nothing_sent:
                print(f"{m}: it sent no data (nothing to convert), so it has nothing to roll back; skipped")
            try:
                eff = env_effects(r, e)
                jobs = SE.declared_jobs(r)
            except ValueError as ex:
                raise H.TransportError(f"envs.{plan['env']} / {SE.JOBS_DIR.as_posix()}: {ex}")
            subject = "this migration"
            refusal, warning = SE.jobs_test_refusal(plan["env"], eff, jobs, subject)
            if not refusal and eff["mail"] not in SE.MAIL_SAFE:
                mailing = {}
                for t in todo:
                    els = sorted(SE.mail_elements(c.export_site(t["site_id"])["Response"]["Data"]["SiteSettings"]))
                    if els:
                        mailing[t["site_id"]] = els
                refusal = SE.test_refusal(plan["env"], eff, mailing, subject)
            if refusal:
                raise H.TransportError(refusal)
            if warning:
                print(warning)
            what = ", ".join(f"read-only check that {t['site']} ({t['site_id']}) holds 0 records visible to this key"
                             if t.get("nothing_to_convert") else
                             f"read-only check that backup/ of {t['dir']} equals the records of {t['site']} ({t['site_id']}) now; nothing "
                             f"is sent. The folder says {t['design']} (G2 {t['approved_by']}) converts no value: {t['reason']}"
                             if t.get(NC.KEY) else
                             f"{len(t['data'])} record(s) → {t['site']} ({t['site_id']}) keyed by {t['keys']}" for t in todo)
            if a.yes and any(t.get(NC.KEY) for t in todo):   # not asked, so say what is claimed and by which design
                print(what)
            confirmed = _confirm_write(r, "migrate", plan["env"], a.release, a.yes,
                                       f"{direction} migration of {a.release} in {plan['env']} ({conn['url']}): {what}")
            if not confirmed:
                return 1
            LG.record_metric(confirmed=confirmed)
            for t in todo:
                try:                                     # read again before each migration: a change stops the rest
                    write_guard_now(r, plan["env"], a.release, "migrating data")
                except H.TransportError as ex:
                    print(f"{a.release}: stopped before {t['dir']} — the write guard refuses now: {str(ex).rstrip('.')}. "
                          f"The migrations above are recorded in plan.json; once the guard allows it, pls migrate "
                          f"{a.release} sends only the ones not migrated yet")
                    return 1
                entry = MI.start(plan, t["dir"], direction, t["site"], len(t["data"]))
                entry.update(executed_by=LG.actor(r), confirmed=confirmed)    # how this run was confirmed (ADR-0024)
                if t.get("nothing_to_convert"):          # apply and --rollback read this entry, not the folder
                    entry.update(nothing_to_convert=True)
                if t.get(NC.KEY):
                    entry.update({NC.KEY: True, **{k: t[k] for k in ("design", "approved_by", "reason")}})
                wj(rel / "plan.json", plan)              # recorded before the call: a crash never looks like "not run"
                if t.get("nothing_to_convert"):          # read-only: the site must hold no record now; nothing is sent
                    try:
                        n = c.backup_records(t["site_id"])["count"]     # the records this key can see (KB D36)
                        entry.update(records_read=n)
                        res = ({"status": "migrated", "message": "nothing to convert: 0 records visible to this key (read live); "
                                                                 "nothing sent"}
                               if n == 0 else
                               {"status": "failed", "message": f"nothing-to-convert refused: {n} record(s) visible on the site now — "
                                                               "prepare a real conversion (data) with its backup and dry run"})
                    except H.TransportError as ex:
                        res = {"status": "failed", "message": f"could not read the site to confirm it is empty: {ex}"}
                elif t.get(NC.KEY):                      # read-only: the backup must be the site as it is now; nothing is sent
                    try:
                        live = c.backup_records(t["site_id"])
                        why, name = NC.backup_problem(MI.folder(r, t["dir"]), t["site_id"], live)
                        entry.update(records_read=live["count"], backup=name)
                        res = ({"status": "failed", "message": f"{why} — take a new one (pls backup --env {plan['env']} --site {t['site']} "
                                                               f"--out {t['dir']}/backup) and run pls migrate again"} if why else
                               {"status": "migrated", "message": f"no conversion: backup/{name} equals the {live['count']} record(s) "
                                                                 "visible to this key; nothing sent"})
                    except H.TransportError as ex:
                        res = {"status": "failed", "message": f"could not read the site to compare it with its backup: {ex}"}
                else:
                    res = H.migrate(c, t["site_id"], t["keys"], t["data"])
                    LG.record_target(env=plan["env"], release=a.release, written=[t["site_id"]])
                MI.finish(entry, res)
                wj(rel / "plan.json", plan)
                print(f"{t['dir']}: {direction} {res['status']} ({res['message']})")
                if res["status"] != "migrated":
                    print(f"{a.release}: stopped — " + ("nothing was sent" if t.get(NC.KEY) else
                                                        "nothing changed (D18); fix the data and run again" if res["status"] == "failed"
                                                        else "records may have changed: a person compares them with backup/"))
                    return 1
            print(f"{a.release}: {direction} migration done" + ("" if a.rollback else f" — next: pls apply {a.release}"))
            return 0

        if a.cmd == "apply":
            rel = r / "releases" / a.release
            plan = load_plan(rel / "plan.json")
            if not plan.get("sites"):
                raise H.TransportError("single-site plans: use pls release-plan (multi-site format) for the HTTP transport")
            e = env_conf(r, plan["env"])
            H_, conn, c = _client(r, plan["env"])
            H.assert_writable(e, conn, plan["env"])
            pin_guard(r, e, plan["env"])                  # before the confirmation: the pinned framework (ADR-0022)
            if e.get("role") != "dev":
                try:
                    GT.require(r, "G4", a.release, f"applying to {plan['env']}")
                except GT.GateError as ex:
                    raise H.TransportError(str(ex))
                records_shared_or_refuse(r)
            if plan.get("status") != "planned":
                raise H.TransportError(not_planned_message(a.release, plan))
            if MI.pending(plan):                         # ADR-0004 order: backup → conversion → configuration
                raise H.TransportError(f"{a.release}: migrations {MI.pending(plan)} have not run — pls migrate {a.release} first "
                                       "(ADR-0004: data is converted before the configuration changes)")
            if any((MI.last(plan, m, "forward") or {}).get(NC.KEY) for m in MI.dirs(plan)):
                probs = planned_no_conversion_problems(r, plan, e.get("role"))
                if probs:
                    raise H.TransportError(f"{a.release}: " + "; ".join(probs) + " (ADR-0004)")
            for s_ in plan["sites"]:                         # the plan's ids must be this env's own sites (ADR-0011)
                conf = e["sites"].get(s_) or {}
                if conf.get("id") != plan["per_site"][s_].get("site_id") or conf.get("shared_from") or \
                        (e.get("sandbox_of") and not conf.get("sandbox")):
                    raise H.TransportError(stale_site_message(a.release, s_, plan["per_site"][s_].get("site_id"),
                                                              plan["env"]))
            bad_step = plan_steps_problem(plan)          # the writes use steps/rollback, not per_site
            if bad_step:
                raise H.TransportError(f"{a.release}: {bad_step} — make a new release plan")
            files = {f.name: rj(f) for f in rel.glob("*.json") if f.name.startswith(("payload-", "rollback-"))}
            try:
                eff = env_effects(r, e)
            except ValueError as ex:
                raise H.TransportError(f"envs.{plan['env']}.{ex}")
            refusal, warning = SE.apply_refusal(plan["env"], eff, {s: plan["per_site"][s].get("side_effects") for s in plan["sites"]})
            pj = plan.get("jobs")                            # None: planned before the jobs check
            if pj is not None and SE.bad_plan_jobs(pj):
                raise H.TransportError(f"{a.release}: {SE.bad_plan_jobs(pj)} — make a new release plan (ADR-0012)")
            try:
                declared = bool(SE.declared_jobs(r))
                if pj is not None and pj.get("fingerprints") is not None and \
                        SE.fingerprints(rendered_jobs(r, e)) != pj["fingerprints"]:
                    raise H.TransportError(f"{a.release}: the scheduled scripts in git (or the environment values they use) "
                                           "changed since the plan — make a new release plan (ADR-0012)")
            except (ValueError, Fail) as ex:
                raise H.TransportError(f"{SE.JOBS_DIR.as_posix()}: {ex} (ADR-0012)")
            jrefusal, jwarning = SE.jobs_apply_refusal(plan["env"], eff, pj["changed"] if pj is not None else None, declared)
            refusal = "\n".join(x for x in (refusal, jrefusal) if x)
            manual = (pj or {}).get("manual_step")
            # the manual step comes after the sites are applied: if the apply is rolled back, nothing is copied
            warning = "\n".join(x for x in (warning, jwarning, manual and "after the sites are applied, this release has a "
                                             "manual step for scheduled scripts (ADR-0012); pls prints it then") if x)
            if refusal:
                raise H.TransportError(refusal)
            if warning:
                print(warning)
            confirmed = _confirm_write(r, "apply", plan["env"], a.release, a.yes,
                                       f"apply {a.release} to {plan['env']} ({conn['url']}): {' → '.join(plan['sites'])}, "
                                       f"{plan.get('classification')}" + (f"\n{warning}" if warning else ""))
            if not confirmed:
                return 1
            # A nothing-to-convert migration holds only while its site stays empty, a no_conversion one only while the
            # backup is the site as it is: read each such site again now, after
            # the confirmation and right before the first write (ADR-0004). A record created after this read and
            # before updatesite is not caught: Pleasanter has no conditional write.
            for mig in MI.dirs(plan):
                run = MI.last(plan, mig, "forward") or {}
                if not MI.sent_nothing(run):
                    continue
                sid = (plan["per_site"].get(run.get("site")) or {}).get("site_id")
                if sid is None:
                    raise H.TransportError(f"{a.release}: {mig} checked site {run.get('site')!r}, which is not in this release — "
                                           "nothing written; make a new release plan (ADR-0004)")
                live = c.backup_records(sid)
                if run.get(NC.KEY):
                    try:                             # the design may have been edited or rejected since migrate
                        doc = MI.load(r, mig, False)
                    except MI.MigrateError as ex:
                        raise H.TransportError(f"{a.release}: {ex} — nothing written (ADR-0004)")
                    if not doc.get(NC.KEY) or doc["site"] != run.get("site"):
                        raise H.TransportError(f"{a.release}: {mig} is not the no_conversion folder pls migrate checked — nothing "
                                               f"written; run pls migrate {a.release} again (ADR-0004)")
                    why, _ = NC.backup_problem(MI.folder(r, mig), sid, live)
                    if why:
                        raise H.TransportError(f"{a.release}: {mig}: {why} — nothing written; take a new backup into the folder "
                                               f"and run pls migrate {a.release} again (ADR-0004)")
                    continue
                n = live["count"]
                if n:
                    raise H.TransportError(f"{a.release}: {mig} was migrated as nothing to convert, but {n} record(s) are visible "
                                           f"on {run['site']} now — nothing written; prepare a real conversion (data) with its "
                                           "backup and dry run in a new release (ADR-0004)")
            # Recorded before the first write: if the process dies mid-way, the release is not "planned" any more,
            # so it cannot be applied again blindly; `pls mark-applied` reads the sites back and records the state.
            plan.update(status="applying", apply_started_at=_now())
            wj(rel / "plan.json", plan)
            # Who ran it and how it was confirmed stay in the release folder, not only in the run log. The name is
            # the run-log actor (PLS_ACTOR or git user.name): self-asserted, not an identity check (ADR-0014 TB-2).
            ran = {"executed_by": LG.actor(r), "confirmed": confirmed}
            LG.record_metric(confirmed=confirmed)
            try:
                res = H.apply_release(c, plan, files, guard=lambda: write_guard_now(r, plan["env"], a.release))
            except H.TransportError as ex:           # only the preflight reads raise: nothing was written
                res = {"status": "refused", "log": [f"preflight: {ex}"]}
            except Exception as ex:                  # unknown point of failure: keep "applying" and leave evidence
                wj(rel / "apply-log.json", {"transport": "http", "at": _now(), **ran, "status": "applying",
                                            "error": f"{type(ex).__name__}: {ex}"})
                raise
            if res["status"] in ("rolled-back", "recovery-required"):
                # The read-back decides: "rolled-back" only when every touched site equals its rollback file
                # (a failing site may have refused its restore too, yet never changed).
                bad = restore_readback(c, plan, files, e, res["touched"])
                res = dict(res, status="recovery-required" if bad else "rolled-back",
                           log=res["log"] + (bad or ["read-back: every touched site equals its rollback file"]))
            for line in res["log"]:
                print(line)
            wj(rel / "apply-log.json", {"transport": "http", "at": _now(), **ran, **res})
            plan.update(status="planned" if res["status"] == "refused" else res["status"], apply_finished_at=_now())
            wj(rel / "plan.json", plan)
            LG.record_metric(sites=len(plan["sites"]), apply_status=res["status"])
            LG.record_target(env=plan["env"], release=a.release,
                             written=[plan["per_site"][s_]["site_id"] for s_ in res.get("touched") or []])
            if res["status"] != "applied-unverified":
                print(apply_outcome_message(a.release, plan, res))
                return 1
            exports = []
            for site in plan["sites"]:
                out = r / ".pls" / "exports" / f"{plan['env']}-{site}-after-{a.release}.json"
                wj(out, c.export_site(plan["per_site"][site]["site_id"]))
                exports += ["--export", f"{site}={out}"]
            rc = main(["mark-applied", a.release, *exports])
            if manual:
                print(manual)
            return rc

        if a.cmd == "bootstrap":
            bp = r / "releases" / a.release / "bootstrap.json"
            plan = load_plan(bp)
            e = env_conf(r, plan["env"])
            bad_step = bootstrap_steps_problem(plan, e)
            if bad_step:
                raise H.TransportError(f"{a.release}: {bad_step} — make a new bootstrap plan")
            if plan.get("status") == "created":
                raise H.TransportError(f"{a.release} was already created ({plan.get('created')}) — never create twice (S1)")
            done = set(plan.get("created") or {}) | {s for s, v in e["sites"].items() if v.get("id")}
            unsure = plan.get("uncertain")
            if unsure and unsure not in done and unsure not in (a.absent or []):
                raise H.TransportError(
                    f"{a.release}: the last run got no answer while creating '{unsure}' — it may exist now. A person checks "
                    f"the folder {plan['parent_id']} in Pleasanter: if it exists, pls bind --env {plan['env']} "
                    f"--release {a.release} --created {unsure}=<id>; if it does not, pls bootstrap {a.release} --absent {unsure}")
            plan = dict(plan, steps=[s for s in plan["steps"] if s["site"] not in done])
            if not plan["steps"]:
                print(f"{a.release}: every site already has an id — nothing to create")
                return 0
            _, conn, c = _client(r, plan["env"])
            H.assert_writable(e, conn, plan["env"])
            pin_guard(r, e, plan["env"])                  # before the confirmation: the pinned framework (ADR-0022)
            if e.get("role") != "dev":
                try:
                    GT.require(r, "G4", a.release, f"creating sites in {plan['env']}")
                except GT.GateError as ex:
                    raise H.TransportError(str(ex))
                records_shared_or_refuse(r)
            confirmed = _confirm_write(r, "bootstrap", plan["env"], a.release, a.yes,
                                       f"create {[s['site'] for s in plan['steps']]} under {plan['parent_id']} in "
                                       f"{plan['env']} ({conn['url']}) — undo is manual (ADR-0007)")
            if not confirmed:
                return 1
            LG.record_metric(confirmed=confirmed)
            # Who ran it and how it was confirmed, one entry per run, in a file of its own: bootstrap.json is covered by
            # the G4 digest, so writing it here would refuse the re-run of a partial stg bootstrap (ADR-0024).
            blog = bp.with_name("bootstrap-log.json")
            runs = (rj(blog).get("runs") or []) if blog.exists() else []
            wj(blog, {"runs": runs + [{"at": _now(), "executed_by": LG.actor(r), "confirmed": confirmed,
                                       "sites": [s["site"] for s in plan["steps"]]}]})
            def in_flight(site: str) -> None:
                # Written before the request: a run that dies between the server creating the site and pls binding
                # its id (killed process, power loss) leaves the same record as an unanswered request, and the
                # re-run waits for a person instead of creating the site a second time.
                wj(bp, dict(rj(bp), uncertain=site))

            res = H.bootstrap(c, plan, before=in_flight,
                              guard=lambda: write_guard_now(r, plan["env"], a.release, "creating sites"))
            LG.record_target(env=plan["env"], release=a.release, written=list(res["created"].values()))
            for line in res["log"]:
                print(line)
            if res["created"]:
                bind(r, plan["env"], a.release, res["created"])
            rec = rj(bp)                                 # every request was answered: no site is in flight any more
            if res["status"] == "uncertain":
                rec["uncertain"] = res["uncertain"]
            else:
                rec.pop("uncertain", None)
            wj(bp, rec)
            if res["status"] == "uncertain":
                print(f"{a.release}: OUTCOME UNKNOWN for '{res['uncertain']}' — it may have been created. Check the folder "
                      f"before any re-run; pls bootstrap refuses until it is bound or confirmed absent.")
            return 0 if res["status"] == "created" else 1

        if a.cmd == "test":
            e = env_conf(r, a.env)
            conn = H.load_connection(r, a.env)
            cache: dict = {}

            def clients(role):
                k = role or conn.get("default_key") or "admin"
                if k not in cache:
                    cache[k] = H.Client(conn["url"], H.resolve_key(conn, k), timeout=H.conn_timeout(conn))
                return cache[k]
            H.assert_writable(e, conn, a.env)        # tests create records (TD-14b)
            fixtures = dict(x.split("=", 1) for x in a.var)
            missing = sorted({f"{sp_['id']}:{k}" for f in a.specs for sp_ in rj(Path(f))
                              for k, v in (sp_.get("vars") or {}).items() if str(v).startswith("<") and k not in fixtures})
            if missing:                                  # TD-14c: never send a literal "$name"
                raise H.TransportError("fixtures not given (use --var NAME=VALUE): " + ", ".join(missing))
            specs = []
            for f in a.specs:
                for spec in from_refs(rj(Path(f)), e):
                    if spec.get("vars") or fixtures:
                        spec["vars"] = {**{k: v for k, v in (spec.get("vars") or {}).items() if not str(v).startswith("<")}, **fixtures}
                    specs.append(spec)
            # A role test run with another role's key is worse than useless: refusals it expects may succeed
            # (slice #3: a 社員 test with the admin key deleted its fixture). Refuse before sending anything.
            roles = {x for sp_ in specs for x in [sp_.get("as_key")] + [st.get("as_key") for st in sp_["steps"]] if x}
            vals = {}
            for role in sorted(roles | {conn.get("default_key") or "admin"}):
                v = H.resolve_key(conn, role)
                if v in vals:
                    raise H.TransportError(f"keys '{vals[v]}' and '{role}' are the same key — use a key created by a user of each role")
                vals[v] = role
            sid = e["sites"][a.site]["id"]
            # Tests write only to the environment's own sites: a site id that environments.json does not list for
            # this env is another application on the same server; a sandbox's shared sites are the base's data.
            all_ids = {v["id"] for v in e["sites"].values() if v.get("id")}
            own = {str(v["id"]) for v in e["sites"].values() if v.get("id") and not v.get("shared_from")
                   and (v.get("sandbox") or not e.get("sandbox_of"))}
            hit = sorted({x for sp_ in specs if SE.test_writes(sp_) for x in SE.test_sites(sp_, sid, all_ids)} - own)
            if hit:
                raise H.TransportError(
                    f"{a.env}: these tests may write to sites {hit} that are not this environment's own "
                    + (f"(shared {e['sandbox_of']} sites; a --var record counts for every site) — refused (ADR-0011)"
                       if e.get("sandbox_of") else "(not in environments.json for it) — refused"))
            # Outside dev, records are created, changed and deleted (deletes cannot be undone) only with the person's
            # word: the G4 approval of the release under test, or their confirmation of this run.
            if e.get("role") != "dev" and any(SE.test_writes(sp_) for sp_ in specs):
                pin_guard(r, e, a.env)
                if a.release:
                    try:
                        GT.require(r, "G4", a.release, f"tests that change records in {a.env}")
                    except GT.GateError as ex:
                        raise H.TransportError(str(ex))
                    records_shared_or_refuse(r)
                    target = load_plan(r / "releases" / a.release / "plan.json").get("env")
                    if target != a.env:
                        raise H.TransportError(f"{a.release} is a release for {target!r}, not {a.env!r} — its G4 does not "
                                               f"cover tests in {a.env}")
                elif a.yes:                    # outside dev the person types it (re-score N-05)
                    print(f"not confirmed — nothing written: --yes is for dev only; without --release <R> (its G4) "
                          f"the person runs this test in their own terminal and types {a.env}")
                    return 1
                elif records_shared_or_refuse(r) or not _confirm(a.env, False, f"{len(specs)} test(s) create, change or delete records in {a.env} "
                                                f"({conn['url']}); no --release with a G4 approval was named",
                                  token="the environment name"):
                    return 1
            try:
                eff = env_effects(r, e)
            except ValueError as ex:
                raise H.TransportError(f"envs.{a.env}.{ex}")
            if any(SE.test_writes(sp_) for sp_ in specs):    # jobs first: local files only, no server call (ADR-0012)
                try:
                    jobs = SE.declared_jobs(r)
                except ValueError as ex:
                    raise H.TransportError(f"{SE.JOBS_DIR.as_posix()}: {ex} (ADR-0012)")
                refusal, warning = SE.jobs_test_refusal(a.env, eff, jobs)
                if refusal:
                    raise H.TransportError(refusal)
                if warning:
                    print(warning)
            if eff["mail"] not in SE.MAIL_SAFE:
                all_sites = {v["id"] for v in e["sites"].values() if v.get("id")}
                written = sorted({x for sp_ in specs if SE.test_writes(sp_) for x in SE.test_sites(sp_, sid, all_sites)})
                mailing = {}
                for x in written:
                    live = clients(None).export_site(x)["Response"]["Data"]["SiteSettings"]
                    els = sorted(SE.mail_elements(live))
                    if els:
                        mailing[x] = els
                refusal = SE.test_refusal(a.env, eff, mailing)
                if refusal:
                    raise H.TransportError(refusal)
            res = H.run_tests(clients, sid, specs, a.env)
            res["executed_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
            res["specs"] = [str(Path(f)) for f in a.specs]
            # same form as the browser runner (UTC), so coverage orders the result files of both transports
            res["executed_at"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            for t in res["tests"]:
                print(f"{t['status']:13} {t['id']:6} as {t['as']:8} {t.get('title') or ''}")
                if t["status"] not in ("pass", "pass-api-only"):
                    for line in t["log"]:
                        print(f"      {line}")
            name = "-".join(Path(f).stem for f in a.specs)
            out = Path(a.out) if a.out else r / "tests" / "results" / f"{a.env}-{datetime.now():%Y%m%d}-{name}-http.json"
            wj(out, res)
            LG.record_metric(tests=len(res["tests"]), passed=sum(t["status"] in ("pass", "pass-api-only") for t in res["tests"]))
            print(f"results: {out}")
            return 0 if all(t["status"] in ("pass", "pass-api-only") for t in res["tests"]) else 1

        if a.cmd == "kb-verify":
            e = env_conf(r, a.env)
            if e.get("role") != "dev" or e.get("sandbox_of"):
                raise H.TransportError("kb-verify creates probe sites: only on a dev environment (not a sandbox)")
            parent = str((e.get("values") or {}).get("kb_probe_parent") or "")
            app_ids = {int(v["id"]) for v in e["sites"].values() if v.get("id")} | {int(e.get("parent_id") or 0)}
            if not parent.isdigit() or int(parent) == 0 or int(parent) in app_ids:
                raise H.TransportError(f"envs.{a.env}.values.kb_probe_parent: the id of a folder for probe sites only, created and "
                                       "recorded by a person — not 0, not the app's folder or one of its sites (ADR-0009)")
            parent_i = int(parent)
            try:
                uid = KV.admin_uid(e.get("principals"))
            except ValueError as ex:
                raise H.TransportError(str(ex))
            _, conn, c = _client(r, a.env)
            H.assert_writable(e, conn, a.env)
            st_, js, _ = c.call(f"/api/items/{parent_i}/getsite")
            if st_ != 200 or ((js or {}).get("Response") or {}).get("Data", {}).get("ReferenceType") != "Sites":
                raise H.TransportError(f"kb_probe_parent {parent_i} is not a folder this key can read (HTTP {st_})")
            kb = FRAMEWORK / "skills" / "pls-kb-pleasanter"
            try:
                probes = KV.load_probes(kb)
            except (OSError, ValueError, KeyError) as ex:
                raise H.TransportError(f"probes: {ex}")
            guarded = [p["_name"] for p in probes if KG.is_guarded(p)]
            if not _confirm("kb-verify", a.yes, f"kb-verify writes {sum(len(KV.probe_sites(p)) for p in probes)} probe site(s) "
                                                f"({len(probes)} probes) and test records under folder "
                                                f"{parent_i} in {a.env} ({conn['url']})" +
                                                (f"; with a server script or a test user's key (ADR-0025): {', '.join(guarded)}"
                                                 if guarded else ""), token="the command name"):
                return 1
            role_clients: dict = {}

            def probe_client(role):                  # a declared role's test-user key (checked by KG.not_runnable)
                if not role:
                    return c
                if role not in role_clients:
                    role_clients[role] = H.Client(conn["url"], H.resolve_key(conn, role), timeout=H.conn_timeout(conn))
                return role_clients[role]
            state_f = r / ".pls" / f"kb-probes-{a.env}.json"
            state = rj(state_f) if state_f.exists() else {}
            if state.get("url") != conn["url"] or state.get("parent") != parent_i:
                state = {"url": conn["url"], "parent": parent_i, "sites": {}}     # another server or folder: never reuse
            schema = (e.get("pleasanter") or {}).get("schema") or 1.017
            rows, results = [], {}
            for p in probes:
                name, log, status = p["_name"], [], "pass"
                row = {"entry": p["entry"], "probe": name, "status": "pass", "log": log}
                is_g = KG.is_guarded(p)
                why = KG.not_runnable(p, a.env, e, conn, Path(conn.get("_dir") or r / ".pls")) if is_g else None
                if why:                                  # decided before anything is written for this probe
                    row["status"] = results[name] = "error"
                    log.append(f"not run: {why}")
                    rows.append(row)
                    continue
                psites = KV.probe_sites(p)               # main first, then the probe's further sites (ADR-0026)
                own: dict = {}                           # key → id, only for sites created or proven this probe's

                def is_own(ps):
                    return lambda site: KV.is_own_probe_site(site, ps["state"], ps["rt"], parent_i, app_ids)
                try:
                    for ps in psites:
                        sid = state["sites"].get(ps["state"])
                        if sid:
                            code, sjs, _ = c.call(f"/api/items/{sid}/getsite")
                            if code == 404:
                                sid = None
                            elif code != 200:
                                raise H.TransportError(f"getsite {sid} → HTTP {code}")
                            elif not is_own(ps)(sjs["Response"]["Data"]):
                                raise H.TransportError(f"site {sid} in the state file is not this probe's site (folder, title or "
                                                       f"type differ) — nothing written; check .pls/kb-probes-{a.env}.json")
                        if not sid:
                            code, cjs, text = c.call(f"/api/items/{parent_i}/createsite",
                                                     {"Title": KV.TITLE.format(ps["state"]), "ReferenceType": ps["rt"],
                                                      "Body": "", "SiteSettings": {}})
                            if code != 200 or not (cjs or {}).get("Id"):
                                raise H.TransportError(f"createsite → HTTP {code}")
                            sid = int(cjs["Id"])
                            state["sites"][ps["state"]] = sid
                            wj(state_f, state)
                        own[ps["key"]] = sid
                    sid = row["site_id"] = own["main"]
                    if len(psites) > 1:
                        row["site_ids"] = dict(own)
                    saved_ok = True
                    pvars = {"admin_uid": uid} | {f"group_{role}": str((e.get("principals") or {})[role]).split(",")[1]
                                                  for role in (p.get("roles") or {})}   # bound: KG.not_runnable

                    def site_body(ps, site_settings, p=p, own=own, pvars=pvars):
                        """updatesite body for one of the probe's own sites: ${probe_site:…} and $admin_uid /
                        $group_<role> replaced (ADR-0026, ADR-0027); the roles' grant while the probe runs."""
                        settings = {"Version": schema, "ReferenceType": ps["rt"],
                                    **KV.substitute_sites(KV.substitute_vars(site_settings, pvars), own)}
                        body = {"Title": KV.TITLE.format(ps["state"]), "ReferenceType": ps["rt"], "Body": "", "SiteSettings": settings}
                        if p.get("roles"):                 # the role's group may use the probe site (D15 shape)
                            body.update(InheritPermission=own[ps["key"]], Permissions=KG.permissions(p, uid, e.get("principals") or {}))
                        return body

                    def site_ops(st, _vars, psites=psites, own=own, pvars=pvars):
                        """A settings / settings_partial step (ADR-0027): only on one of the probe's own sites, proven
                        its own by getsite right before the write; the content rules were checked in the file."""
                        ps = next(x for x in psites if x["key"] == (st.get("site_key") or "main"))
                        sid_ = own[ps["key"]]
                        code, sjs, _ = c.call(f"/api/items/{sid_}/getsite")
                        if code != 200 or not is_own(ps)(((sjs or {}).get("Response") or {}).get("Data") or {}):
                            raise H.TransportError(f"{st['op']}: site {sid_} is not this probe's site (getsite → HTTP {code}) "
                                                   "— nothing written")
                        if st["op"] == "settings":
                            code, js, _ = c.call(f"/api/items/{sid_}/updatesite", site_body(ps, st["SiteSettings"]))
                        else:                              # body shape of updatesitesettings: not read (ADR-0027 open question)
                            code, js, _ = c.call(f"/api/items/{sid_}/updatesitesettings",
                                                 KV.substitute_sites(KV.substitute_vars(st["body"], pvars), own))
                        want = st.get("expectHttp") or 200
                        where = "" if ps["key"] == "main" else f" {ps['key']}"
                        msg = f" {(js or {}).get('Message')}" if (js or {}).get("Message") else ""
                        return code == want, [f"{'ok ' if code == want else 'NG '} {st['op']}{where} → HTTP {code} "
                                              f"(expected {want}){msg}"]

                    for ps in psites:
                        body = site_body(ps, ps["settings"])
                        code, _, _ = c.call(f"/api/items/{own[ps['key']]}/updatesite", body)
                        want = p.get("expect_save", 200) if ps["key"] == "main" else 200
                        ok = code == want
                        where = "" if ps["key"] == "main" else f" {ps['key']}"
                        log.append(f"{'ok' if ok else 'NG'} save{where} → HTTP {code} (expected {want})")
                        status = status if ok else "fail"
                        saved_ok = saved_ok and ok and code == 200
                        if ps["key"] == "main" and not saved_ok:
                            break                            # a main site that is expected to refuse: nothing more to save
                    if saved_ok:
                        data = c.export_site(sid)["Response"]["Data"]
                        for path, exp in (p.get("expect_stored") or {}).items():
                            act = KV.get_path(data["SiteSettings"], path)
                            good = H._check(act, KV.substitute_sites(KV.substitute_vars(exp, pvars), own))   # ids as sent (ADR-0027)
                            log.append(f"{'ok' if good else 'NG'} stored {path} = {json.dumps(act, ensure_ascii=False)}")
                            status = status if good else "fail"
                        server_day = None
                        if p.get("server_dates"):
                            server_day = datetime.fromisoformat(str(data["UpdatedTime"])[:19]).date()
                            log.append(f"server date {server_day}")
                        vars_ = KV.date_vars(server_day) | {"admin_uid": uid}
                        vars_ |= {f"group_{role}": str((e.get("principals") or {})[role]).split(",")[1]
                                  for role in (p.get("roles") or {})}           # bound: checked by KG.not_runnable
                        specs = [dict(t, vars=dict(vars_),
                                      steps=[{**{k: v for k, v in st.items() if k != "site"},
                                              "site_key": st.get("site") or "main"} if st.get("op") in KV.SETTINGS_OPS
                                             else dict(st, site=own[st["site"]]) if "site" in st else st
                                             for st in t.get("steps") or []])
                                 for t in p.get("tests") or []]
                        if specs:
                            res = H.run_tests(probe_client, sid, specs, a.env, confine=True, site_ops=site_ops)
                            for t in res["tests"]:
                                log += [x.strip() for x in t["log"] if x.strip()]   # passing checks are evidence too
                                if t["status"] == "error":    # a refusal or a broken call is not evidence (I9)
                                    status = "error"
                                elif t["status"] not in ("pass", "pass-api-only") and status != "error":
                                    status = "fail"
                    if not is_g:                             # leave the probe sites usable in the UI (D21)
                        for ps in psites:
                            if not ps["teardown"]:
                                continue
                            td = {"Version": schema, "ReferenceType": ps["rt"],
                                  **KV.substitute_sites(ps["teardown"].get("SiteSettings") or {}, own)}
                            code, _, _ = c.call(f"/api/items/{own[ps['key']]}/updatesite",
                                                {"Title": KV.TITLE.format(ps["state"]), "ReferenceType": ps["rt"],
                                                 "Body": "", "SiteSettings": td})
                            log.append(f"teardown{'' if ps['key'] == 'main' else ' ' + ps['key']} → HTTP {code}")
                            if code != 200:
                                raise H.TransportError(f"teardown failed (HTTP {code}): the probe site may stay broken in the UI")
                except (H.TransportError, KeyError, TypeError, ValueError) as ex:
                    status = "error"
                    log.append(str(ex))
                finally:                                     # also after an unexpected error or Ctrl-C
                    if is_g:                                 # every own site: no script, no grant, then deleted
                        for ps in reversed(psites):          # further sites first, the main site last
                            own_sid = own.get(ps["key"])     # set only for a site created or proven to be this probe's
                            if not own_sid:
                                continue
                            td_src = (ps["teardown"] or {}).get("SiteSettings") or {}
                            if KV.site_refs(td_src) - set(own):      # names a site that was never created
                                log.append(f"teardown of {ps['key']} names a site not created — saved empty")
                                td_src = {}
                            td = {"Version": schema, "ReferenceType": ps["rt"], **KV.substitute_sites(td_src, own)}
                            td.pop("ServerScripts", None)
                            body = {"Title": KV.TITLE.format(ps["state"]), "ReferenceType": ps["rt"], "Body": "", "SiteSettings": td}
                            if p.get("roles"):
                                body.update(InheritPermission=own_sid, Permissions=KG.permissions({}, uid, {}))
                            try:
                                code, _, _ = c.call(f"/api/items/{own_sid}/updatesite", body)
                            except H.TransportError as ex:
                                code = str(ex)
                            log.append(f"teardown → HTTP {code}")
                            if code != 200:
                                status = "error"
                                log.append(f"teardown failed: site {own_sid} may still hold the probe's server script or "
                                           "permissions — a person removes them in Pleasanter")
                            # then delete the site, and believe it only when getsite no longer finds it (ADR-0025)
                            gone, why_kept = KG.delete_probe_site(c, own_sid, is_own(ps))
                            log.append(why_kept or f"site {own_sid} deleted (deletesite, then getsite no longer finds it)")
                            if gone:
                                state["sites"].pop(ps["state"], None)
                                wj(state_f, state)
                            else:
                                status = "error"
                if p.get("observe") and status in ("pass", "fail"):   # recorded, not judged: read the log
                    status = "observed"
                row["status"] = status
                results[name] = status
                rows.append(row)
            for row in rows:                                         # a probe whose control failed proves nothing
                ctl = next((p.get("control") for p in probes if p["_name"] == row["probe"]), None)
                if ctl and results.get(ctl) != "pass" and row["status"] == "pass":
                    row["status"] = "inconclusive"
                    row["log"].append(f"control {ctl} did not pass")
            entries = set(re.findall(r"^\| (D\d+[a-z]?) \|", (kb / "references" / "behaviours.md").read_text(encoding="utf-8"), re.M))
            no_probe = sorted(entries - {x["entry"] for x in rows}, key=KV.entry_key)
            today = datetime.now().astimezone().date().isoformat()
            out = r / "ops" / "kb-verify" / f"{today}-{a.env}.md"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(KV.report(a.env, e.get("pleasanter"), rows, no_probe, today), encoding="utf-8", newline="\n")
            wj(out.with_suffix(".json"), {"env": a.env, "pleasanter": e.get("pleasanter"), "date": today, "probes": rows,
                                          "entries": KV.entry_results(rows), "without_probe": no_probe})
            for x in rows:
                print(f"{x['status']:12} {x['entry']:4} {x['probe']}")
            ent = KV.entry_results(rows)
            print(f"{sum(v == 'pass' for v in ent.values())}/{len(ent)} entries verified on {a.env} "
                  f"(Pleasanter {(e.get('pleasanter') or {}).get('app', 'unknown')}) → {out.relative_to(r)}")
            if any(x["status"] == "error" for x in rows):
                return 2
            return 0 if all(v == "pass" for v in ent.values()) else 1

        if a.cmd == "adopt-package":
            return adopt_package(r, a)

        if a.cmd == "adopt":
            adopt_check_name(a.name)
            env_conf(r, a.env)
            _, _, c = _client(r, a.env)
            exp = c.export_site(a.site)                      # the only call to Pleasanter: getsite (read)
            stamp = _stamp()
            out = r / ".pls" / "exports" / f"{a.env}-{a.name}-adopt-{stamp}.json"
            wj(out, exp)
            return adopt(r, a.env, a.name, exp, datetime.now().astimezone().date().isoformat(), stamp)

        if a.cmd == "version" and a.from_package:
            env_conf(r, a.env)
            ev = rj(r / "environments.json")
            e = ev["envs"][a.env]
            if a.app:
                raise Fail("--app and --from-package exclude each other: the package states its own version")
            try:
                pkg = rj(Path(a.from_package))
                if not CMP.is_package(pkg):
                    raise ValueError("not a site package (no HeaderInfo/Sites)")
                ids = {int(x["SiteId"]) for x in pkg["Sites"] if x.get("SiteId") is not None}
                sid = next((v["id"] for v in e["sites"].values() if v.get("id") in ids), None)
                doc, info = CMP.from_package(pkg, sid or next(iter(sorted(ids)), None))
            except (OSError, ValueError, TypeError, KeyError) as ex:
                raise Fail(f"--from-package {a.from_package}: {ex}")
            old = e.get("pleasanter") or {}
            if old.get("package_time") and info.get("package_time") and info["package_time"] < old["package_time"]:
                raise Fail(f"the package ({info['package_time']}) is older than the recorded one ({old['package_time']})")
            new, msgs = PV.record_from_package(old, info.get("app"), PV.schema_version(doc["Response"]["Data"]),
                                               info.get("package_time"), datetime.now().astimezone().date().isoformat())
            e["pleasanter"] = new
            wj(r / "environments.json", ev)
            print(f"{a.env}: app {new['app']}, schema {new['schema']}, build {new['build']} (from {new['source']})")
            msgs = msgs + kb_check({a.env: new["app"]})[1]
            for m_ in msgs:
                print(f"  {m_}")
            return 0 if new["app"] != PV.UNKNOWN else 1

        if a.cmd == "version":
            env_conf(r, a.env)                               # unknown env → clear error, not a traceback
            ev = rj(r / "environments.json")
            e = ev["envs"][a.env]
            conn = H.load_connection(r, a.env)
            try:
                build = PV.build_token(PV.fetch_login_page(conn["url"]))
            except PV.PageError as ex:
                raise H.TransportError(f"{a.env}: login page not readable ({ex})")
            client = H.Client(conn["url"], H.resolve_key(conn, None), timeout=H.conn_timeout(conn))
            schema = None
            for sid in [v["id"] for v in (e.get("sites") or {}).values() if v.get("id")] + [e.get("parent_id")]:
                if not sid:
                    continue
                try:                                         # first site this key can read
                    schema = PV.schema_version(client.export_site(sid)["Response"]["Data"])
                    break
                except H.TransportError:
                    continue
            new, msgs = PV.update_record(e.get("pleasanter"), build, schema, a.app, datetime.now().astimezone().date().isoformat())
            e["pleasanter"] = new
            wj(r / "environments.json", ev)
            print(f"{a.env}: app {new['app']}, build {new['build']}, schema {new['schema']}")
            msgs = msgs + kb_check({a.env: new["app"]})[1]
            for m in msgs:
                print(f"  {m}")
            return 1 if new["app"] == PV.UNKNOWN or not build or schema is None else 0

        if a.cmd == "backup":
            e = env_conf(r, a.env)
            _, _, c = _client(r, a.env)
            b = c.backup_records(e["sites"][a.site]["id"])
            out = Path(a.out) / f"{a.env}-{a.site}-{_stamp()}.json"
            wj(out, b)
            print(f"{b['count']} record(s) → {out}  (never commit backups, I7)")
            return 0
    except H.TransportError as ex:
        print(f"pls: {ex}", file=sys.stderr)
        return 2
    return 2


# ---------------------------------------------------------------- CLI

def main(argv=None) -> int:
    """Every command is logged (ops/log/, ADR-0013); the work is done by _main. `pls hook pre|post|stop` runs on every
    tool call of Claude Code and is not logged (the run log would hold every edit). `pls drift-watch run|show` is not
    logged either: the job runs every two hours and reads only, and its result stays in .pls/ — a log line in git each
    time would leave every machine's working tree changed (install / remove are logged)."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["hook"] and args[1:2] in (["pre"], ["post"], ["stop"], ["start"], ["model"]):
        return hook(args[1])
    if args[:1] == ["drift-watch"] and args[1:2] in (["run"], ["show"]):
        try:
            return _main(args)
        except (Fail, BadFile) as ex:
            if "--quiet" not in args:
                print(f"pls: {ex}", file=sys.stderr)
            return 2
    return LG.run(root, args, lambda: _main(args))


def hook(event_name: str, stdin=None, stdout=None) -> int:
    """One Claude Code hook (ADR-0029 C1): the event's JSON on stdin, the answer as JSON on stdout, exit 0. A hook that
    cannot decide stays silent and allows: these are guardrails; pls enforces writes, gates and secrets itself."""
    stdin, stdout = stdin or sys.stdin.buffer, stdout or sys.stdout.buffer   # UTF-8 bytes, not the console code page
    try:
        raw = stdin.read()
        event = json.loads((raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw) or "{}")
        proj = Path(os.environ.get("CLAUDE_PROJECT_DIR") or "") if os.environ.get("CLAUDE_PROJECT_DIR") else root()
        if not (proj / "environments.json").exists():
            return 0                                   # not a pls project: nothing to say
        if event_name == "start":                      # SessionStart: plain text goes to Claude's context
            text = ""
            try:
                notes = FP.session_notes(proj, FRAMEWORK)
                text += ("pls framework version:\n" + "\n".join(f"- {n}" for n in notes) + "\n") if notes else ""
            except Exception:                          # noqa: BLE001 — each part is advisory on its own
                pass
            try:                                       # the drift job's last result; a stale one is refreshed (A1)
                notes = DS.session_notes(proj, DW.scope(proj, envs(proj)["envs"]))
                text += ("pls " + "\n".join(notes) + "\n") if notes else ""
            except Exception:                          # noqa: BLE001
                pass
            if text:
                stdout.write(text if isinstance(stdout, io.TextIOBase) else text.encode("utf-8"))
                stdout.flush()
            return 0
        if event_name == "model":
            out = HK.model_switch(proj, event)
        elif event_name == "pre":
            out = HK.pre(proj, event)
        elif event_name == "post":
            site = HK.edited_site(proj, event)
            out = HK.post(lint(proj), site) if site else None
        else:
            out = HK.stop(event, PC.p1(proj) + PC.p2(proj)) if not event.get("stop_hook_active") else None
    except Exception:                                  # noqa: BLE001 — a guardrail never breaks the session
        return 0
    if out:
        text = json.dumps(out, ensure_ascii=False) + "\n"
        stdout.write(text if isinstance(stdout, io.TextIOBase) else text.encode("utf-8"))
        stdout.flush()
    return 0


def _git_in(r: Path):
    import subprocess

    def git(args: list[str]) -> tuple[int, str]:
        try:
            p = subprocess.run(["git", *args], cwd=str(r), capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=120)
        except (OSError, subprocess.SubprocessError):
            return 1, ""
        return p.returncode, p.stdout or ""
    return git


def drift_watch(r: Path, a, *, notify=None, schtasks=None) -> int:
    """`pls drift-watch` (team rollout A1, N19, N20, N25): read only against Pleasanter; results in .pls/drift-watch/,
    never committed. `notify` / `schtasks` replace the balloon and Task Scheduler in tests."""
    import pls_http as H
    try:
        if a.action == "show":
            last = DW.load(r)
            if not last:
                raise DW.WatchError("no drift check has run on this machine yet — pls drift-watch run")
            print(DW.report(last), end="")
            return 1 if DW.problems(last) else 0
        if a.action == "remove":
            print(f"removed the scheduled task '{DS.remove(r, run=schtasks or DS.run_command)}'")
            return 0
        try:
            ev = envs(r)["envs"]
            targets = DW.scope(r, ev, a.env)
            if not targets:
                raise DW.WatchError("nothing to check on this machine: .pls/connections.json names no dev or stg "
                                    "environment — name one with --env")
            for env in targets:
                env_conf(r, env)                         # a hand-edited role is refused before anything is read
        except (DW.WatchError, Fail) as ex:
            if a.action == "run":                        # recorded, so the session start shows it instead of
                DW.save(r, DW.failed(str(ex)))           # starting the same failing run again and again
            raise
        if a.action == "install":
            name = DS.install(r, a.env or list(targets), a.shared_branch, run=schtasks or DS.run_command)
            print(f"registered '{name}': Mon–Fri from 09:00, every 2 hours, while you are logged on; checks "
                  f"{', '.join(targets)}; results: pls drift-watch show; remove: pls drift-watch remove")
            return 0
        if not DW.take_lock(r):
            if not a.quiet:
                print("another drift check is running on this machine — its result: pls drift-watch show")
            return 0
        try:
            clients: dict = {}

            def export(env: str, site_id: int) -> dict:
                if env not in clients:
                    clients[env] = _client(r, env)[2]
                return clients[env].export_site(site_id)

            def compare(env: str, e: dict, site: str, live: dict) -> dict:
                diffs, text = drift_report(r, e, env, site, live, None)
                rev = classify(diffs) if diffs else {"classification": "none", "rules": []}
                return {"differences": len(diffs), "classification": rev["classification"], "rules": rev["rules"],
                        "text": text}
            result = DW.run(r, ev, targets, export=export, compare=compare, git=_git_in(r))
            tell, _ = DW.save(r, result)
        finally:
            DW.drop_lock(r)
        found = DW.problems(result)
        if tell:
            (notify or DS.notify)(f"{len(found)} item(s): " + "; ".join(found)[:200] + " — pls drift-watch show")
        if not a.quiet:
            print(DW.report(result), end="")
        return 1 if found else 0
    except (DW.WatchError, H.TransportError) as ex:
        if not a.quiet:
            print(f"pls: {ex}", file=sys.stderr)
        return 2


def build_parser() -> argparse.ArgumentParser:
    """The one parser of pls: every command and its arguments. The command table of docs/architecture.md §7.1 is
    checked against it by a test."""
    ap = argparse.ArgumentParser(prog="pls")
    sp = ap.add_subparsers(dest="cmd", required=True)
    for c in ("unpack", "diff", "drift", "classify", "plan", "slots"):
        s = sp.add_parser(c)
        s.add_argument("export")
        s.add_argument("--env", required=True)
        s.add_argument("--site", required=True)
        if c == "drift":
            s.add_argument("--baseline", help="payload.json to compare with (default: last applied release)")
        if c == "plan":
            s.add_argument("--release", required=True)
            s.add_argument("--accept-drift", help="path to the drift decision record that allows planning over drift")
            s.add_argument("--migration", action="append", help="migration folder: required for data-impacting changes, also kept for a data load without one, e.g. a first master load (ADR-0004); repeatable")
    s = sp.add_parser("pack")
    s.add_argument("--env", required=True)
    s.add_argument("--site", required=True)
    s.add_argument("--out")
    s = sp.add_parser("canon")
    s.add_argument("--site", required=True)
    s = sp.add_parser("release-plan")
    s.add_argument("--env", required=True)
    s.add_argument("--release", required=True)
    s.add_argument("--export", action="append", required=True, metavar="SITE=EXPORT", help="one per site in the release")
    s.add_argument("--accept-drift", help="path to the drift decision record that allows planning over drift")
    s.add_argument("--migration", action="append", help="migration folder: required for data-impacting changes, also kept for a data load without one, e.g. a first master load (ADR-0004); repeatable")
    s.add_argument("--accept-unverified", help="decision record that accepts components without round-trip evidence (ADR-0001)")
    s.add_argument("--summary", action="store_true", help="one SCOPE line per site (count and first names) instead of one per component")
    s = sp.add_parser("bootstrap-plan")
    s.add_argument("--env", required=True)
    s.add_argument("--release", required=True)
    s = sp.add_parser("bind")
    s.add_argument("--env", required=True)
    s.add_argument("--release", required=True)
    s.add_argument("--created", action="append", required=True, metavar="SITE=ID", help="id returned by createsite")
    # HTTP transport (ADR-0008) — talks to Pleasanter with keys from .pls/connections.json
    s = sp.add_parser("http-check", help="check the connection and the key(s) of an environment")
    s.add_argument("--env", required=True)
    s.add_argument("--key", action="append", help="key name to check (default: every key of the connection)")
    s = sp.add_parser("export", help="getsite → .pls/exports/<env>-<site>-<time>.json")
    s.add_argument("--env", required=True)
    s.add_argument("--site", action="append", required=True)
    s = sp.add_parser("apply", help="apply a planned release over HTTP, then export and mark-applied")
    s.add_argument("release")
    s.add_argument("--yes", action="store_true", help="dev only: skip typing the release id when the person asks for it (refused outside dev)")
    s = sp.add_parser("migrate", help="run the data migrations of a planned release over HTTP (bulkupsert, ADR-0004), before apply")
    s.add_argument("release")
    s.add_argument("--rollback", action="store_true", help="send each migration's rollback.data (prepared by a person from backup/)")
    s.add_argument("--yes", action="store_true", help="dev only: skip typing the release id when the person asks for it (refused outside dev)")
    s = sp.add_parser("bootstrap", help="create the sites of a bootstrap plan over HTTP, then bind (ADR-0007)")
    s.add_argument("release")
    s.add_argument("--yes", action="store_true", help="dev only: skip typing the bootstrap id when the person asks for it (refused outside dev)")
    s.add_argument("--absent", action="append", metavar="SITE",
                   help="a person checked that SITE (no answer in the last run) was not created; create it again")
    s = sp.add_parser("test", help="run test specs over HTTP; each spec's as_key picks the role's key")
    s.add_argument("specs", nargs="+")
    s.add_argument("--env", required=True)
    s.add_argument("--site", required=True, help="default site of the specs (processes are read from it)")
    s.add_argument("--out", help="result file (default tests/results/<env>-<date>-<name>.json)")
    s.add_argument("--var", action="append", default=[], metavar="NAME=VALUE", help="fixture for spec vars (e.g. e=<record id>)")
    s.add_argument("--release", help="outside dev: the release under test; its recorded G4 approval allows tests that change records")
    s.add_argument("--yes", action="store_true",
                   help="refused outside dev: there the person types the environment name, or names --release <R> with its G4")
    s = sp.add_parser("kb-verify", help="run the KB probes on a dev environment (creates probe sites in values.kb_probe_parent)")
    s.add_argument("--env", required=True)
    s.add_argument("--yes", action="store_true", help="skip the typed confirmation (only when the person allowed it)")
    s = sp.add_parser("adopt-package", help="read-only: adopt every site of a UI site package (names from the project or --names)")
    s.add_argument("--env", required=True)
    s.add_argument("--package", required=True, help="site package JSON exported from the UI (keep it in .pls/packages/)")
    s.add_argument("--names", help='JSON {"<site id or title>": "<name>" | null} decided by a person; null skips a site')
    s = sp.add_parser("adopt", help="read-only: bring an existing site into this project (config, ledger, drift baseline, report)")
    s.add_argument("--env", required=True)
    s.add_argument("--site", required=True, type=int, help="id of the existing site")
    s.add_argument("--name", required=True, help="stable logical name, e.g. anken")
    s = sp.add_parser("version", help="record the Pleasanter version of an environment (build and schema detected; app label from /versions)")
    s.add_argument("--env", required=True)
    s.add_argument("--app", help="application version read on <url>/versions by a logged-in person, e.g. 1.5.2.0")
    s.add_argument("--from-package", help="site package JSON exported from that environment: its AssemblyVersion is recorded (no HTTP)")
    s = sp.add_parser("refs", help="site ids inside the scripts of a site: list them, keep one as a literal number, or mark a POSSIBLE one as a reference")
    s.add_argument("--site", required=True)
    s.add_argument("--env", default="dev", help="environment whose ids are shown (default dev)")
    s.add_argument("--keep", metavar="CONTEXT", help="text around the number, as printed by `pls refs` (number included)")
    s.add_argument("--ref", metavar="CONTEXT", help="a POSSIBLE number that is a real site id: text around it, as printed")
    s.add_argument("--summary", action="store_true", help="group POSSIBLE numbers; print only the group 'other' line by line")
    s.add_argument("--reason")
    s.add_argument("--by", help="the person who decided")
    s.add_argument("--quote", help="the person's own words for --keep / --ref (never a relayed or paraphrased approval)")
    s = sp.add_parser("sandbox", help="per-developer copies of sites on dev (ADR-0011): create | refresh | sync | drop")
    s.add_argument("action", choices=["create", "refresh", "sync", "drop"],
                   help="sync = refresh, then apply (refused while the sandbox holds UI edits not harvested)")
    s.add_argument("--yes", action="store_true", help="sync: the person's confirmation of the apply, given on their instruction")
    s.add_argument("--name", required=True, help="developer name; the environment is dev-<name>")
    s.add_argument("--sites", help="create: logical sites to copy, comma separated")
    s.add_argument("--parent", type=int, help="create: id of the developer's folder")
    s.add_argument("--allow-shared-writes", action="store_true",
                   help="create / refresh: accept that a copied site writes to a shared dev site (summary, script) — "
                        "checked by a person; recorded in envs.<env>.shared_writes and compared by every plan")
    s = sp.add_parser("harvest", help="read only: bring a site's configuration from an environment into config/ (ADR-0011)")
    s.add_argument("--env", required=True)
    s.add_argument("--site", required=True)
    s = sp.add_parser("merge-site", help="git merge driver for config/*/site.json (%%O %%A %%B)")
    s.add_argument("base")
    s.add_argument("ours")
    s.add_argument("theirs")
    sp.add_parser("merge-install", help="register the semantic merge driver in this repository")
    s = sp.add_parser("spec-skeleton", help="as-is 画面設計書 tables from the configuration; AI writes only the marked places")
    s.add_argument("--site", required=True)
    s.add_argument("--out", help="default design/as-is/<site>.md")
    s.add_argument("--force", action="store_true", help="overwrite an existing document (its written text is lost)")
    s = sp.add_parser("usage", help="LLM token usage per step from Claude Code transcripts (numbers only)")
    s.add_argument("action", choices=["collect", "report"])
    s.add_argument("--transcripts", help="collect: transcript folder (default: Claude Code's folder for this project)")
    s.add_argument("--since", help="collect: only requests on or after this ISO date")
    s.add_argument("--by", choices=["phase", "step", "agent", "model"], default="phase", help="report: grouping")
    s.add_argument("--json", action="store_true", help="report: machine-readable output (for a UI)")
    s = sp.add_parser("step", help="mark the start of a step (phase + title) in the run log; LLM tokens are attributed to it")
    s.add_argument("phase", choices=LG.PHASES)
    s.add_argument("title")
    s = sp.add_parser("gate", help="record a gate decision the person stated (I4); never approve yourself")
    s.add_argument("gate", choices=GT.GATES)
    s.add_argument("--decision", choices=GT.DECISIONS, default="approved")
    s.add_argument("--approver", required=True, help="name as listed in the profile row Approvers")
    s.add_argument("--quote", required=True, help="the person's own words for this decision")
    s.add_argument("--item", action="append", default=[], help="G1: REQ id, G2: DES id, G3: DES id the release ships (repeat)")
    s.add_argument("--env", help="G3: the release's target environment — its build is compared with the --item DES")
    s.add_argument("--accept-findings", metavar="REASON", help="G1/G2/G3: approve although pls check p1/p2/p3 reports "
                   "findings for these items; the findings and the reason are kept in the gate record (ADR-0029)")
    s.add_argument("--release", action="append", default=[], help="G3/G4: release id; G4 also a bootstrap id (repeat)")
    s = sp.add_parser("package", help="zip a G4-approved release for the customer's operator, with a stdlib verify.py (ADR-0003)")
    s.add_argument("release")
    s = sp.add_parser("profile", help="set a guarded profile value as the person stated it (I4); never decide it yourself")
    s.add_argument("action", choices=["set"])
    s.add_argument("field", choices=PR.FIELDS + PR.PER_ENV, help="quote a field with a space: \"Role tests\"")
    s.add_argument("value")
    s.add_argument("--env", help="role, dev-writes: the environment in environments.json")
    s.add_argument("--approver", required=True, help="an approver of the profile; Approvers, Operators and role: a G4 approver without an end date "
                   "(the first Approvers value: the person it makes one)")
    s.add_argument("--quote", required=True, help="the person's own words for this decision")
    s = sp.add_parser("review", help="record that the person reviewed an as-is document (I4); never record it yourself")
    s.add_argument("kind", choices=["as-is"])
    s.add_argument("site")
    s.add_argument("--approver", required=True, help="a G2 approver of the profile")
    s.add_argument("--quote", required=True, help="the person's own words for this review")
    s = sp.add_parser("jobs-verified", help="record that a person deployed and checked the scheduled scripts of an applied "
                                            "release (ADR-0012); never record it yourself")
    s.add_argument("release")
    s.add_argument("--by", required=True, help="the person who copied and checked: an operator of the release's env "
                                                "(profile row Operators) or a G4 approver")
    s.add_argument("--quote", required=True, help="the person's own words")
    s.add_argument("--approved-by", help="optional: the G4 approver, when the operator is another person")
    s = sp.add_parser("xref", help="which script uses which column and site (ops/xref/<site>.json)")
    s.add_argument("--site", required=True)
    s = sp.add_parser("env-compare", help="compare one site across environments (exports, site packages or git), ids mapped; local files only")
    s.add_argument("--site", required=True, help="logical site name")
    s.add_argument("--source", action="append", required=True, metavar="ENV=FILE|git", help="first = reference; repeat")
    s = sp.add_parser("backup", help="every record of a site → migrations/<dir>/backup/ (ADR-0004)")
    s.add_argument("--env", required=True)
    s.add_argument("--site", required=True)
    s.add_argument("--out", required=True)
    s = sp.add_parser("mark-applied")
    s.add_argument("release")
    s.add_argument("export", nargs="?", help="export of the target site taken right after applying (single-site plan)")
    s.add_argument("--export", dest="exports", action="append", metavar="SITE=EXPORT", help="multi-site plan: one per site")
    s = sp.add_parser("scope", help="components of config/<site> without round-trip evidence (ADR-0001), read from git: "
                                     "what release-plan would refuse; exit 1 while any is found")
    s.add_argument("--site", help="one site (default: every site in config/)")
    s = sp.add_parser("hook", help="Claude Code hooks of this project (ADR-0029): pre / post / stop read the event on "
                      "stdin (run by Claude Code, not by hand); install adds them to .claude/settings.json; check "
                      "runs the installed pre hook once and says whether it works (it fails open in a session)")
    s.add_argument("action", choices=["pre", "post", "stop", "start", "model", "install", "check"])
    s = sp.add_parser("drift-watch", help="read only: export + drift of the environments this machine checks (team rollout "
                      "A1); install / remove register the job with Windows Task Scheduler")
    s.add_argument("action", choices=["run", "show", "install", "remove"])
    s.add_argument("--env", action="append", default=[], help="run / install: environment to check (repeat; default: "
                   "the dev and stg environments of .pls/connections.json, or those install recorded) — name your sandbox here")
    s.add_argument("--shared-branch", help="install: the branch the shared releases/ live on (default origin/HEAD)")
    s.add_argument("--quiet", action="store_true", help="run: print nothing (the job; the result is in .pls/drift-watch/)")
    sp.add_parser("status", help="read only: open items of the project (profile, REQ / DES, gates, releases) and the next command")
    s = sp.add_parser("check", help="phase outputs complete: p1 REQ, p2 DES (front matter), p3 lint + scope + traceability")
    s.add_argument("phase", choices=["p1", "p2", "p3"])
    s.add_argument("--env", help="p3: target environment — with --des, the built change is compared with those DES")
    s.add_argument("--des", action="append", default=[], help="p3: DES id the release ships (repeat; needs --env)")
    s = sp.add_parser("lint")
    s.add_argument("--summary", action="store_true", help="counts per rule and site instead of every issue")
    s = sp.add_parser("coverage", help="REQ → design → config → tests; covered only when every linked test passed in --env")
    s.add_argument("--env", default="dev", help="environment whose test results count (default dev)")
    s = sp.add_parser("init", help="create a new project repository (templates/project + skills + launcher)")
    s.add_argument("dir")
    s.add_argument("--origin", choices=["new", "existing"], default="new",
                   help="new: the app is built by this project; existing: take over an app that already runs (onboarding first)")
    s.add_argument("--stage", choices=["demo", "project"], default="demo")
    s.add_argument("--target", choices=["dev", "stg", "prod"], default="dev", help="release target of the project")
    s.add_argument("--approver", help="name of the person who approves the gates (demo stage)")
    s.add_argument("--profile", help="machine profile from `pls setup` (default: 'dev' if it exists)")
    s.add_argument("--no-git", action="store_true", help="do not run git init / first commit")
    s = sp.add_parser("setup", help="one-time: connect this machine to a Pleasanter environment (profile for every pls init)")
    s.add_argument("--profile", default="dev")
    s = sp.add_parser("principals", help="bind the roles of design/roles.json to group/user ids of an environment; "
                                         "--create also creates the missing groups (dev only, ADR-0017)")
    s.add_argument("--env", required=True)
    s.add_argument("--create", action="store_true", help="create the missing groups first (dev, not a sandbox; typed confirmation)")
    s.add_argument("--yes", action="store_true", help="the person's confirmation, given on their instruction")
    s = sp.add_parser("test-users", help="dev only: one test user per Group role of design/roles.json, its API key "
                                         "in .pls/ and its membership of the role's group (ADR-0018, ADR-0019)")
    s.add_argument("--env", required=True)
    s.add_argument("--yes", action="store_true", help="the person's confirmation, given on their instruction")
    s.add_argument("--remove", action="store_true", help="delete the test users this machine can prove pls created here "
                                                         "(password file and a working key file), then their key and "
                                                         "password files and keys.<role> (TD-24)")
    s = sp.add_parser("skills", help="check the project skills against the lock and the framework, or sync them")
    s.add_argument("action", choices=["check", "sync"])
    return ap


def _main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    if a.cmd == "setup":
        setup_profile(a.profile)
        print("next: python <framework>/tools/pls/pls.py init <new project folder>")
        return 0
    if a.cmd == "init":
        target = Path(a.dir).resolve()
        pname = a.profile or ("dev" if (profile_dir() / "dev.json").exists() else None)
        prof = rj(profile_dir() / f"{pname}.json") if pname else None
        if a.profile and not prof:
            raise Fail(f"profile '{a.profile}' not found - run pls setup --profile {a.profile}")
        if a.origin == "existing" and a.stage == "demo":
            print("note: an existing app in 運用保守 is usually --stage project (customer approves G1/G4) with --target stg or prod")
        init_project(target, a.stage, a.target, a.approver, origin=a.origin)
        if prof:
            apply_profile(target, prof)
        msg = _git_first_commit(target) if not a.no_git else "git: skipped"
        if prof:
            print(f"created {target} with profile '{pname}' ({prof['url']}, folder {prof['parent_id']}); {msg}\n"
                  f"next: cd {target}  ->  python pls.py http-check --env dev  ->  open Claude Code here and give it the spec")
        else:
            print(f"created {target}; {msg}\nno machine profile yet: run `pls setup` once (docs/setup.md), "
                  "or fill environments.json and .pls/connections.json by hand")
        return 0
    r = root()
    who = PP.decision(a)
    if who == "" and a.cmd == "refs":           # refs names the person in --by; the other commands require a name
        raise Fail("--keep / --ref need --by: the name of the person who decided (I4)")
    if who == "":                               # argparse requires the name; a blank one is nobody (I4)
        raise Fail("the name of the person who decided is blank — nothing recorded (I4)")
    if who:                                     # a decision record: the person types at their own terminal (I4)
        why = PP.confirm(who, PP.summary(a), "your name as it is recorded")
        if why:
            line = PP.command_line(list(argv or sys.argv[1:]))
            note = PP.quote_note(line, os.name == "nt")
            raise Fail(f"{why} — nothing recorded. A decision is recorded only by the person who made it, typing at "
                       f"their own terminal (I4); hand them the command:\n  {line}{note}")
    try:
        SX.load_literal(r)
    except ValueError as ex:
        raise Fail(str(ex))
    if a.cmd == "skills":
        if a.action == "sync":
            lock = sync_skills(r, FRAMEWORK)
            print("synced " + ", ".join(f"{k} {v['version']}" for k, v in lock["skills"].items()) + f" (framework {lock['commit'][:10]}"
                  + (f", {lock['tag']}" if lock.get("tag") else "") + ")")
            if lock.get("dirty") is not False or not FP.valid_commit(lock.get("commit")):
                print("WARNING: the framework had uncommitted changes, or git could not read it — writes outside dev stay "
                      "refused until the project is synced from a clean release tag (ADR-0022)")
            if lock.get("hooks"):
                print(f".claude/settings.json: hooks updated ({', '.join(lock['hooks'])}) - commit it")
            for line in lock["template_notes"]:
                print(line)
            return 0
        problems = skills_check(r, FRAMEWORK)
        print("\n".join(problems) if problems else "skills match the lock and the framework")
        return 1 if problems else 0

    if a.cmd == "test-users":
        import pls_http as H
        try:
            return test_users(r, a.env, yes=a.yes, remove=a.remove)
        except H.TransportError as ex:
            print(f"pls: {ex}", file=sys.stderr)
            return 2

    if a.cmd == "principals":
        import pls_http as H
        try:
            _, conn, c = _client(r, a.env)
            missing = bind_principals(r, a.env, c, create=a.create, conn=conn, yes=a.yes)
        except H.TransportError as ex:
            print(f"pls: {ex}", file=sys.stderr)
            return 2
        return 1 if missing else 0

    if a.cmd == "drift-watch":
        return drift_watch(r, a)

    if a.cmd == "canon":
        p = r / "config" / a.site / "site.json"
        before = rj(p)
        after = canonicalize(before)
        wj(p, after)
        print(f"config/{a.site}/site.json: {'canonicalised' if after != before else 'already canonical'}")
        return 0

    if a.cmd in ("http-check", "export", "apply", "migrate", "bootstrap", "test", "backup", "version", "adopt", "adopt-package", "kb-verify"):
        return http_cmd(r, a)

    if a.cmd == "package":
        rel = r / "releases" / a.release
        if not (rel / "plan.json").exists():
            raise Fail(f"{a.release} has no plan.json — make a release plan first (release-plan)")
        plan = load_plan(rel / "plan.json")
        if not plan.get("sites"):
            raise Fail("only multi-site release plans (release-plan) are packaged")
        if plan.get("status") != "planned":
            raise Fail(not_planned_message(a.release, plan))
        bad_step = plan_steps_problem(plan)
        if bad_step:
            raise Fail(f"{a.release}: {bad_step} — make a new release plan")
        try:                                             # a package is an approved release: G4 bound to its content
            GT.require(r, "G4", a.release, f"packaging {a.release}")
            g4 = GT.latest(r, "G4", release=a.release)
            # the G4 approvers of the profile in force when G4 was given: a delegate's approval stays verifiable
            # by the customer's verify.py after the delegation ends (ADR-0020)
            out, man = PK.build(r, a.release, plan, g4, sorted(
                n for n, gates in GT.approvers(PR.effective_profile_text(r, g4["_t"]), g4["_t"].date()).items()
                if "G4" in gates))
        except (GT.GateError, PK.PackageError, RD.DigestError) as ex:
            raise Fail(str(ex))
        wj(rel / "package-manifest.json", man)
        print(f"{a.release} → {plan['env']}: {out.relative_to(r).as_posix()} (sha256 {man['zip_sha256']})")
        print(f"release digest {man['digest']['sha256']} — the operator compares it with the approved one (verify.py prints it)")
        print(f"manifest recorded in releases/{a.release}/package-manifest.json; hand the zip to the customer's operator")
        return 0

    if a.cmd == "refs":
        return refs_cmd(r, a)

    if a.cmd == "profile":
        try:
            out = PR.set_field(r, a.field, a.value, a.approver, a.quote, a.env)
        except GT.GateError as ex:
            raise Fail(str(ex))
        rec = rj(out)
        print(f"{a.field}{' of ' + a.env if a.env else ''} = {rec['value']!r}, stated by {rec['approver']}: "
              f"{out.relative_to(r).as_posix()}")
        return 0

    if a.cmd == "review":
        try:
            out = AR.record_review(r, a.site, a.approver, a.quote)
        except GT.GateError as ex:
            raise Fail(str(ex))
        print(f"as-is review of {a.site} by {rj(out)['approver']}: {out.relative_to(r).as_posix()} — DES-000-as-is-{a.site}.md "
              f"now clears L-LAD-01 for scripts named in design/as-is/{a.site}.md while that document is unchanged")
        return 0

    if a.cmd == "sandbox":
        if a.action == "create":
            if not (a.sites and a.parent):
                raise Fail("sandbox create needs --sites and --parent (the developer's folder id)")
            return sandbox_create(r, a.name, [x.strip() for x in a.sites.split(",") if x.strip()], a.parent,
                                  allow_shared_writes=a.allow_shared_writes)
        if a.action == "refresh":
            return sandbox_refresh(r, a.name, a.allow_shared_writes)[0]
        if a.action == "sync":
            return sandbox_sync(r, a.name, a.allow_shared_writes, a.yes)
        return sandbox_drop(r, a.name)

    if a.cmd == "harvest":
        return harvest(r, a.env, a.site)

    if a.cmd == "merge-site":
        return merge_site_files(a.base, a.ours, a.theirs)

    if a.cmd == "merge-install":
        return merge_install(r)

    if a.cmd == "xref":
        model = read_tree(r / "config" / a.site)
        data = SX.xref(model["settings"], model["scripts"])
        out = r / "ops" / "xref" / f"{a.site}.json"
        wj(out, data)
        top = sorted(data["columns"].items(), key=lambda x: -len(x[1]["scripts"]))[:10]
        print(f"{a.site}: {len(data['scripts'])} script(s), {len(data['columns'])} column(s) referenced by scripts → {out.relative_to(r)}")
        for col, v in top:
            print(f"  {col:16} {v['label'][:20]:20} used by {len(v['scripts'])} script(s)")
        return 0

    if a.cmd == "env-compare":
        return env_compare(r, a.site, a.source, datetime.now().astimezone().date().isoformat())

    if a.cmd == "spec-skeleton":
        d = r / "config" / a.site
        if not (d / "site.json").exists():
            raise Fail(f"config/{a.site} not found (adopt the site first)")
        out = Path(a.out) if a.out else r / "design" / "as-is" / f"{a.site}.md"
        if out.exists() and not a.force:
            raise Fail(f"{out} exists — it may hold reviewed text; use --out for a new file or --force to replace it")
        titles = {}
        for ec in envs(r)["envs"].values():
            for n, c in (ec.get("sites") or {}).items():
                titles.setdefault(n, c.get("title") or n)
        text = SP.skeleton(a.site, read_tree(d), titles)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")
        LG.record_metric(ai_markers=SP.ai_markers(text), lines=text.count(chr(10)) + 1)
        print(f"{out.relative_to(r).as_posix() if out.is_relative_to(r) else out}: {text.count(chr(10)) + 1} lines, "
              f"{SP.ai_markers(text)} place(s) for the AI to write")
        return 0

    if a.cmd == "usage":
        if a.action == "collect":
            tdir = Path(a.transcripts) if a.transcripts else US.transcripts_dir(r)
            me = LG.actor(r)                         # my transcripts, my steps: never a teammate's after a pull
            mine = [e for e in LG.read(r) if e.get("actor") == me]
            steps = [e for e in mine if e.get("kind") == "step"]
            foreign = US.foreign_sessions(mine, tdir)    # sessions started in another folder (run-log `session`)
            if not tdir.exists() and not foreign:
                raise Fail(f"no transcripts at {tdir}, and no session of the run log found elsewhere (pass --transcripts)")
            files = US.collect(r, steps, tdir, a.since, foreign)
            LG.record_metric(sessions=len(files))
            print(f"{len(files)} session(s) → ops/usage/ ({len(steps)} step marker(s) in the run log)")
            return 0
        loaded = US.load(r)
        rows = US.report(loaded, a.by)
        for sid, phases in sorted(US.sessions_with_several_change_requests(loaded).items()):
            print(f"WARNING: session {sid} did {'/'.join(p for p in phases if p in US.WORK_PHASES)} work after a G4 "
                  f"({' → '.join(phases)}) — one Claude Code session per change request (pls-x-lifecycle §2, "
                  f"ADR-0013): start a new session for the next change request.", file=sys.stderr)
        if a.json:
            print(json.dumps(rows, ensure_ascii=False, indent=1))
            return 0
        print(f"{a.by:42} {'requests':>8} {'input':>10} {'cache write':>12} {'cache read':>12} {'output':>9} {'total':>12}")
        for x in rows:
            print(f"{str(x['key'])[:42]:42} {x['requests']:>8} {x['input']:>10,} {x['cache_creation']:>12,} "
                  f"{x['cache_read']:>12,} {x['output']:>9,} {x['total']:>12,}")
        return 0

    if a.cmd == "step":
        if a.phase in CHANGE_PHASES:
            need_onboarding(r, f"step {a.phase}")
        f = LG.step(r, a.phase, a.title)
        print(f"step {a.phase}: {a.title} → {f.relative_to(r).as_posix()}")
        if (w := edited_skill_warning(r)):
            print(w, file=sys.stderr)
        return 0

    if a.cmd == "gate":
        need_onboarding(r, f"gate {a.gate}")
        extra = None
        if a.accept_findings is not None and a.gate not in ("G1", "G2", "G3"):
            raise Fail("--accept-findings belongs to G1 / G2 / G3 (pls check p1 / p2 / p3, ADR-0029)")
        if a.env is not None and a.gate != "G3":
            raise Fail("--env belongs to G3: the release's target environment (ADR-0029 B)")
        if a.gate == "G3" and a.decision == "approved" and not a.env:
            raise Fail("G3 approval needs --env <target>: the build is compared with its designs for that environment, "
                       "and release-plan holds the approval to it (ADR-0029 B)")
        if a.gate in ("G1", "G2", "G3") and a.decision == "approved":   # completeness decided by pls check (ADR-0029)
            try:
                GT.validate(r, a.gate, a.decision, a.approver, a.quote, a.item, a.release)   # who decides comes first
                if a.gate != "G3":
                    mine = PC.for_gate(r, a.gate, a.item)
                elif a.item:
                    mine = des_agreement(r, a.env, a.item, a.release)
                else:     # an approval is never recorded without comparing the build with its design
                    mine = [{"phase": "p3", "item": ", ".join(a.release), "msg": "G3 names no --item DES-… — the build "
                             "cannot be compared with the designs it ships"}]
            except GT.GateError as ex:
                raise Fail(str(ex))
            if mine and not (a.accept_findings or "").strip():
                for x in mine:
                    print(f"{x['phase'].upper()} {x['item']}: {x['msg']}")
                what = {"G1": "pls check p1 reports", "G2": "pls check p2 reports",
                        "G3": "the build against its designs (pls check p3 --env --des) gives"}[a.gate]
                raise Fail(f"{a.gate} REFUSED: {what} {len(mine)} finding(s) for these items — fix them, or let the "
                           "approver accept them: --accept-findings \"<reason>\"")
            if mine:
                extra = {"accepted_findings": [f"{x['item']}: {x['msg']}" for x in mine],
                         "accept_reason": a.accept_findings.strip()}
        if a.gate == "G3" and a.env:          # the target the build was compared for; release-plan holds it to that
            extra = dict(extra or {}, env=a.env)
        try:
            out = GT.record(r, a.gate, a.decision, a.approver, a.quote, a.item, a.release,
                            datetime.now().astimezone().date().isoformat(), extra=extra)
        except GT.GateError as ex:
            raise Fail(str(ex))
        LG.record_metric(gate=a.gate, decision=a.decision, approver=rj(out)["approver"])
        if (w := edited_skill_warning(r)):
            print(w, file=sys.stderr)
        print(f"{a.gate} {a.decision} by {rj(out)['approver']}: {out.relative_to(r).as_posix()}")
        for rel_id, b in (rj(out).get("bound") or {}).items():
            print(f"  {rel_id}: " + (f"bound to its content for {b['env']} (sha256 {b['sha256'][:12]}…) — any later change "
                                     f"to the plan or its files needs a new G4" if b else
                                     "NOT PLANNED YET — apply/bootstrap will refuse; record G4 again after release-plan"))
        return 0

    if a.cmd == "jobs-verified":
        return jobs_verified(r, a.release, a.by, a.quote, a.approved_by)

    if a.cmd == "bootstrap-plan":
        return bootstrap_plan(r, a.env, a.release)

    if a.cmd == "bind":
        return bind(r, a.env, a.release, dict(x.split("=", 1) for x in a.created))

    if a.cmd == "release-plan":
        exports = dict(x.split("=", 1) for x in a.export)
        return release_plan(r, a.env, a.release, exports, a.accept_drift, a.migration, a.accept_unverified, a.summary)

    if a.cmd == "mark-applied" and (load_plan(r / "releases" / a.release / "plan.json").get("sites")):
        rel = r / "releases" / a.release
        plan = load_plan(rel / "plan.json")
        LG.record_target(env=plan.get("env"), release=a.release)
        e = env_conf(r, plan["env"])
        exports = dict(x.split("=", 1) for x in (a.exports or []))
        if set(exports) != set(plan["sites"]):
            print(f"NOT marked as applied: need --export for exactly {plan['sites']}")
            return 1
        bad_step = plan_steps_problem(plan)              # the read-back compares with the files the steps name
        if bad_step:
            print(f"NOT marked: {bad_step}")
            return 1
        status = plan.get("status")
        if status in APPLIED:      # re-marking would re-stamp applied_at and could turn drift into the baseline
            print(f"NOT marked again: {a.release} is already recorded as {status} ({plan.get('applied_at')}). "
                  f"Compare live with it: pls drift <export> --env {plan['env']} --site <site>")
            return 1
        if status == "rolled-back":
            print(f"NOT marked: {a.release} was rolled back and read back — none of it is live. Make a new release plan.")
            return 1
        if status != "planned" and status not in OPEN_STATES:
            print(f"NOT marked: {a.release} has status {status!r}")
            return 1
        log_status = rj(rel / "apply-log.json").get("status") if (rel / "apply-log.json").exists() else None
        if status == "planned" and log_status not in (None, "refused", "applied-unverified"):
            print(f"NOT marked: apply-log.json says {log_status!r} but plan.json says planned — read the log and decide "
                  "with the person; a rolled-back or failed apply is never recorded as applied. If the release was "
                  "applied again later (browser runner), the person moves apply-log.json aside and runs mark-applied again")
            return 1
        started = plan.get("apply_started_at")
        if status in OPEN_STATES and started:
            t0 = datetime.fromisoformat(started).timestamp()
            stale = [s_ for s_, f in exports.items() if Path(f).stat().st_mtime < t0]
            if stale:
                print(f"NOT marked: the exports for {stale} are older than the apply ({started}) — export again (pls export)")
                return 1
        states, shown, evidence = {}, {}, {}
        for step in plan["steps"]:
            site, sid = step["site"], plan["per_site"][step["site"]]["site_id"]
            exp = rj(Path(exports[site]))
            if site_data(exp).get("SiteId") != sid:
                print(f"NOT marked: the export for {site} is site {site_data(exp).get('SiteId')}, the release wrote site {sid}")
                return 1
            states[site], shown[site] = readback_state(rel, plan, step, exp, e)
            evidence[site] = readback_evidence(rel, step, exp, states[site])
        plan["readback_evidence"] = evidence          # what was read back, kept with the release (exports are local)
        if set(states.values()) == {"not applied"}:
            print(f"NOT marked: no site holds the release payload ({', '.join(states)}).")
            if status == "planned":
                print(f"{a.release} is still planned — was it applied?")
                return 1
            plan.update(status="rolled-back", readback=states, checked_at=_now(),
                        post_apply_check="read back: every site holds its rollback state (pls mark-applied)")
            record_readback(rel, plan)
            print(f"{a.release}: recorded as rolled-back — make a new release plan")
            return 1
        # After a failed restore, "differs" cannot be told apart from a half-restored or hand-repaired site
        if "not applied" in states.values() or (status == "recovery-required" and "differs" in states.values()):
            # Partly applied: never a success state and never a baseline; a person restores or completes it.
            for site, st_ in states.items():
                print(f"  {site}: {st_}")
            plan.update(status="recovery-required", readback=states, checked_at=_now(),
                        post_apply_check="read back: the release is only partly live")
            record_readback(rel, plan)
            print(f"{a.release}: RECOVERY REQUIRED — only partly applied. Restore the applied sites from "
                  f"rollback-<site>.json (or complete the others), export every site and run mark-applied again.")
            return 1
        bad = "differs" in states.values()
        if bad:                  # the diff below and the baseline quote live values: L-SEC-01 first (I7, ADR-0005)
            found = {}
            for site in plan["sites"]:
                d_ = site_data(rj(Path(exports[site])))
                found[site] = secrets_in({k: d_[k] for k in ("Title", "Body", "ReferenceType", "SiteSettings",
                                                             "InheritPermission", "Permissions") if k in d_})
            if any(found.values()):
                print(f"{a.release}: REFUSED — L-SEC-01 secret-like values on the live site: " + "; ".join(
                    f"{s_}: {', '.join(v)}" for s_, v in found.items() if v) + " — no live-<site>.json written and "
                    "the release state is unchanged. Remove them from the site in Pleasanter (I7, ADR-0005), export "
                    "every site again and run mark-applied again")
                return 1
        for site, st_ in states.items():
            if st_ == "differs":
                want = payload_model(rj(rel / plan["per_site"][site]["payload_file"]), e, site)
                print(md_diff(shown[site], labels(want), f"{plan['env']}/{site}: live after apply vs release payload"))
        if bad:
            # The release WAS applied; Pleasanter stored some values differently (D8). Record that state as the
            # baseline so the fold-back release (P3 step 6) is not refused as drift (S2) — but never a secret (I7).
            for site in plan["sites"]:
                d = site_data(rj(Path(exports[site])))
                pl = rj(rel / plan["per_site"][site]["payload_file"])
                perms = ("InheritPermission", "Permissions") if ("Permissions" in pl or "InheritPermission" in pl) else ()
                managed = ("Title", "Body", "ReferenceType", "SiteSettings") + perms     # what the release wrote
                wj(rel / f"live-{site}.json", {k: without_live_only(d[k]) if k == "SiteSettings" else d[k]
                                               for k in managed if k in d})
            plan.update(status="applied-differs", applied_at=datetime.now().astimezone().isoformat(timespec="seconds"),
                        post_apply_check="live differs from the payload; live-<site>.json is the baseline — fold the "
                                         "differences into config/ and plan a follow-up release")
            record_readback(rel, plan)
            print(f"{a.release}: APPLIED WITH DIFFERENCES — fold them into config/ (P3 step 6) and plan the next release")
            return 1
        plan.update(status="applied", applied_at=datetime.now().astimezone().isoformat(timespec="seconds"),
                    post_apply_check="every site: live equals payload (pls mark-applied)")
        record_readback(rel, plan)
        print(f"{a.release} marked as applied to {plan['env']}: {', '.join(plan['sites'])}")
        return 0

    if a.cmd == "mark-applied":
        rel = r / "releases" / a.release
        plan = load_plan(rel / "plan.json")
        e = env_conf(r, plan["env"])
        if plan.get("status") in APPLIED or plan.get("status") == "rolled-back":
            print(f"NOT marked again: {a.release} is already recorded as {plan.get('status')} ({plan.get('applied_at')})")
            return 1
        exp = rj(Path(a.export))
        sid = ((e.get("sites") or {}).get(plan.get("site")) or {}).get("id")
        if sid and site_data(exp).get("SiteId") not in (None, sid):
            print(f"NOT marked: the export is site {site_data(exp).get('SiteId')}, the release is for site {sid}")
            return 1
        pl = rj(rel / "payload.json")
        want = payload_model(pl, e, plan.get("site"))
        got = same_meta(logical(exp, e), want)
        diffs = flat_diff(got, want)
        if diffs:
            print(md_diff(diffs, labels(want), f"{plan['env']}/{plan['site']}: live after apply vs release payload"))
            print("NOT marked as applied: the environment does not match the release payload")
            return 1
        plan.update(status="applied", applied_at=datetime.now().astimezone().isoformat(timespec="seconds"),
                    post_apply_check="live equals payload (pls mark-applied)")
        wj(rel / "plan.json", plan)
        print(f"{a.release} marked as applied to {plan['env']}/{plan['site']}")
        return 0

    if a.cmd == "unpack":
        refuse_uncommitted_site(r, a.site)
        unpack(r, a.env, Path(a.export), a.site)
        print(f"unpacked {a.export} → config/{a.site}")
        return 0

    if a.cmd == "pack":
        e = env_conf(r, a.env)
        p = payload(read_tree(r / "config" / a.site), e, a.site)
        refuse_secrets(p, f"pack {a.site} for {a.env}", "an environment value or config/ holds them — remove them, then pack")
        print(f"note: the payload leaves out {', '.join(HTTP.LIVE_ONLY_KEYS)} (kept out of git, ADR-0010): pls apply adds "
              "the site's values; any other updatesite of this file erases them on the site", file=sys.stderr)
        text = json.dumps(p, ensure_ascii=False, indent=2)
        (Path(a.out).write_text(text + "\n", encoding="utf-8", newline="\n") if a.out else print(text))
        return 0

    if a.cmd == "scope":                                # P2/P3: see at design time what release-plan would refuse
        cfg = r / "config"
        sites = [a.site] if a.site else sorted(d.name for d in (cfg.iterdir() if cfg.is_dir() else [])
                                                if (d / "site.json").exists())
        if a.site and (Path(a.site).name != a.site or a.site in (".", "..")):
            raise Fail(f"--site {a.site!r}: a site name, not a path")
        if a.site and not (cfg / a.site / "site.json").exists():
            raise Fail(f"config/{a.site}/site.json not found — unpack the site first")
        found = 0
        for site in sites:
            m = read_tree(cfg / site)
            items = SC.unverified(m["settings"] | m["scripts"])
            found += len(items)
            print(f"{site}: " + ("no finding" if not items else f"{len(items)} without round-trip evidence"))
            for x in items:
                print(f"  SCOPE {x}")
        if found:
            print("release-plan refuses these until a probe proves them (pls kb-verify, ADR-0023) or a person accepts "
                  "them with a decision record (--accept-unverified)")
        return 1 if found else 0

    if a.cmd == "hook":                                 # pre / post / stop never reach here (main)
        if a.action == "check":                         # read only: runs the installed pre hook once, as Claude Code does
            found = HK.self_test(r)
            print("\n".join(found) if found else "hooks installed, current, and the pre hook denies an edit under gates/")
            return 1 if found else 0
        try:
            added = HK.install(r / ".claude" / "settings.json")
        except ValueError as ex:
            raise Fail(str(ex))
        print(f".claude/settings.json: {'added ' + ', '.join(added) if added else 'hooks already there'} (ADR-0029)")
        return 0

    if a.cmd == "status":                               # read only: lifecycle section 1 from the records
        print(ST.render(ST.collect(r)))
        return 0

    if a.cmd == "check":
        if a.phase != "p3" and (a.env or a.des):
            raise Fail(f"check {a.phase}: --env and --des belong to p3 (the build against its DES, ADR-0029 B)")
        if a.phase == "p3":
            found = [{"phase": "p3", "item": i["site"], "msg": f"{i['rule']} {i['msg']}"} for i in lint(r)]
            cfg = r / "config"
            for d in sorted(cfg.iterdir() if cfg.is_dir() else []):
                if (d / "site.json").exists():
                    m = read_tree(d)
                    found += [{"phase": "p3", "item": d.name, "msg": f"SCOPE {x}"} for x in SC.unverified(m["settings"] | m["scripts"])]
            tr = rj(r / "traceability.json") if (r / "traceability.json").exists() else {}
            for req, links in sorted((tr or {}).items()):
                for ref in (links or {}).get("config") or []:
                    if not config_path_exists(r, ref):
                        found.append({"phase": "p3", "item": req, "msg": f"traceability config path {ref} does not exist"})
            if bool(a.env) != bool(a.des):
                raise Fail("check p3: --env and --des go together — the built change for that environment is compared "
                           "with those DES (ADR-0029 B)")
            if a.env:
                try:
                    found += des_agreement(r, a.env, a.des, [])
                except GT.GateError as ex:
                    raise Fail(str(ex))
            else:
                print("note: the build was not compared with its DES — give --env <target> --des DES-… (G3 does)")
        else:
            try:
                found = PC.CHECKS[a.phase](r)
            except GT.GateError as ex:
                raise Fail(str(ex))
        for x in found:
            print(f"{x['phase'].upper()} {x['item']}: {x['msg']}")
        print(f"{len(found)} finding(s)")
        return 1 if found else 0

    if a.cmd == "lint":
        issues = lint(r)
        by_rule = Counter(i["rule"] for i in issues)
        LG.record_metric(issues=len(issues), by_rule=dict(sorted(by_rule.items())))
        if a.summary:                                   # counts first; the full list stays one command away
            for rule, n in sorted(by_rule.items()):
                sites = Counter(i["site"] for i in issues if i["rule"] == rule)
                top = ", ".join(f"{s} {c}" for s, c in sites.most_common(5))
                print(f"{rule:10} {n:4}  {top}{' …' if len(sites) > 5 else ''}")
        else:
            for i in issues:
                print(f"{i['rule']}  {i['site']}  {i['msg']}")
        print(f"{len(issues)} issue(s)")
        return 1 if issues else 0

    if a.cmd == "coverage":
        env_conf(r, a.env)
        c = coverage(r, a.env)
        print(f"coverage for env {a.env} (test results of other environments are not counted)")
        for row in c["rows"]:
            other = [f"{k.replace('_', '-')}: {row[k]}" for k in ("api_only", "failed", "error", "not_run") if row[k]]
            print(f"{row['status']:8} {row['req']:10} design={row['design']} config={row['config']} "
                  f"tests={row['passed'] + row['api_only']}/{row['tests']}"
                  + (f" ({', '.join(other)})" if other else "")
                  + (f" {'; '.join(row['why'])}" if row["why"] else "")
                  + (f" missing design={row['missing_design']}" if row["missing_design"] else "")
                  + (f" missing={row['missing_config']}" if row["missing_config"] else ""))
        if not c["rows"]:
            print("GAP      traceability.json lists no requirement — nothing is covered")
        return 0 if c["ok"] else 1

    e = env_conf(r, a.env)
    live = logical(rj(Path(a.export)), e)
    git = read_tree(r / "config" / a.site)
    diffs = flat_diff(same_meta(live, git), git)

    if a.cmd == "diff":
        print(md_diff(diffs, labels(git) | labels(live), f"{a.env}/{a.site}: live vs git"))
        return 0

    if a.cmd == "drift":
        ddiffs, text = drift_report(r, e, a.env, a.site, rj(Path(a.export)), a.baseline)
        LG.record_metric(differences=len(ddiffs))
        print(text)
        return 1 if ddiffs else 0

    if a.cmd == "classify":
        print(json.dumps(classify(diffs), ensure_ascii=False, indent=2))
        return 0

    if a.cmd == "slots":
        led = rj(r / "design/slot-ledger.json").get(a.site, {})
        coll = slot_collisions(live["settings"], git["settings"], led)
        for c in coll:
            print(f"SLOT {c['kind']:15} {c['msg']}")
        print(f"{a.env}/{a.site}: {len(coll)} slot issue(s)")
        return 1 if coll else 0

    if a.cmd == "plan":
        if e.get("role") == "prod":
            print("note: production plans are executed by the customer-side runner (ADR-0003)")
        export = rj(Path(a.export))
        drift_note = "no applied release recorded: first release, drift not checkable"
        if releases_for(r, a.env, a.site, "applied"):
            ddiffs, dtext = drift_report(r, e, a.env, a.site, export, None)
            if ddiffs and not a.accept_drift:
                print(dtext)
                print("plan REFUSED: the environment drifted from its last release (I2, D11). "
                      "Resolve the drift, or pass --accept-drift <decision record>.")
                return 1
            drift_note = "clean" if not ddiffs else f"drift accepted by {a.accept_drift}"
        ledger_p = r / "design/slot-ledger.json"
        if not ledger_p.exists():
            print("plan REFUSED: design/slot-ledger.json is missing — the slot-collision check cannot run (A2)")
            return 1
        coll = slot_collisions(live["settings"], git["settings"], rj(ledger_p).get(a.site, {}))
        if coll:
            for c in coll:
                print(f"SLOT {c['kind']:15} {c['msg']}")
            print("plan REFUSED: column-slot check failed (A2, ADR-0002). Resolve in the ledger / git first.")
            return 1
        cls = classify(diffs)
        if cls["classification"] == "data-impacting" or a.migration:   # a given --migration is checked, never dropped
            probs = migration_problems(r, a.migration)
            if probs:
                for x in cls["data_impacting"]:
                    print(f"DATA {x}")
                for x in probs:
                    print(f"MIGRATION {x}")
                print("plan REFUSED: data-impacting change needs a migration (ADR-0004)" if cls["classification"] == "data-impacting"
                      else "plan REFUSED: the --migration folder is incomplete (ADR-0004); no files written")
                return 1
            ntc = nothing_to_convert_problems(r, a.migration, {a.site} if cls["classification"] == "data-impacting" else set(),
                                              e.get("role"))
            if ntc:
                for x in ntc:
                    print(f"MIGRATION {x}")
                print("plan REFUSED: nothing-to-convert migration not allowed here (ADR-0004); no files written")
                return 1
            nc = no_conversion_problems(r, a.migration, {a.site} if cls["classification"] == "data-impacting" else set(),
                                        e.get("role"))
            if nc:
                for x in nc:
                    print(f"MIGRATION {x}")
                print("plan REFUSED: no_conversion migration not allowed here (ADR-0004); no files written")
                return 1
        refusal = live_only_in_git_refusal(a.site, git)
        if refusal:
            print(refusal)
            return 1
        live_site = site_data(export)
        new = payload(git, e, a.site)
        missing = sorted(set(live_site["SiteSettings"]) - set(new["SiteSettings"]) - {"ServerScripts", "Scripts", "Styles", "Htmls"}
                         - set(HTTP.LIVE_ONLY_KEYS))
        rollback = {k: without_live_only(live_site[k]) if k == "SiteSettings" else live_site[k]
                    for k in ("Title", "Body", "ReferenceType", "SiteSettings") if k in live_site}
        # raw-diff.md is built from the whole live export and config/ (meta included), so those are checked too
        found = {part: secrets_in(obj) for part, obj in (("payload (config/)", new), ("rollback (live)", rollback),
                                                         ("live export", export), ("config/", git))}
        if any(found.values()):                  # L-SEC-01 before anything reaches releases/ (I7, ADR-0005)
            names = sorted({n for v in found.values() for n in v})
            print("plan REFUSED: L-SEC-01 secret-like values in the " + "; ".join(
                f"{part}: {', '.join(n)}" for part, n in found.items() if n) + " — no files written. Secrets must not "
                "reach git (I7, ADR-0005): move them out of the configuration (and out of the live site), then plan again"
                + (f". {SF.HINT}" if set(names) & SF.NAMES else ""))
            return 1
        rel = r / "releases" / a.release
        snap = json.dumps(export, ensure_ascii=False, sort_keys=True)
        plan = {
            "release": a.release, "env": a.env, "site": a.site, "site_id": e["sites"][a.site]["id"],
            "status": "planned",
            "snapshot_sha256": hashlib.sha256(snap.encode()).hexdigest(),
            "checks": {"L-DEP-01_complete_payload": not missing, "keys_missing_from_payload": missing,
                       "drift_vs_last_release": drift_note, "slot_collisions": "clean",
                       "migration": a.migration or None},
            "classification": classify(diffs),
            "steps": [{"op": "updatesite", "site_id": e["sites"][a.site]["id"], "payload_file": "payload.json"}],
            "rollback": [{"op": "updatesite", "site_id": e["sites"][a.site]["id"], "payload_file": "rollback.json"}],
        }
        wj(rel / "plan.json", plan)
        wj(rel / "payload.json", new)
        wj(rel / "rollback.json", rollback)
        (rel / "raw-diff.md").write_text(md_diff(diffs, labels(git) | labels(live), f"{a.env}/{a.site}: live (before) vs git (after)"), encoding="utf-8", newline="\n")
        print(f"plan written to releases/{a.release}/ — {len(diffs)} change(s), {plan['classification']['classification']}"
              + ("" if not missing else f"; L-DEP-01 FAILED: {missing}"))
        return 1 if missing else 0
    return 2


def cli(argv=None) -> int:
    """Entry point of the command line: a refusal (`Fail`) is one line, exit 2; so is a Pleasanter that cannot be reached
    or answers wrongly (`TransportError`) where the command did not report it itself. Any other error was not expected by
    pls: the person sees one line (exit 3), the trace only when PLS_DEBUG=1 is set; the run log has already recorded
    the message (pls_log.run)."""
    try:
        return main(argv)
    except (Fail, HTTP.TransportError) as ex:
        print(f"pls: {ex}", file=sys.stderr)
        return 2
    except Exception as ex:                                         # noqa: BLE001 — the last line of defence
        import os
        import traceback
        if os.environ.get("PLS_DEBUG") == "1":
            traceback.print_exc()
        first = (str(ex).splitlines() or [""])[0][:300]
        print(f"pls: unexpected error ({type(ex).__name__}{': ' + first if first else ''}) — pls stopped here; nothing "
              f"after this point ran. If the message does not point to this machine (a file, the disk, the network), it "
              f"is a defect in pls: run the command again with PLS_DEBUG=1 and report the trace.", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(cli())
