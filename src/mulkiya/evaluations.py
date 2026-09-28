"""Bulk pattern evaluation packs. Committee and DG vote once on the whole list."""

from __future__ import annotations

import uuid
from copy import deepcopy
from datetime import datetime, timezone

from .books import titled_matching
from .patterns import PATTERNS
from .pricing import QuoteError, quote_price
from .settings import allowed_categories, load_settings, reviewer_ids, reviewer_label
from .store import ADTR_NAME, EVALUATIONS_NAME, SMS_NAME, locked, read_json, write_json


class EvaluationError(ValueError):
    pass


STATUSES = ("draft", "in_review", "awaiting_dg", "approved", "needs_reeval")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _new_id() -> str:
    return "ev-" + uuid.uuid4().hex[:10]


def _load_all() -> list[dict]:
    rows = read_json(EVALUATIONS_NAME, [])
    return rows if isinstance(rows, list) else []


def _save_all(rows: list[dict]) -> None:
    write_json(EVALUATIONS_NAME, rows)


def _find(rows: list[dict], evaluation_id: str) -> dict:
    for row in rows:
        if row.get("id") == evaluation_id:
            return row
    raise EvaluationError("evaluation not found")


def _event(row: dict, kind: str, role: str, detail: dict | None = None) -> None:
    row.setdefault("events", []).append(
        {"at": _now(), "kind": kind, "role": role, "detail": detail or {}}
    )


def _append_feed(name: str, record: dict) -> None:
    rows = read_json(name, [])
    if not isinstance(rows, list):
        rows = []
    rows.append(record)
    write_json(name, rows)


def _as_bool(raw) -> bool:
    if isinstance(raw, bool):
        return raw
    text = str(raw or "").strip().lower()
    return text in ("1", "true", "yes", "y", "on")


def _inputs(body: dict, cfg: dict) -> dict:
    cats = allowed_categories(cfg)
    pat = str(body.get("pattern") or "").strip()
    if pat not in PATTERNS:
        raise EvaluationError("unknown pattern")
    try:
        lo = int(body.get("category_from"))
        hi = int(body.get("category_to"))
    except (TypeError, ValueError) as exc:
        raise EvaluationError("category from and to are required") from exc
    if lo > hi:
        lo, hi = hi, lo
    if lo not in cats or hi not in cats:
        raise EvaluationError("this category is not in the ownership service")
    year_options = [int(n) for n in (cfg.get("year_options") or [])]
    percent_options = [int(n) for n in (cfg.get("percent_options") or [])]
    try:
        years = int(body.get("years") if body.get("years") is not None else cfg["default_years"])
        pct = int(body.get("multiplier_pct") if body.get("multiplier_pct") is not None else cfg["multiplier_pct"])
    except (TypeError, ValueError) as exc:
        raise EvaluationError("years and percentage are required") from exc
    if year_options and years not in year_options:
        raise EvaluationError("years are not in the admin list")
    if percent_options and pct not in percent_options:
        raise EvaluationError("percentage is not in the admin list")
    window = [c for c in cats if lo <= c <= hi]
    if not window:
        raise EvaluationError("this category is not in the ownership service")
    return {
        "pattern": pat,
        "category_from": lo,
        "category_to": hi,
        "years": years,
        "multiplier_pct": pct,
        "across_categories": _as_bool(body.get("across_categories")),
        "as_of": body.get("as_of"),
        "window": window,
    }


def _totals(lines: list[dict], pct: int) -> dict:
    priced = [ln for ln in lines if not ln.get("empty") and ln.get("ownership_price") is not None]
    return {
        "n_plates": len(lines),
        "n_priced": len(priced),
        "n_empty": len(lines) - len(priced),
        "sum_evaluation": sum(int(ln.get("evaluation_price") or 0) for ln in priced),
        "multiplier_pct": int(pct),
        "sum_ownership": sum(int(ln.get("ownership_price") or 0) for ln in priced),
    }


def _build_lines(inp: dict, cfg: dict) -> list[dict]:
    plates = titled_matching(
        pattern=inp["pattern"],
        category_from=inp["category_from"],
        category_to=inp["category_to"],
        allowed=inp["window"],
    )
    pooled = inp["window"] if inp["across_categories"] else None
    lines = []
    for hit in plates:
        try:
            q = quote_price(
                plate=hit["plate"],
                category_id=int(hit["category_id"]),
                pattern=inp["pattern"],
                years=inp["years"],
                multiplier_pct=inp["multiplier_pct"],
                as_of=inp.get("as_of"),
                settings=cfg,
                categories=pooled,
                include_rows=False,
            )
        except QuoteError as exc:
            raise EvaluationError(str(exc)) from exc
        empty = bool(q.get("empty") or q.get("price") is None)
        lines.append(
            {
                "plate": hit["plate"],
                "plate_type": hit.get("plate_type") or "private",
                "category_id": int(hit["category_id"]),
                "n_digits": int(hit.get("n_digits") or len(str(hit["plate"]))),
                "digit_class": hit.get("digit_class") or "",
                "evaluation_price": None if empty else int(q["average"]),
                "ownership_price": None if empty else int(q["price"]),
                "n_sales": int(q.get("n") or 0),
                "empty": empty,
            }
        )
    return lines


