"""Ownership request state machine: draft → review → Director General → ADTR/SMS stubs."""

from __future__ import annotations

import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from .books import lookup as book_lookup
from .evaluations import EvaluationError, find_approved_line
from .patterns import PATTERNS, suggest_pattern
from .pricing import QuoteError, quote_price
from .model import priced_quote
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
    EVALUATIONS_NAME,
    REQUESTS_NAME,
    SMS_NAME,
    letters_dir,
    locked,
    read_json,
    stamp,
    write_json,
)

STATUSES = ("draft", "submitted", "in_review", "awaiting_dg", "approved", "rejected")


class MulkiyaError(ValueError):
    pass


# Digits whose suggested pattern is stable. Tried in order until one is not
# already titled and the category has auction sales for that pattern.
_OPEN_PLATES = (
    ("1881", "palindrome"),
    ("1221", "palindrome"),
    ("3443", "palindrome"),
    ("4554", "palindrome"),
    ("2024", "year"),
    ("2019", "year"),
    ("1996", "year"),
    ("2027", "year"),
    ("2029", "year"),
    ("1111", "repdigit"),
    ("2222", "repdigit"),
    ("7777", "repdigit"),
    ("1234", "sequence"),
    ("2345", "sequence"),
    ("1357", "sequence"),
    ("1000", "round"),
    ("5000", "round"),
    ("1122", "paired"),
    ("1212", "alternating"),
    ("2112", "palindrome"),
    ("1112", "run"),
    ("1222", "run"),
    ("1396", "other"),
    ("2573", "other"),
    ("4829", "other"),
)


def open_example(*, category_id: int | None = None, years: int | None = None) -> dict:
    """A plate the applicant can actually submit for the chosen category.

    Prefers that category. If every candidate there is already titled or has
    no auction sales, tries the other ownership categories.
    """
    cfg = load_settings()
    cats = allowed_categories(cfg)
    if category_id is not None:
        try:
            chosen = int(category_id)
        except (TypeError, ValueError) as exc:
            raise MulkiyaError("category is required") from exc
        if chosen not in cats:
            raise MulkiyaError("this category is not in the ownership service")
        ordered = [chosen] + [cid for cid in cats if cid != chosen]
    else:
        ordered = list(cats)
    try:
        look = int(years if years is not None else cfg["default_years"])
    except (TypeError, ValueError) as exc:
        raise MulkiyaError("years must be a number") from exc
    priced: dict[tuple[int, str], dict] = {}
    for cid in ordered:
        for plate, pat in _OPEN_PLATES:
            if suggest_pattern(plate) != pat:
                continue
            key = (cid, pat)
            if key not in priced:
                try:
                    priced[key] = quote_price(
                        plate=plate,
                        category_id=cid,
                        pattern=pat,
                        years=look,
                        settings=cfg,
                    )
                except QuoteError:
                    priced[key] = {"empty": True}
            quote = priced[key]
            if quote.get("empty") or not quote.get("price"):
                continue
            if book_lookup(plate, cid)["already_titled"]:
                continue
            return {
                "plate": plate,
                "category_id": cid,
                "pattern": pat,
                "years": look,
                "price": quote["price"],
            }
    raise MulkiyaError("no open plate has sales for these categories")


def _live_pack_ids() -> set[str]:
    packs = read_json(EVALUATIONS_NAME, [])
    if not isinstance(packs, list):
        return set()
    return {str(row.get("id") or "") for row in packs if row.get("id")}


def _pack_id_of(row: dict) -> str:
    eid = str(row.get("evaluation_id") or "").strip()
    if eid:
        return eid
    snap = row.get("snapshot") if isinstance(row.get("snapshot"), dict) else {}
    return str(snap.get("evaluation_id") or "").strip()


def _tied_to_live_pack(row: dict, live: set[str] | None = None) -> bool:
    ids = live if live is not None else _live_pack_ids()
    eid = _pack_id_of(row)
    return bool(eid) and eid in ids


