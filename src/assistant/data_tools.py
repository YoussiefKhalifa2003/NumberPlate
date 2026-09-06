"""Read-only data tools. Facts only, never free-text answers."""

from __future__ import annotations

import json
from typing import Any

from ..clean import DATA_DIR
from ..predict import load_artifacts
from ..queries import QueryError, available_query, sold_query

SAMPLE_N = 10


def _sample_sold(view) -> list[dict[str, Any]]:
    rows = []
    for r in view.head(SAMPLE_N).itertuples():
        rows.append(
            {
                "plate_number": str(int(r.plate_number)),
                "plate_type": str(r.plate_type),
                "category_id": int(r.category_id),
                "sale_value": int(r.sale_value),
                "sale_date": str(r.sale_date.date()) if hasattr(r.sale_date, "date") else str(r.sale_date)[:10],
            }
        )
    return rows


def _sample_unsold(view) -> list[dict[str, Any]]:
    rows = []
    for r in view.head(SAMPLE_N).itertuples():
        rows.append(
            {
                "plate_number": str(int(r.plate_number)),
                "plate_type": str(r.plate_type),
                "category_id": int(r.category_id),
                "n_digits": int(r.n_digits),
            }
        )
    return rows


def count_unsold(
    *,
    plate_type: str = "private",
    digits: int | None = None,
    q: str | None = None,
    category_id: int | None = None,
) -> dict[str, Any]:
    _, _, inv = load_artifacts()
    view = available_query(
        inv,
        plate_type=plate_type,
        digits=digits,
        category_id=category_id,
        q=q or "",
    )
    return {"total": int(len(view)), "sample": _sample_unsold(view), "exact": True}


def count_sold(
    *,
    plate_type: str = "private",
    digits: int | None = None,
    q: str | None = None,
    auction: str | None = None,
    year: str | None = None,
    channel: str | None = None,
    pattern: str | None = None,
    sort: str | None = None,
    category_id: int | None = None,
) -> dict[str, Any]:
    _, sold, _ = load_artifacts()
    view = sold_query(
        sold,
        plate_type=plate_type,
        digits=digits,
        category_id=category_id,
        channel=channel or "",
        pattern=pattern or "",
        q=q or "",
        auction=auction or "",
        year=year or "",
        sort=sort or "date",
    )
    return {"total": int(len(view)), "sample": _sample_sold(view), "exact": True}


def meta() -> dict[str, Any]:
    path = DATA_DIR / "market.json"
    raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return {
        "date_min": raw.get("date_min"),
        "date_max": raw.get("date_max"),
        "n_sales": raw.get("n_sales"),
        "n_unsold": raw.get("n_unsold"),
    }


def market_summary(
    *,
    plate_type: str = "all",
    digits: int | None = None,
    pattern: str | None = None,
    year: int | None = None,
    channel: str | None = None,
    auction: int | None = None,
) -> dict[str, Any]:
    """One slice of the sold book as numbers. Same helper the Compare tab uses."""
    from ..dashboard import CompareError, slice_summary

    side: dict[str, Any] = {}
    if year is not None:
        side["year"] = int(year)
    if channel in ("live", "electronic"):
        side["channel"] = channel
    if auction is not None:
        if year is None:
            raise ValueError("an auction needs its year")
        side["auction"] = int(auction)
    try:
        s = slice_summary(plate_type or "all", digits, pattern, side)
    except CompareError as exc:
        raise ValueError(str(exc)) from exc
    return {
        "plate_type": plate_type or "all",
        "digits": digits,
        "pattern": pattern,
        "year": year,
        "channel": channel,
        "auction": auction,
        "label": s.get("label"),
        "n_sales": s.get("n_sales", 0),
        "total": s.get("total", 0),
        "median": s.get("median", 0),
        "mean": s.get("mean", 0),
        "p10": s.get("p10", 0),
        "p90": s.get("p90", 0),
        "n_auctions": s.get("n_auctions", 0),
        "date_first": s.get("date_first", ""),
        "date_last": s.get("date_last", ""),
        "top": s.get("top", []),
    }


def compare_summary(
    *,
    a: dict[str, Any],
    b: dict[str, Any],
    plate_type: str = "all",
    digits: int | None = None,
    pattern: str | None = None,
) -> dict[str, Any]:
    from ..dashboard import CompareError, compare

    try:
        c = compare(dict(a or {}), dict(b or {}), plate_type or "all", digits, pattern)
    except CompareError as exc:
        raise ValueError(str(exc)) from exc
    keep = ("label", "side", "n_sales", "total", "median", "mean", "n_auctions", "date_first", "date_last")
    return {
        "a": {k: c["a"].get(k) for k in keep},
        "b": {k: c["b"].get(k) for k in keep},
        "deltas": c.get("deltas", {}),
    }


def auction_catalog(*, plate_type: str = "all", year: int | None = None, limit: int = 5) -> dict[str, Any]:
    from ..dashboard import auction_catalog as _catalog

    rows = _catalog(plate_type or "all")
    if year is not None:
        rows = [r for r in rows if int(r.get("year") or 0) == int(year)]
    n = max(1, min(int(limit or 5), 40))
    by_lots = max(rows, key=lambda r: int(r.get("n") or 0)) if rows else None
    by_total = max(rows, key=lambda r: int(r.get("total") or 0)) if rows else None
    return {
        "n_auctions": len(rows),
        "auctions": rows[:n],
        "biggest_by_lots": by_lots,
        "biggest_by_total": by_total,
    }


def estimate(*, number: str, plate_type: str = "private", category_id: int | None = None, date: str | None = None) -> dict[str, Any]:
    from ..predict import predict_plate

    out = predict_plate(str(number), plate_type, category_id if category_id is not None else 17, target_date=date)
    as_of = out.get("as_of") if isinstance(out.get("as_of"), dict) else None
    return {
        "number": str(number),
        "plate_type": plate_type,
        "category_id": category_id,
        "low": out.get("low"),
        "mid": out.get("mid"),
        "high": out.get("high"),
        "status": out.get("status"),
        "as_of": {k: as_of.get(k) for k in ("date", "mid", "low", "high", "basis", "thin", "months_ahead")} if as_of else None,
        "signals": out.get("signals"),
    }


def prefs_echo(*, prefs: dict[str, Any] | None = None) -> dict[str, Any]:
    p = {k: v for k, v in (prefs or {}).items() if v not in (None, "", [], {}) and k not in ("auto", "saved_at")}
    return {"prefs": p, "empty": not p}


def run_data_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    clean = {k: v for k, v in args.items() if k != "name" and v is not None}
    try:
        if name == "data.count_unsold":
            return {"ok": True, "name": name, "result": count_unsold(**clean)}
        if name == "data.count_sold":
            return {"ok": True, "name": name, "result": count_sold(**clean)}
        if name == "data.meta":
            return {"ok": True, "name": name, "result": meta()}
        if name == "data.market_summary":
            return {"ok": True, "name": name, "result": market_summary(**clean)}
        if name == "data.compare_summary":
            return {"ok": True, "name": name, "result": compare_summary(**clean)}
        if name == "data.auction_catalog":
            return {"ok": True, "name": name, "result": auction_catalog(**clean)}
        if name == "data.estimate":
            return {"ok": True, "name": name, "result": estimate(**clean)}
        if name == "data.prefs_echo":
            return {"ok": True, "name": name, "result": prefs_echo(**clean)}
        return {"ok": False, "name": name, "error": "unknown data tool"}
    except (QueryError, TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "name": name, "error": str(exc)}
