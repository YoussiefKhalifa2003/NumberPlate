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
    plate_type: str = "all",
    digits: int | None = None,
    q: str | None = None,
    category_id: int | None = None,
    pattern: str | None = None,
) -> dict[str, Any]:
    _, _, inv = load_artifacts()
    view = available_query(
        inv,
        plate_type=plate_type,
        digits=digits,
        category_id=category_id,
        pattern=pattern or "",
        q=q or "",
    )
    out = {"total": int(len(view)), "sample": _sample_unsold(view), "exact": True}
    if not len(view) and category_id is not None:
        # "0 in category 8" is true but unhelpful: say which categories do have stock.
        stock = inv if plate_type in (None, "", "all") else inv[inv["plate_type"] == plate_type]
        out["categories_on_file"] = sorted({int(c) for c in stock["category_id"].dropna().unique() if int(c) > 0})
    return out


def count_sold(
    *,
    plate_type: str = "all",
    digits: int | None = None,
    q: str | None = None,
    auction: str | None = None,
    year: str | None = None,
    channel: str | None = None,
    pattern: str | None = None,
    sort: str | None = None,
    category_id: int | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
    month: int | None = None,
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
    if min_price:
        view = view[view["sale_value"] > int(min_price)]
    if max_price:
        view = view[view["sale_value"] < int(max_price)]
    if month:
        view = view[view["sale_date"].dt.month == int(month)]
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
    out = {
        "a": {k: c["a"].get(k) for k in keep},
        "b": {k: c["b"].get(k) for k in keep},
        "deltas": c.get("deltas", {}),
    }
    keys = [{k for k, v in (s or {}).items() if v is not None} for s in (a, b)]
    same_channel = (a or {}).get("channel") == (b or {}).get("channel")
    only_years = all(k in ({"year"}, {"year", "channel"}) for k in keys) and same_channel
    if only_years:
        from .charts_data import year_months

        ch = (a or {}).get("channel")
        out["months"] = {
            "a": year_months(int(a["year"]), plate_type=plate_type or "all", digits=digits, pattern=pattern, channel=ch),
            "b": year_months(int(b["year"]), plate_type=plate_type or "all", digits=digits, pattern=pattern, channel=ch),
            "a_year": int(a["year"]),
            "b_year": int(b["year"]),
        }
    return out


def auction_catalog(*, plate_type: str = "all", year: int | None = None, limit: int = 5, ask: str | None = None) -> dict[str, Any]:
    from ..dashboard import auction_catalog as _catalog

    rows = _catalog(plate_type or "all")
    if year is not None:
        rows = [r for r in rows if int(r.get("year") or 0) == int(year)]
    n = max(1, min(int(limit or 5), 40))
    by_lots = max(rows, key=lambda r: int(r.get("n") or 0)) if rows else None
    by_total = max(rows, key=lambda r: int(r.get("total") or 0)) if rows else None
    # Many auctions run the same number of lots (13 of them had 555): say it is a tie, do not crown one.
    most = int(by_lots.get("n") or 0) if by_lots else 0
    tied = sorted((r for r in rows if int(r.get("n") or 0) == most), key=lambda r: str(r.get("date") or ""), reverse=True)
    if tied:
        by_lots = tied[0]
    return {
        "n_auctions": len(rows),
        "auctions": rows[:n],
        "biggest_by_lots": by_lots,
        "biggest_by_total": by_total,
        "lots_tied": len(tied),
        "top_by_total": sorted(rows, key=lambda r: int(r.get("total") or 0), reverse=True)[:n],
        "latest": max(rows, key=lambda r: str(r.get("date") or "")) if rows else None,
    }


_PULSE_CACHE: dict[tuple, dict[str, Any]] = {}


def market_pulse(*, plate_type: str = "all", digits: int | None = None) -> dict[str, Any]:
    """Patterns over the last 12 months of the sold book against the 12 months before.

    A pattern needs 8 sales on each side before a change is quoted, same bar as Trend.
    """
    import pandas as pd

    _, sold, _ = load_artifacts()
    key = (id(sold), len(sold), plate_type or "all", digits)
    if key in _PULSE_CACHE:
        return _PULSE_CACHE[key]
    view = sold
    if plate_type and plate_type != "all":
        view = view[view["plate_type"] == plate_type]
    if digits:
        view = view[view["n_digits"] == int(digits)]
    if view.empty:
        return {"n_now": 0, "patterns": [], "risers": [], "fallers": []}
    end = pd.Timestamp(view["sale_date"].max())
    start_now = end - pd.DateOffset(months=12)
    start_prev = end - pd.DateOffset(months=24)
    now = view[view["sale_date"] > start_now]
    prev = view[(view["sale_date"] > start_prev) & (view["sale_date"] <= start_now)]
    rows = []
    for fam, grp in now.groupby("pattern_family"):
        before = prev[prev["pattern_family"] == fam]
        n, n_b = int(len(grp)), int(len(before))
        mean = float(grp["sale_value"].mean())
        mean_b = float(before["sale_value"].mean()) if n_b else None
        change = None
        if n >= 8 and n_b >= 8 and mean_b:
            change = round((mean / mean_b - 1) * 100, 1)
        rows.append(
            {
                "pattern": str(fam),
                "n": n,
                "n_before": n_b,
                "mean": int(round(mean)),
                "mean_before": int(round(mean_b)) if mean_b else None,
                "total": int(grp["sale_value"].sum()),
                "change_pct": change,
            }
        )
    rows.sort(key=lambda r: -r["mean"])
    named = [r for r in rows if r["pattern"] != "other"]
    moving = [r for r in named if r["change_pct"] is not None]
    top = now.sort_values("sale_value", ascending=False).head(1)
    top_sale = None
    if len(top):
        r = top.iloc[0]
        top_sale = {
            "plate": str(r.get("plate_display") or int(r["plate_number"])),
            "plate_type": str(r["plate_type"]),
            "category_id": int(r["category_id"]),
            "value": int(r["sale_value"]),
            "date": str(pd.Timestamp(r["sale_date"]).date()),
        }
    mean_now = float(now["sale_value"].mean()) if len(now) else 0.0
    mean_prev = float(prev["sale_value"].mean()) if len(prev) else 0.0
    out = {
        "plate_type": plate_type or "all",
        "digits": digits,
        "window_end": str(end.date()),
        "window_start": str((start_now + pd.Timedelta(days=1)).date()),
        "n_now": int(len(now)),
        "n_before": int(len(prev)),
        "mean_now": int(round(mean_now)),
        "mean_before": int(round(mean_prev)) if mean_prev else None,
        "total_now": int(now["sale_value"].sum()),
        "change_pct": round((mean_now / mean_prev - 1) * 100, 1) if mean_prev and len(prev) >= 8 else None,
        "patterns": rows[:10],
        "most_sold": sorted(named, key=lambda r: -r["n"])[:3],
        "risers": sorted(moving, key=lambda r: -r["change_pct"])[:2],
        "fallers": sorted(moving, key=lambda r: r["change_pct"])[:2],
        "top_sale": top_sale,
    }
    _PULSE_CACHE.clear()
    _PULSE_CACHE[key] = out
    return out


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
        "your": your_price(out),
    }