def _request_doc_names(row: dict) -> list[str]:
    names = []
    for field in ("letter_name", "licence_name", "rep_card_name"):
        if row.get(field):
            names.append(str(row[field]))
    for item in row.get("extra_files") or []:
        if isinstance(item, dict) and item.get("name"):
            names.append(str(item["name"]))
    return names


def _unlink_docs(names: list[str]) -> None:
    root = letters_dir()
    for name in names:
        path = root / name
        if path.exists():
            path.unlink()


def drop_requests_for_evaluation(evaluation_id: str) -> int:
    """When a pack is deleted, its company requests go with it."""
    eid = str(evaluation_id or "").strip()
    if not eid:
        return 0
    docs: list[str] = []
    n = 0
    with locked():
        rows = _load_all()
        kept = []
        for row in rows:
            if _pack_id_of(row) == eid:
                docs.extend(_request_doc_names(row))
                n += 1
            else:
                kept.append(row)
        if n:
            _save_all(kept)
    _unlink_docs(docs)
    return n


def _live_rows() -> list[dict]:
    """Requests whose evaluation pack still exists. Reading never deletes anything;
    deleting a pack removes its requests (drop_requests_for_evaluation)."""
    live = _live_pack_ids()
    return [row for row in _load_all() if _tied_to_live_pack(row, live)]


def _check_owner(row: dict, role: str | None, owner: str | None) -> None:
    """A company account only reaches the requests it opened."""
    if role == "company" and owner and row.get("owner_id") != owner:
        raise MulkiyaError("request not found")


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
        stamp({"at": _now(), "kind": kind, "role": role, "detail": detail or {}})
    )


def _public(row: dict) -> dict:
    out = deepcopy(row)
    out["has_letter"] = bool(out.get("letter_name"))
    out["has_licence"] = bool(out.get("licence_name"))
    out["has_rep_card"] = bool(out.get("rep_card_name"))
    out.pop("letter_name", None)
    out.pop("licence_name", None)
    out.pop("rep_card_name", None)
    return out


def get_request(request_id: str, *, role: str | None = None, owner: str | None = None) -> dict:
    with locked():
        row = _find(_live_rows(), request_id)
    _check_owner(row, role, owner)
    return _public(row)


def list_requests(role: str, owner: str | None = None) -> list[dict]:
    cfg = load_settings()
    revs = set(reviewer_ids(cfg))
    with locked():
        rows = _live_rows()
    if role == "evaluator":
        visible = []
    elif role == "committee" or role in revs:
        visible = []
    elif role == "dg":
        visible = [r for r in rows if r.get("status") in ("submitted", "approved")]
    elif role == "company" and owner:
        visible = [r for r in rows if r.get("owner_id") == owner]
    else:
        visible = rows
    visible.sort(key=lambda r: r.get("updated_at") or "", reverse=True)
    return [_public(r) for r in visible]


