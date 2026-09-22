"""Ownership request state machine: draft → review → Director General → ADTR/SMS stubs."""

from __future__ import annotations

import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from .books import lookup as book_lookup
from .patterns import PATTERNS, suggest_pattern
from .pricing import QuoteError, quote_price
from .settings import (
    ENTITY_TYPES,
    KINDS,
    allowed_categories,
    load_settings,
    reviewer_ids,
    reviewer_label,
)
from .store import (
    ADTR_NAME,
    REQUESTS_NAME,
    SMS_NAME,
    letters_dir,
    locked,
    read_json,
    write_json,
)

STATUSES = ("draft", "submitted", "in_review", "awaiting_dg", "approved", "rejected")


class MulkiyaError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _new_id() -> str:
    return "mk-" + uuid.uuid4().hex[:10]


def _load_all() -> list[dict]:
    rows = read_json(REQUESTS_NAME, [])
    return rows if isinstance(rows, list) else []


def _save_all(rows: list[dict]) -> None:
    write_json(REQUESTS_NAME, rows)


def _find(rows: list[dict], request_id: str) -> dict:
    for row in rows:
        if row.get("id") == request_id:
            return row
    raise MulkiyaError("request not found")


def _event(row: dict, kind: str, role: str, detail: dict | None = None) -> None:
    row.setdefault("events", []).append(
        {"at": _now(), "kind": kind, "role": role, "detail": detail or {}}
    )


def _public(row: dict) -> dict:
    out = deepcopy(row)
    out["has_letter"] = bool(out.get("letter_name"))
    out.pop("letter_name", None)
    return out


def get_request(request_id: str) -> dict:
    with locked():
        return _public(_find(_load_all(), request_id))


def list_requests(role: str) -> list[dict]:
    cfg = load_settings()
    revs = set(reviewer_ids(cfg))
    with locked():
        rows = _load_all()
    if role in revs:
        visible = [r for r in rows if r.get("status") in ("in_review", "awaiting_dg", "approved", "rejected")]
    elif role == "dg":
        visible = [r for r in rows if r.get("status") in ("awaiting_dg", "approved", "rejected")]
    else:
        visible = rows
    visible.sort(key=lambda r: r.get("updated_at") or "", reverse=True)
    return [_public(r) for r in visible]


def create_request(body: dict, *, role: str = "company") -> dict:
    if role not in ("company", "admin"):
        raise MulkiyaError("only a company can open a request")
    cfg = load_settings()
    plate = str(body.get("plate") or "").strip()
    try:
        cid = int(body.get("category_id"))
    except (TypeError, ValueError) as exc:
        raise MulkiyaError("category is required") from exc
    if cid not in allowed_categories(cfg):
        raise MulkiyaError("this category is not in the ownership service")
    kind = str(body.get("plate_type") or "private")
    if kind not in KINDS:
        raise MulkiyaError("unknown plate kind")
    entity_type = str(body.get("entity_type") or "private")
    if entity_type not in ENTITY_TYPES:
        raise MulkiyaError("unknown entity type")
    entity_name = str(body.get("entity_name") or "").strip()
    if not entity_name:
        raise MulkiyaError("company name is required")
    if not plate.isdigit() or not (1 <= len(plate) <= 6):
        raise MulkiyaError("plate must be 1 to 6 digits")
    pat = str(body.get("pattern") or "").strip() or suggest_pattern(plate)
    if pat not in PATTERNS:
        raise MulkiyaError("unknown pattern")
    try:
        years = int(body.get("years") if body.get("years") is not None else cfg["default_years"])
    except (TypeError, ValueError) as exc:
        raise MulkiyaError("years must be a number") from exc
    now = _now()
    row = {
        "id": _new_id(),
        "status": "draft",
        "created_at": now,
        "updated_at": now,
        "entity_type": entity_type,
        "entity_name": entity_name,
        "plate": plate,
        "plate_type": kind,
        "category_id": cid,
        "pattern": pat,
        "years": years,
        "letter_name": None,
        "suggested_pattern": suggest_pattern(plate),
        "quote": None,
        "snapshot": None,
        "votes": {},
        "dg": None,
        "parent_id": None,
        "events": [],
    }
    _event(row, "created", role, {"plate": plate, "category_id": cid})
    with locked():
        rows = _load_all()
        rows.append(row)
        _save_all(rows)
    return _public(row)