def your_price(est: dict[str, Any]) -> dict[str, Any] | None:
    """Your price for an estimate: our model and the marketplace joined (src/price_sources.py), with each source's
    figure and share. None when it cannot be made; low / mid / high above stay our model's own figures."""
    try:
        from ..price_sources import for_plate

        kind = est["plate_type"]
        ps = for_plate(est["plate"], kind, est["category_id"] if kind == "private" else None, est=est)
    except Exception:  # noqa: BLE001 - the model's estimate stands on its own when the marketplace cannot answer
        return None
    if not ps.get("price"):
        return None
    keys = ("key", "state", "basis", "mid", "low", "high", "weight")
    return {
        **ps["price"],
        "used": ps["used"],
        "total": ps["total"],
        "agree": ps["agree"],
        "sources": [{k: s.get(k) for k in keys if k in s} for s in ps["sources"]],
    }


def prefs_echo(*, prefs: dict[str, Any] | None = None) -> dict[str, Any]:
    p = {k: v for k, v in (prefs or {}).items() if v not in (None, "", [], {}) and k not in ("auto", "saved_at")}
    return {"prefs": p, "empty": not p}


def run_data_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    clean = {k: v for k, v in args.items() if k != "name" and v is not None}
    out = _run(name, clean)
    if name != "data.prefs_echo":
        out["args"] = clean
    return out


def _run(name: str, clean: dict[str, Any]) -> dict[str, Any]:
    try:
        if name == "data.count_unsold":
            return {"ok": True, "name": name, "result": count_unsold(**clean)}
        if name == "data.count_sold":
            from . import charts_data

            res = count_sold(**clean)
            res["years"] = charts_data.data_years()  # follow-up chips only offer years that have sales
            return {"ok": True, "name": name, "result": res}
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
        if name == "data.market_pulse":
            return {"ok": True, "name": name, "result": market_pulse(**clean)}
        if name in ("data.trend", "data.breakdown", "data.top_sales"):
            from . import charts_data

            fn = {"data.trend": charts_data.trend, "data.breakdown": charts_data.breakdown, "data.top_sales": charts_data.top_sales}[name]
            res = fn(**clean)
            res["years"] = charts_data.data_years()  # follow-up chips only offer years that have sales
            return {"ok": True, "name": name, "result": res}
        if name == "data.prefs_echo":
            return {"ok": True, "name": name, "result": prefs_echo(**clean)}
        if name == "data.books":
            from .books_data import books

            return {"ok": True, "name": name, "result": books(**clean)}
        return {"ok": False, "name": name, "error": "unknown data tool"}
    except (QueryError, TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "name": name, "error": str(exc)}