def create_request(body: dict, *, role: str = "company", owner: str | None = None) -> dict:
    if role not in ("company", "admin"):
        raise MulkiyaError("only a company can open a request")
    evaluation_id = str(body.get("evaluation_id") or "").strip()
    if not evaluation_id:
        raise MulkiyaError("pick a plate from an approved evaluation")
    plate = str(body.get("plate") or "").strip()
    try:
        cid = int(body.get("category_id"))
    except (TypeError, ValueError) as exc:
        raise MulkiyaError("category is required") from exc
    try:
        pack, line = find_approved_line(evaluation_id, plate, cid)
    except EvaluationError as exc:
        raise MulkiyaError(str(exc)) from exc
    kind = str(body.get("plate_type") or line.get("plate_type") or "private")
    if kind not in KINDS:
        raise MulkiyaError("unknown plate kind")
    entity_type = str(body.get("entity_type") or "private")
    if entity_type not in ENTITY_TYPES:
        raise MulkiyaError("unknown entity type")
    entity_name = str(body.get("entity_name") or "").strip()
    if not entity_name:
        raise MulkiyaError("company name is required")
    applicant = "individual" if str(body.get("applicant") or "company") == "individual" else "company"
    snapshot = {
        "average": line["evaluation_price"],
        "n": line.get("n_sales") or 0,
        "multiplier_pct": pack["multiplier_pct"],
        "price": line["ownership_price"],
        "years": pack["years"],
        "pattern": line.get("pattern") or pack.get("pattern"),
        "category_id": line["category_id"],
        "plate": line["plate"],
        "source": line.get("source") or "auction",
        "remark": line.get("remark"),
        "evaluation_id": pack["id"],
    }
    now = _now()
    with locked():
        rows = _load_all()
        for existing in rows:
            if (
                existing.get("evaluation_id") == pack["id"]
                and str(existing.get("plate")) == str(line["plate"])
                and int(existing.get("category_id")) == int(line["category_id"])
                and existing.get("owner_id") == owner
            ):
                return _public(existing)
        row = {
            "id": _new_id(),
            "status": "draft",
            "created_at": now,
            "updated_at": now,
            "owner_id": owner,
            "entity_type": entity_type,
            "entity_name": entity_name,
            "applicant": applicant,
            "evaluation_id": pack["id"],
            "plate": str(line["plate"]),
            "plate_type": kind,
            "category_id": int(line["category_id"]),
            "pattern": line.get("pattern") or pack.get("pattern"),
            "years": int(pack["years"]),
            "letter_name": None,
            "licence_name": None,
            "rep_card_name": None,
            "history": None,
            "itc": None,
            "rejection": None,
            "previous_snapshot": None,
            "multiplier_pct": int(pack["multiplier_pct"]),
            "suggested_pattern": suggest_pattern(line["plate"]),
            "quote": None,
            "snapshot": snapshot,
            "votes": {},
            "dg": None,
            "parent_id": None,
            "events": [],
        }
        _event(
            row,
            "created",
            role,
            {"plate": row["plate"], "category_id": row["category_id"], "evaluation_id": pack["id"]},
        )
        rows.append(row)
        _save_all(rows)
        return _public(row)


def update_draft(request_id: str, body: dict, *, role: str = "company", owner: str | None = None) -> dict:
    if role not in ("company", "admin"):
        raise MulkiyaError("only a company can edit a draft")
    cfg = load_settings()
    with locked():
        rows = _load_all()
        row = _find(rows, request_id)
        _check_owner(row, role, owner)
        if row["status"] != "draft":
            raise MulkiyaError("only a draft can be edited")
        if "applicant" in body:
            row["applicant"] = "individual" if str(body.get("applicant") or "") == "individual" else "company"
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
        locked_plate = bool(row.get("evaluation_id"))
        if not locked_plate:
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


def delete_request(request_id: str, *, role: str = "company", owner: str | None = None) -> dict:
    """Remove a company request. Admin can clear any status; a company can drop drafts and approved rows."""
    if role not in ("company", "admin"):
        raise MulkiyaError("only a company can delete a request")
    with locked():
        rows = _load_all()
        row = _find(rows, request_id)
        _check_owner(row, role, owner)
        if role != "admin" and row["status"] not in ("draft", "approved"):
            raise MulkiyaError("only a draft or an approved ownership can be deleted")
        docs = _request_doc_names(row)
        kept = [item for item in rows if item.get("id") != row["id"]]
        _save_all(kept)
    _unlink_docs(docs)
    return {"ok": True, "id": request_id}


_DOC_FIELDS = {
    "letter": "letter_name",
    "licence": "licence_name",
    "rep_card": "rep_card_name",
}