def update_draft(request_id: str, body: dict, *, role: str = "company") -> dict:
    if role not in ("company", "admin"):
        raise MulkiyaError("only a company can edit a draft")
    cfg = load_settings()
    with locked():
        rows = _load_all()
        row = _find(rows, request_id)
        if row["status"] != "draft":
            raise MulkiyaError("only a draft can be edited")
        if "entity_name" in body:
            name = str(body.get("entity_name") or "").strip()
            if not name:
                raise MulkiyaError("company name is required")
            row["entity_name"] = name
        if "entity_type" in body:
            entity_type = str(body.get("entity_type") or "")
            if entity_type not in ENTITY_TYPES:
                raise MulkiyaError("unknown entity type")
            row["entity_type"] = entity_type
        if "plate" in body:
            plate = str(body.get("plate") or "").strip()
            if not plate.isdigit() or not (1 <= len(plate) <= 6):
                raise MulkiyaError("plate must be 1 to 6 digits")
            row["plate"] = plate
            row["suggested_pattern"] = suggest_pattern(plate)
        if "plate_type" in body:
            kind = str(body.get("plate_type") or "")
            if kind not in KINDS:
                raise MulkiyaError("unknown plate kind")
            row["plate_type"] = kind
        if "category_id" in body:
            try:
                cid = int(body.get("category_id"))
            except (TypeError, ValueError) as exc:
                raise MulkiyaError("category is required") from exc
            if cid not in allowed_categories(cfg):
                raise MulkiyaError("this category is not in the ownership service")
            row["category_id"] = cid
        if "pattern" in body:
            pat = str(body.get("pattern") or "").strip()
            if pat not in PATTERNS:
                raise MulkiyaError("unknown pattern")
            row["pattern"] = pat
        if "years" in body:
            try:
                years = int(body.get("years"))
            except (TypeError, ValueError) as exc:
                raise MulkiyaError("years must be a number") from exc
            row["years"] = years
        row["quote"] = None
        row["updated_at"] = _now()
        _event(row, "updated", role, {})
        _save_all(rows)
        return _public(row)


def attach_letter(request_id: str, stored_name: str, *, role: str = "company") -> dict:
    if role not in ("company", "admin"):
        raise MulkiyaError("only a company can attach a letter")
    with locked():
        rows = _load_all()
        row = _find(rows, request_id)
        if row["status"] != "draft":
            raise MulkiyaError("only a draft can take a letter")
        row["letter_name"] = stored_name
        row["updated_at"] = _now()
        _event(row, "letter", role, {"name": stored_name})
        _save_all(rows)
        return _public(row)


def letter_path(request_id: str) -> Path:
    with locked():
        row = _find(_load_all(), request_id)
    name = row.get("letter_name")
    if not name:
        raise MulkiyaError("no letter on this request")
    path = letters_dir() / str(name)
    if not path.exists():
        raise MulkiyaError("letter file is missing")
    return path


def _quote_for(row: dict, cfg: dict) -> dict:
    try:
        return quote_price(
            plate=row["plate"],
            category_id=int(row["category_id"]),
            pattern=row["pattern"],
            years=int(row["years"]),
            settings=cfg,
        )
    except QuoteError as exc:
        raise MulkiyaError(str(exc)) from exc


def refresh_quote(request_id: str) -> dict:
    cfg = load_settings()
    with locked():
        rows = _load_all()
        row = _find(rows, request_id)
        if row["status"] != "draft":
            raise MulkiyaError("quote is locked after submit")
        q = _quote_for(row, cfg)
        row["quote"] = q
        row["updated_at"] = _now()
        _save_all(rows)
        return _public(row)


def submit_request(request_id: str, *, role: str = "company") -> dict:
    if role not in ("company", "admin"):
        raise MulkiyaError("only a company can submit")
    cfg = load_settings()
    with locked():
        rows = _load_all()
        row = _find(rows, request_id)
        if row["status"] != "draft":
            raise MulkiyaError("only a draft can be submitted")
        if not row.get("letter_name"):
            raise MulkiyaError("upload the official letter first")
        hit = book_lookup(row["plate"], int(row["category_id"]))
        if hit["already_titled"]:
            raise MulkiyaError(
                "this plate is already in the ownership extract, so a new grant is not opened from here"
            )
        q = _quote_for(row, cfg)
        if q.get("empty") or not q.get("price"):
            raise MulkiyaError("no sample sales in that window, so there is no price")
        snapshot = {
            "average": q["average"],
            "n": q["n"],
            "multiplier_pct": q["multiplier_pct"],
            "price": q["price"],
            "years": q["years"],
            "as_of": q["as_of"],
            "pattern": q["pattern"],
            "category_id": q["category_id"],
            "plate": q["plate"],
            "source": "sample",
        }
        row["quote"] = q
        row["snapshot"] = snapshot
        row["votes"] = {}
        row["dg"] = None
        row["status"] = "in_review"
        row["updated_at"] = _now()
        _event(row, "submitted", role, {"price": snapshot["price"]})
        _save_all(rows)
        return _public(row)