def _apply_inputs(row: dict, inp: dict, cfg: dict) -> None:
    lines = _build_lines(inp, cfg)
    row["pattern"] = inp["pattern"]
    row["category_from"] = inp["category_from"]
    row["category_to"] = inp["category_to"]
    row["years"] = inp["years"]
    row["multiplier_pct"] = inp["multiplier_pct"]
    row["across_categories"] = inp["across_categories"]
    row["as_of"] = inp.get("as_of")
    row["lines"] = lines
    row["totals"] = _totals(lines, inp["multiplier_pct"])


def create_evaluation(body: dict, *, role: str = "evaluator") -> dict:
    if role != "evaluator":
        raise EvaluationError("only the evaluator can open an evaluation")
    cfg = load_settings()
    inp = _inputs(body, cfg)
    now = _now()
    row = {
        "id": _new_id(),
        "status": "draft",
        "created_at": now,
        "updated_at": now,
        "votes": {},
        "dg": None,
        "rejection": None,
        "previous_totals": None,
        "events": [],
    }
    _apply_inputs(row, inp, cfg)
    _event(
        row,
        "created",
        role,
        {"pattern": row["pattern"], "n": row["totals"]["n_plates"]},
    )
    with locked():
        rows = _load_all()
        rows.append(row)
        _save_all(rows)
    return deepcopy(row)


def update_evaluation(evaluation_id: str, body: dict, *, role: str = "evaluator") -> dict:
    if role != "evaluator":
        raise EvaluationError("only the evaluator can change an evaluation")
    cfg = load_settings()
    inp = _inputs(body, cfg)
    with locked():
        rows = _load_all()
        row = _find(rows, evaluation_id)
        if row["status"] not in ("draft", "needs_reeval"):
            raise EvaluationError("this evaluation is locked")
        if row["status"] == "needs_reeval" and row.get("totals"):
            row["previous_totals"] = deepcopy(row["totals"])
        _apply_inputs(row, inp, cfg)
        row["votes"] = {}
        row["dg"] = None
        row["updated_at"] = _now()
        _event(row, "updated", role, {"n": row["totals"]["n_plates"]})
        _save_all(rows)
        return deepcopy(row)


def get_evaluation(evaluation_id: str) -> dict:
    with locked():
        return deepcopy(_find(_load_all(), evaluation_id))


def delete_evaluation(evaluation_id: str, *, role: str = "evaluator") -> dict:
    """Drop a draft or a ready pack so the catalog and queue can start over."""
    if role not in ("evaluator", "admin"):
        raise EvaluationError("only an evaluator can delete a pack")
    with locked():
        rows = _load_all()
        row = _find(rows, evaluation_id)
        kept = [item for item in rows if item.get("id") != row["id"]]
        _save_all(kept)
    return {"ok": True, "id": evaluation_id}


def list_evaluations(role: str) -> list[dict]:
    cfg = load_settings()
    revs = set(reviewer_ids(cfg))
    with locked():
        rows = _load_all()
    if role == "evaluator":
        visible = list(rows)
    elif role == "committee" or role in revs:
        visible = [r for r in rows if r.get("status") in ("in_review", "awaiting_dg", "approved", "needs_reeval")]
    elif role == "dg":
        visible = [r for r in rows if r.get("status") in ("awaiting_dg", "approved", "needs_reeval")]
    elif role == "admin":
        visible = [r for r in rows if r.get("status") == "approved"]
    else:
        visible = [r for r in rows if r.get("status") == "approved"]
    visible.sort(key=lambda r: r.get("updated_at") or "", reverse=True)
    return [deepcopy(r) for r in visible]


def submit_evaluation(evaluation_id: str, *, role: str = "evaluator") -> dict:
    if role != "evaluator":
        raise EvaluationError("only the evaluator can submit an evaluation")
    with locked():
        rows = _load_all()
        row = _find(rows, evaluation_id)
        if row["status"] not in ("draft", "needs_reeval"):
            raise EvaluationError("only a draft can be submitted")
        totals = row.get("totals") or {}
        if int(totals.get("n_plates") or 0) < 1:
            raise EvaluationError("no titled plates match this pattern")
        if int(totals.get("n_priced") or 0) < 1:
            raise EvaluationError("no sample sales in that window, so there is no price")
        row["votes"] = {}
        row["dg"] = None
        row["status"] = "in_review"
        row["updated_at"] = _now()
        _event(row, "submitted", role, {"n": totals.get("n_priced")})
        _save_all(rows)
        return deepcopy(row)