def attach_letter(
    request_id: str,
    stored_name: str,
    *,
    role: str = "company",
    kind: str = "letter",
    label: str = "",
    owner: str | None = None,
) -> dict:
    if role not in ("company", "admin"):
        raise MulkiyaError("only a company can attach a letter")
    doc_kind = kind or "letter"
    field = _DOC_FIELDS.get(doc_kind)
    if doc_kind != "extra" and not field:
        raise MulkiyaError("unknown document")
    with locked():
        rows = _load_all()
        row = _find(rows, request_id)
        _check_owner(row, role, owner)
        if row["status"] != "draft":
            raise MulkiyaError("only a draft can take a letter")
        if doc_kind == "extra":
            title = str(label or "").strip()
            if not title:
                raise MulkiyaError("document name is required")
            kept = [item for item in (row.get("extra_files") or []) if item.get("label") != title]
            kept.append({"label": title, "name": stored_name})
            row["extra_files"] = kept
        else:
            row[field] = stored_name
        row["updated_at"] = _now()
        _event(row, "letter", role, {"name": stored_name, "kind": doc_kind, "label": label})
        _save_all(rows)
        return _public(row)


def letter_path(
    request_id: str, *, kind: str = "letter", label: str = "", role: str | None = None, owner: str | None = None
) -> Path:
    with locked():
        row = _find(_load_all(), request_id)
    _check_owner(row, role, owner)
    doc_kind = kind or "letter"
    name = None
    if doc_kind == "extra":
        title = str(label or "").strip()
        for item in row.get("extra_files") or []:
            if str(item.get("label") or "") == title:
                name = item.get("name")
                break
    else:
        field = _DOC_FIELDS.get(doc_kind, "letter_name")
        name = row.get(field)
    if not name:
        raise MulkiyaError("no letter on this request")
    path = letters_dir() / str(name)
    if not path.exists():
        raise MulkiyaError("letter file is missing")
    return path


def _quote_for(row: dict, cfg: dict, *, across_categories: bool | None = None) -> dict:
    pct = row.get("multiplier_pct")
    across = bool(row.get("across_categories") if across_categories is None else across_categories)
    try:
        return priced_quote(
            plate=row["plate"],
            category_id=int(row["category_id"]),
            plate_type=row.get("plate_type") or "private",
            pattern=row["pattern"],
            years=int(row["years"]),
            multiplier_pct=int(pct) if pct is not None else None,
            settings=cfg,
            across_categories=across,
        )
    except QuoteError as exc:
        raise MulkiyaError(str(exc)) from exc


def refresh_quote(request_id: str, *, role: str | None = None, owner: str | None = None) -> dict:
    cfg = load_settings()
    with locked():
        rows = _load_all()
        row = _find(rows, request_id)
        _check_owner(row, role, owner)
        if row["status"] != "draft":
            raise MulkiyaError("quote is locked after submit")
        q = _quote_for(row, cfg)
        row["quote"] = q
        row["updated_at"] = _now()
        _save_all(rows)
        return _public(row)


def submit_request(request_id: str, *, role: str = "company", owner: str | None = None) -> dict:
    if role not in ("company", "admin"):
        raise MulkiyaError("only a company can submit")
    cfg = load_settings()
    with locked():
        rows = _load_all()
        row = _find(rows, request_id)
        _check_owner(row, role, owner)
        if row["status"] != "draft":
            raise MulkiyaError("only a draft can be submitted")
        individual = row.get("applicant") == "individual"
        if not individual:
            if not row.get("letter_name"):
                raise MulkiyaError("upload the official letter first")
            if not row.get("licence_name"):
                raise MulkiyaError("upload the trade licence first")
            if not row.get("evaluation_id") and not row.get("rep_card_name"):
                raise MulkiyaError("upload the representative card first")
        needed = [
            str(item.get("label") or "").strip()
            for item in (cfg.get("extra_docs") or [])
            if str(item.get("entity_type") or "all") in ("all", row.get("entity_type"))
        ]
        have = {str(item.get("label") or "") for item in (row.get("extra_files") or [])}
        missing = [label for label in needed if label and label not in have]
        if missing and not individual:
            raise MulkiyaError("upload the extra document: " + missing[0])
        priced = bool(row.get("evaluation_id") and row.get("snapshot") and row["snapshot"].get("price"))
        if not priced:
            hit = book_lookup(row["plate"], int(row["category_id"]))
            if hit["already_titled"]:
                raise MulkiyaError(
                    "this plate is already in the ownership extract, so a new grant is not opened from here"
                )
            row["history"] = {
                "on_stock": bool(hit.get("on_stock")),
                "grant_count": int(hit.get("grant_count") or 0),
                "transfer_count": int(hit.get("transfer_count") or 0),
            }
        else:
            hit = book_lookup(row["plate"], int(row["category_id"]))
            row["history"] = {
                "on_stock": bool(hit.get("on_stock")),
                "grant_count": int(hit.get("grant_count") or 0),
                "transfer_count": int(hit.get("transfer_count") or 0),
            }
        if individual:
            row["status"] = "approved"
        else:
            row["status"] = "submitted"
        row["updated_at"] = _now()
        _event(row, "submitted", role, {"plate": row["plate"]})
        _save_all(rows)
        return _public(row)