def vote(request_id: str, *, role: str, decision: str, remark: str) -> dict:
    cfg = load_settings()
    ids = reviewer_ids(cfg)
    if role not in ids:
        raise MulkiyaError("only a reviewer can vote")
    choice = str(decision or "").strip().lower()
    if choice not in ("accept", "reject"):
        raise MulkiyaError("vote must be accept or reject")
    note = str(remark or "").strip()
    if not note:
        raise MulkiyaError("a remark is required")
    with locked():
        rows = _load_all()
        row = _find(rows, request_id)
        if row["status"] != "in_review":
            raise MulkiyaError("this request is not with the committee")
        votes = row.setdefault("votes", {})
        if role in votes:
            raise MulkiyaError("this reviewer already voted")
        votes[role] = {
            "decision": choice,
            "remark": note,
            "at": _now(),
            "label": reviewer_label(role, cfg),
        }
        _event(row, "voted", role, {"decision": choice})
        if all(r in votes for r in ids):
            row["status"] = "awaiting_dg"
            _event(row, "committee_done", role, {"n": len(ids)})
        row["updated_at"] = _now()
        _save_all(rows)
        return _public(row)


def _append_feed(name: str, record: dict) -> None:
    rows = read_json(name, [])
    if not isinstance(rows, list):
        rows = []
    rows.append(record)
    write_json(name, rows)


def decide(request_id: str, *, role: str, decision: str, remark: str) -> dict:
    if role != "dg":
        raise MulkiyaError("only the Director General can decide")
    choice = str(decision or "").strip().lower()
    if choice not in ("accept", "reject"):
        raise MulkiyaError("decision must be accept or reject")
    note = str(remark or "").strip()
    if not note:
        raise MulkiyaError("a remark is required")
    with locked():
        rows = _load_all()
        row = _find(rows, request_id)
        if row["status"] != "awaiting_dg":
            raise MulkiyaError("the committee has not finished")
        row["dg"] = {"decision": choice, "remark": note, "at": _now()}
        if choice == "accept":
            row["status"] = "approved"
            snap = row.get("snapshot") or {}
            price = int(snap.get("price") or 0)
            adtr = {
                "at": _now(),
                "request_id": row["id"],
                "plate": row["plate"],
                "category_id": row["category_id"],
                "pattern": row["pattern"],
                "price": price,
                "years": snap.get("years"),
                "multiplier_pct": snap.get("multiplier_pct"),
                "source": "poc_stub",
            }
            sms = {
                "at": _now(),
                "request_id": row["id"],
                "plate": row["plate"],
                "category_id": row["category_id"],
                "price": price,
                "message": (
                    f"Ownership of plate {row['plate']} category {row['category_id']} "
                    f"is approved at AED {price:,}. (POC SMS stub)"
                ),
                "source": "poc_stub",
            }
            _append_feed(ADTR_NAME, adtr)
            _append_feed(SMS_NAME, sms)
            _event(row, "approved", role, {"price": price})
            _event(row, "adtr", "system", {"stub": True})
            _event(row, "sms", "system", {"stub": True})
        else:
            row["status"] = "rejected"
            _event(row, "rejected", role, {})
        row["updated_at"] = _now()
        _save_all(rows)
        return _public(row)


def recalculate(request_id: str, *, role: str = "admin") -> dict:
    if role not in ("admin", "company"):
        raise MulkiyaError("only admin can recalculate")
    cfg = load_settings()
    with locked():
        rows = _load_all()
        src = _find(rows, request_id)
        if src["status"] != "approved":
            raise MulkiyaError("only an approved ownership can be recalculated")
        q = quote_price(
            plate=src["plate"],
            category_id=int(src["category_id"]),
            pattern=src["pattern"],
            years=int(cfg["default_years"]),
            settings=cfg,
        )
        if q.get("empty") or not q.get("price"):
            raise MulkiyaError("no sample sales in that window, so there is no new price")
        snapshot = {
            "average": q["average"],
            "n": q["n"],
            "multiplier_pct": q["multiplier_pct"],
            "price": q["price"],
            "years": q["years"],
            "as_of": q["as_of"],
            "pattern": q["pattern"],
            "category_id": q["category_id"],
            "plate": q["plate"],
            "source": "sample",
        }
        now = _now()
        child = {
            "id": _new_id(),
            "status": "in_review",
            "created_at": now,
            "updated_at": now,
            "entity_type": src["entity_type"],
            "entity_name": src["entity_name"],
            "plate": src["plate"],
            "plate_type": src["plate_type"],
            "category_id": src["category_id"],
            "pattern": src["pattern"],
            "years": snapshot["years"],
            "letter_name": src.get("letter_name"),
            "suggested_pattern": suggest_pattern(src["plate"]),
            "quote": q,
            "snapshot": snapshot,
            "votes": {},
            "dg": None,
            "parent_id": src["id"],
            "events": [],
        }
        _event(child, "recalculated", role, {"from": src["id"], "price": snapshot["price"]})
        _event(src, "recalculate_spawned", role, {"child": child["id"]})
        src["updated_at"] = now
        rows.append(child)
        _save_all(rows)
        return _public(child)


def list_feed() -> dict:
    with locked():
        adtr = read_json(ADTR_NAME, [])
        sms = read_json(SMS_NAME, [])
    if not isinstance(adtr, list):
        adtr = []
    if not isinstance(sms, list):
        sms = []
    return {"adtr": adtr, "sms": sms}