def vote_evaluation(evaluation_id: str, *, role: str, decision: str, remark: str) -> dict:
    cfg = load_settings()
    ids = reviewer_ids(cfg)
    choice = str(decision or "").strip().lower()
    if choice not in ("accept", "reject"):
        raise EvaluationError("vote must be accept or reject")
    note = str(remark or "").strip()
    if not note:
        raise EvaluationError("a remark is required")
    with locked():
        rows = _load_all()
        row = _find(rows, evaluation_id)
        if row["status"] != "in_review":
            raise EvaluationError("this evaluation is not with the committee")
        votes = row.setdefault("votes", {})
        seat = role
        if role == "committee":
            seat = next((r for r in ids if r not in votes), None)
            if not seat:
                raise EvaluationError("the committee has already voted")
        elif role not in ids:
            raise EvaluationError("only the committee can vote")
        elif seat in votes:
            raise EvaluationError("this reviewer already voted")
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
        return deepcopy(row)


def decide_evaluation(evaluation_id: str, *, role: str, decision: str, remark: str) -> dict:
    if role != "dg":
        raise EvaluationError("only the Director General can decide")
    choice = str(decision or "").strip().lower()
    if choice not in ("accept", "reject"):
        raise EvaluationError("decision must be accept or reject")
    note = str(remark or "").strip()
    if not note:
        raise EvaluationError("a remark is required")
    with locked():
        rows = _load_all()
        row = _find(rows, evaluation_id)
        if row["status"] != "awaiting_dg":
            raise EvaluationError("the committee has not finished")
        row["dg"] = {"decision": choice, "remark": note, "at": _now()}
        totals = row.get("totals") or {}
        if choice == "accept":
            row["status"] = "approved"
            row["rejection"] = None
            price = int(totals.get("sum_ownership") or 0)
            adtr = {
                "at": _now(),
                "kind": "evaluation",
                "evaluation_id": row["id"],
                "pattern": row["pattern"],
                "n": int(totals.get("n_priced") or 0),
                "price": price,
                "years": row.get("years"),
                "multiplier_pct": row.get("multiplier_pct"),
                "source": "poc_stub",
            }
            sms = {
                "at": _now(),
                "evaluation_id": row["id"],
                "pattern": row["pattern"],
                "n": int(totals.get("n_priced") or 0),
                "price": price,
                "message": (
                    f"Pattern {row['pattern']} evaluation approved for {int(totals.get('n_priced') or 0)} plates "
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
            row["status"] = "needs_reeval"
            row["rejection"] = {"flag": True, "remark": note, "at": _now()}
            row["previous_totals"] = deepcopy(totals)
            _event(row, "rejected", role, {"remark": note})
        row["updated_at"] = _now()
        _save_all(rows)
        return deepcopy(row)


def find_approved_line(evaluation_id: str, plate: str, category_id: int) -> tuple[dict, dict]:
    with locked():
        row = _find(_load_all(), evaluation_id)
    if row.get("status") != "approved":
        raise EvaluationError("this evaluation is not approved")
    want = str(plate or "").strip()
    try:
        cid = int(category_id)
    except (TypeError, ValueError) as exc:
        raise EvaluationError("category is required") from exc
    for line in row.get("lines") or []:
        if str(line.get("plate")) == want and int(line.get("category_id")) == cid:
            if line.get("empty") or line.get("ownership_price") is None:
                raise EvaluationError("this plate has no ownership price")
            return deepcopy(row), deepcopy(line)
    raise EvaluationError("this plate is not on an approved evaluation")


def list_catalog(q: str | None = None, *, limit: int = 12) -> list[dict]:
    with locked():
        rows = _load_all()
    packs = [(i, row) for i, row in enumerate(rows) if row.get("status") == "approved"]
    packs.sort(key=lambda item: (item[1].get("updated_at") or "", item[0]), reverse=True)
    out = []
    seen: set[tuple[str, int]] = set()
    for _i, row in packs:
        for line in row.get("lines") or []:
            if line.get("empty") or line.get("ownership_price") is None:
                continue
            try:
                cid = int(line["category_id"])
            except (TypeError, ValueError):
                continue
            key = (str(line["plate"]), cid)
            if key in seen:
                continue
            seen.add(key)
            out.append(
                {
                    "evaluation_id": row["id"],
                    "pattern": row["pattern"],
                    "years": row["years"],
                    "multiplier_pct": row["multiplier_pct"],
                    "across_categories": row.get("across_categories"),
                    "plate": line["plate"],
                    "plate_type": line.get("plate_type") or "private",
                    "category_id": cid,
                    "n_digits": line.get("n_digits"),
                    "evaluation_price": line["evaluation_price"],
                    "ownership_price": line["ownership_price"],
                    "n_sales": line.get("n_sales") or 0,
                }
            )
    digits = "".join(ch for ch in str(q or "") if ch.isdigit())
    if len(digits) < 3:
        return []
    exact = [row for row in out if str(row["plate"]) == digits]
    if exact:
        exact.sort(key=lambda r: (int(r["category_id"]), str(r["plate"])))
        return exact
    cap = max(1, int(limit))
    prefix = [row for row in out if str(row["plate"]).startswith(digits)]
    prefix.sort(key=lambda r: (int(r["category_id"]), str(r["plate"])))
    return prefix[:cap]