def evaluate_request(
    request_id: str,
    body: dict,
    *,
    role: str = "evaluator",
) -> dict:
    if role != "evaluator":
        raise MulkiyaError("only the evaluator can price a request")
    cfg = load_settings()
    try:
        years = int(body.get("years"))
        pct = int(body.get("multiplier_pct"))
    except (TypeError, ValueError) as exc:
        raise MulkiyaError("years and percentage are required") from exc
    if years not in [int(n) for n in cfg.get("year_options") or []]:
        raise MulkiyaError("years are not in the admin list")
    if pct not in [int(n) for n in cfg.get("percent_options") or []]:
        raise MulkiyaError("percentage is not in the admin list")
    with locked():
        rows = _load_all()
        row = _find(rows, request_id)
        if row["status"] != "submitted":
            raise MulkiyaError("this request is not waiting for a price")
        if "category_id" in body and body.get("category_id") is not None:
            try:
                cid = int(body.get("category_id"))
            except (TypeError, ValueError) as exc:
                raise MulkiyaError("category is required") from exc
            if cid not in allowed_categories(cfg):
                raise MulkiyaError("this category is not in the ownership service")
            row["category_id"] = cid
        if body.get("pattern"):
            pat = str(body.get("pattern")).strip()
            if pat not in PATTERNS:
                raise MulkiyaError("unknown pattern")
            row["pattern"] = pat
        hit = book_lookup(row["plate"], int(row["category_id"]))
        if hit["already_titled"]:
            raise MulkiyaError(
                "this plate is already in the ownership extract, so a new grant is not opened from here"
            )
        row["years"] = years
        row["multiplier_pct"] = pct
        if "across_categories" in body:
            row["across_categories"] = bool(body.get("across_categories"))
        q = _quote_for(row, cfg)
        if q.get("empty") or not q.get("price"):
            raise MulkiyaError("no previous sale in that window, so there is no price")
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
            "source": q.get("source") or "auction",
            "remark": q.get("remark"),
        }
        row["quote"] = q
        row["snapshot"] = snapshot
        row["votes"] = {}
        row["dg"] = None
        row["status"] = "in_review"
        row["updated_at"] = _now()
        _event(row, "evaluated", role, {"price": snapshot["price"], "years": years, "multiplier_pct": pct})
        _save_all(rows)
        return _public(row)


def vote(request_id: str, *, role: str, decision: str, remark: str) -> dict:
    cfg = load_settings()
    ids = reviewer_ids(cfg)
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
        seat = role
        if role == "committee":
            seat = next((r for r in ids if r not in votes), None)
            if not seat:
                raise MulkiyaError("the committee has already voted")
        elif role not in ids:
            raise MulkiyaError("only the committee can vote")
        elif seat in votes:
            raise MulkiyaError("this reviewer already voted")
        votes[seat] = {
            "decision": choice,
            "remark": note,
            "at": _now(),
            "label": reviewer_label(seat, cfg),
        }
        _event(row, "voted", seat, {"decision": choice})
        if all(r in votes for r in ids):
            row["status"] = "awaiting_dg"
            _event(row, "committee_done", seat, {"n": len(ids)})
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
                "kind": "price",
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
                    f"Plate {row['plate']} category {row['category_id']} can complete ownership "
                    f"at AED {price:,}. Recorded here, not yet sent to ADTR."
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
            row["rejection"] = {"flag": True, "remark": note, "at": _now()}
            _event(row, "rejected", role, {"remark": note})
        row["updated_at"] = _now()
        _save_all(rows)
        return _public(row)


def recalculate(request_id: str, *, role: str = "admin", owner: str | None = None) -> dict:
    if role not in ("admin", "company"):
        raise MulkiyaError("only admin can recalculate")
    cfg = load_settings()
    with locked():
        rows = _load_all()
        src = _find(rows, request_id)
        _check_owner(src, role, owner)
        if src["status"] != "approved":
            raise MulkiyaError("only an approved ownership can be recalculated")
        snap = src.get("snapshot") or {}
        q = priced_quote(
            plate=src["plate"],
            category_id=int(src["category_id"]),
            plate_type=src.get("plate_type") or "private",
            pattern=src["pattern"],
            years=int(snap.get("years") or src.get("years") or cfg["default_years"]),
            multiplier_pct=int(snap.get("multiplier_pct") or cfg["multiplier_pct"]),
            settings=cfg,
        )
        if q.get("empty") or not q.get("price"):
            raise MulkiyaError("no previous sale in that window, so there is no new price")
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
            "source": q.get("source") or "auction",
            "remark": q.get("remark"),
            "evaluation_id": _pack_id_of(src),
        }
        now = _now()
        child = {
            "id": _new_id(),
            "status": "in_review",
            "created_at": now,
            "updated_at": now,
            # Same pack and same company as the approved request, so it stays listed.
            "evaluation_id": _pack_id_of(src),
            "owner_id": src.get("owner_id"),
            "entity_type": src["entity_type"],
            "entity_name": src["entity_name"],
            "applicant": src.get("applicant") or "company",
            "plate": src["plate"],
            "plate_type": src["plate_type"],
            "category_id": src["category_id"],
            "pattern": src["pattern"],
            "years": snapshot["years"],
            "multiplier_pct": snapshot["multiplier_pct"],
            "letter_name": src.get("letter_name"),
            "licence_name": src.get("licence_name"),
            "rep_card_name": src.get("rep_card_name"),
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


def review_docs(request_id: str, *, role: str, decision: str, remark: str) -> dict:
    if role not in ("admin", "dg"):
        raise MulkiyaError("only ITC admin can review documents")
    choice = str(decision or "").strip().lower()
    if choice not in ("accept", "reject"):
        raise MulkiyaError("decision must be accept or reject")
    note = str(remark or "").strip()
    if not note:
        raise MulkiyaError("a remark is required")
    with locked():
        rows = _load_all()
        row = _find(rows, request_id)
        if row["status"] != "submitted":
            raise MulkiyaError("this request is not waiting for document review")
        if row.get("applicant") == "individual":
            raise MulkiyaError("an individual finishes on TAMM")
        row["itc"] = {"decision": choice, "remark": note, "at": _now()}
        if choice == "accept":
            row["status"] = "approved"
            row["rejection"] = None
            _event(row, "docs_accepted", role, {"remark": note})
        else:
            row["status"] = "draft"
            row["rejection"] = {"flag": True, "remark": note, "at": _now(), "kind": "docs"}
            _event(row, "docs_rejected", role, {"remark": note})
        row["updated_at"] = _now()
        _save_all(rows)
        return _public(row)


def _save_ownership(row: dict, role: str) -> None:
    """Second ADTR write: the ownership itself, after TAMM or the service centre."""
    snap = row.get("snapshot") or {}
    row["status"] = "completed"
    _append_feed(
        ADTR_NAME,
        {
            "at": _now(),
            "kind": "ownership",
            "request_id": row["id"],
            "plate": row["plate"],
            "category_id": row["category_id"],
            "price": snap.get("price"),
            "applicant": row.get("applicant") or "company",
            "source": "poc_stub",
        },
    )
    _event(row, "ownership_saved", role, {"stub": True})


def mark_itc(request_id: str, *, role: str, signed: bool, paid: bool) -> dict:
    if role != "admin":
        raise MulkiyaError("only ITC admin can record the service centre step")
    with locked():
        rows = _load_all()
        row = _find(rows, request_id)
        if row["status"] != "approved":
            raise MulkiyaError("the Director General has not approved this price")
        if row.get("applicant") == "individual":
            raise MulkiyaError("an individual finishes on TAMM")
        row["itc"] = {"signed": bool(signed), "paid": bool(paid), "at": _now()}
        _event(row, "itc", role, {"signed": bool(signed), "paid": bool(paid)})
        if signed and paid:
            _save_ownership(row, role)
        row["updated_at"] = _now()
        _save_all(rows)
        return _public(row)


_TAMM_STEPS = ("open", "choose", "pay")


def tamm_step(request_id: str, step: str, *, role: str = "company", owner: str | None = None) -> dict:
    """Sample TAMM path. Nothing is sent to TAMM."""
    if role not in ("company", "admin"):
        raise MulkiyaError("only the applicant can walk through TAMM")
    choice = str(step or "").strip().lower()
    if choice not in _TAMM_STEPS:
        raise MulkiyaError("unknown TAMM step")
    with locked():
        rows = _load_all()
        row = _find(rows, request_id)
        _check_owner(row, role, owner)
        if row.get("applicant") != "individual":
            raise MulkiyaError("only an individual finishes on TAMM")
        if row["status"] != "approved":
            raise MulkiyaError("the Director General has not approved this price")
        done = row.setdefault("tamm", {})
        index = _TAMM_STEPS.index(choice)
        if index and not done.get(_TAMM_STEPS[index - 1]):
            raise MulkiyaError("finish the previous TAMM step first")
        done[choice] = _now()
        _event(row, "tamm", role, {"step": choice, "stub": True})
        if choice == "pay":
            _save_ownership(row, role)
        row["updated_at"] = _now()
        _save_all(rows)
        return _public(row)


def ownership_counts() -> dict:
    with locked():
        rows = _live_rows()
        packs = read_json(EVALUATIONS_NAME, [])
    if not isinstance(packs, list):
        packs = []

    def n(items: list[dict], status: str) -> int:
        return sum(1 for row in items if row.get("status") == status)

    return {
        "submitted": n(rows, "submitted"),
        "in_review": n(packs, "in_review"),
        "needs_reeval": n(packs, "needs_reeval"),
        "rejected": n(packs, "rejected") + n(packs, "needs_reeval"),
        "approved": n(rows, "approved"),
        "awaiting_dg": n(packs, "awaiting_dg"),
        "draft_packs": n(packs, "draft"),
    }


def role_work(owner: str | None = None) -> dict[str, int]:
    """How many items wait for each role. The company count is the caller's own drafts."""
    with locked():
        rows = _live_rows()
        packs = read_json(EVALUATIONS_NAME, [])
    packs = packs if isinstance(packs, list) else []
    with_committee = [p for p in packs if p.get("status") == "in_review"]
    out = {
        "evaluator": sum(1 for p in packs if p.get("status") == "draft"),
        "dg": sum(1 for p in packs if p.get("status") == "awaiting_dg"),
        "company": sum(1 for r in rows if r.get("status") == "draft" and r.get("owner_id") == owner),
        "admin": sum(1 for r in rows if r.get("status") == "submitted" and r.get("applicant") != "individual"),
    }
    for rid in reviewer_ids(load_settings()):
        out[rid] = sum(1 for p in with_committee if rid not in (p.get("votes") or {}))
    return out


def list_feed() -> dict:
    with locked():
        adtr = read_json(ADTR_NAME, [])
        sms = read_json(SMS_NAME, [])
    if not isinstance(adtr, list):
        adtr = []
    if not isinstance(sms, list):
        sms = []
    return {"adtr": adtr, "sms": sms}
