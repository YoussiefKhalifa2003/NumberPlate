"""Chart-ready answers for Plate AI: trend over time, breakdown by a dimension, top sales.

Every function slices the premium sold book exactly the way Auction Dashboard does (same kind,
digits, category, channel, and pattern rules), so the chart in the answer and the page behind
"Show on page" always agree. Values are integers in dirhams or counts; labels are keys the
browser translates, never prose.
"""

from __future__ import annotations

import calendar

from datetime import date
from typing import Any

import pandas as pd

from ..dashboard import PATTERN_LABELS, _avg, _filter, _group_keys, _money, filter_sales
from ..predict import load_artifacts

METRICS = ("aed", "n", "avg")
BREAKDOWN_BY = ("pattern", "digits", "kind", "category", "channel", "month")


def _slice(
    plate_type: str = "all",
    digits: int | None = None,
    pattern: str | None = None,
    channel: str | None = None,
    category_id: int | None = None,
    year: int | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
) -> pd.DataFrame:
    _, sold, _ = load_artifacts()
    view = _filter(sold, plate_type or "all", digits, category_id)
    view = filter_sales(view, channel=channel, pattern=pattern)
    if year is not None:
        view = view[view["sale_date"].dt.year == int(year)]
    if min_price:
        view = view[view["sale_value"] > int(min_price)]  # "sold for over 1 million"
    if max_price:
        view = view[view["sale_value"] < int(max_price)]
    return view


def _value(group: pd.DataFrame, metric: str) -> int | None:
    if group.empty:
        return 0 if metric != "avg" else None
    if metric == "n":
        return int(len(group))
    if metric == "avg":
        return _avg(group["sale_value"])
    return _money(group["sale_value"].sum())


def _slice_echo(**kw: Any) -> dict[str, Any]:
    return {k: v for k, v in kw.items() if v not in (None, "", "all")}


def trend(
    *,
    plate_type: str = "all",
    digits: int | None = None,
    pattern: str | None = None,
    channel: str | None = None,
    category_id: int | None = None,
    year: int | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
    by: str = "month",
    metric: str = "aed",
    month: int | None = None,
) -> dict[str, Any]:
    """Sales over time. Months of one year, every month on file, or one point per year.

    `month` keeps one calendar month: that month in each year ("how did palindromes do in December"), or in the
    one year asked. A month that has not happened yet is never a point."""
    metric = metric if metric in METRICS else "aed"
    view = _slice(plate_type, digits, pattern, channel, category_id, year, min_price, max_price)
    if month:
        view = view[view["sale_date"].dt.month == int(month)]
    _, sold, _ = load_artifacts()
    data_end = pd.Timestamp(sold["sale_date"].max())
    points: list[dict[str, Any]] = []
    if month:
        ys = [int(year)] if year is not None else sorted({int(y) for y in sold["sale_date"].dt.year.unique()})
        ys = [y for y in ys if (y, int(month)) <= (int(data_end.year), int(data_end.month))]
        by = "year" if year is None else "month"
        for y in ys:
            g = view[view["sale_date"].dt.year == y]
            pt: dict[str, Any] = {"x": str(y) if year is None else f"{y}-{int(month):02d}", "year": y, "value": _value(g, metric), "n": int(len(g))}
            if year is not None:
                pt["month"] = int(month)
            points.append(pt)
        partial = bool(ys and ys[-1] == int(data_end.year) and int(month) == int(data_end.month) and data_end.day < 28)
    elif by == "year" and year is None:
        years = sorted({int(y) for y in sold["sale_date"].dt.year.unique()})
        for y in years:
            g = view[view["sale_date"].dt.year == y]
            points.append({"x": str(y), "year": y, "value": _value(g, metric), "n": int(len(g))})
        partial = data_end.month < 12
    else:
        by = "month"
        if year is not None:
            lo, hi = 1, 12
            if int(year) == int(data_end.year):
                hi = int(data_end.month)
            months = [date(int(year), m, 1) for m in range(lo, hi + 1)]
        else:
            start = pd.Timestamp(sold["sale_date"].min())
            months, y, m = [], int(start.year), int(start.month)
            while (y, m) <= (int(data_end.year), int(data_end.month)):
                months.append(date(y, m, 1))
                m += 1
                if m > 12:
                    y, m = y + 1, 1
        keyed = view.groupby([view["sale_date"].dt.year, view["sale_date"].dt.month])
        groups = {(int(k[0]), int(k[1])): g for k, g in keyed}
        for d in months:
            g = groups.get((d.year, d.month), view.iloc[0:0])
            points.append({"x": f"{d.year}-{d.month:02d}", "year": d.year, "month": d.month, "value": _value(g, metric), "n": int(len(g))})
        last = months[-1] if months else None
        partial = bool(last and last.year == data_end.year and last.month == data_end.month and data_end.day < 28)
    with_value = [p for p in points if p["value"] not in (None, 0)]
    best = max(with_value, key=lambda p: p["value"]) if with_value else None
    return {
        "by": by,
        "metric": metric,
        "points": points,
        "partial_last": partial,
        "n": int(len(view)),
        "total": _money(view["sale_value"].sum()) if len(view) else 0,
        "mean": _avg(view["sale_value"]) if len(view) else 0,
        "best": best,
        "slice": _slice_echo(plate_type=plate_type, digits=digits, pattern=pattern, channel=channel, category_id=category_id, year=year, min_price=min_price, max_price=max_price, month=month),
    }


def breakdown(
    *,
    by: str = "pattern",
    metric: str = "aed",
    plate_type: str = "all",
    digits: int | None = None,
    pattern: str | None = None,
    channel: str | None = None,
    category_id: int | None = None,
    year: int | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
    limit: int = 8,
    focus: list[str] | None = None,
    month: int | None = None,
) -> dict[str, Any]:
    """One bar per group, largest first, with a tail folded into 'other' past `limit`.

    Groups are the dashboard's own (its pattern buckets, digit lengths, kinds, categories,
    channels), so "Show on page" regroups the dashboard the same way. `month` keeps one
    calendar month, every year on file together ("which pattern sells in December").
    """
    by = by if by in BREAKDOWN_BY else "pattern"
    metric = metric if metric in METRICS else "aed"
    if by == "month":
        limit = 12  # every month shows; folding five of them into "Other" would make "Other" the best month
        month = None
    view = _slice(plate_type, digits, pattern, channel, category_id, year, min_price, max_price)
    if month:
        view = view[view["sale_date"].dt.month == int(month)]
    rows: list[dict[str, Any]] = []
    if len(view) and by == "month":
        # Calendar month across the years on file: "which month usually sells best".
        keys, labels = view["sale_date"].dt.month, {str(m): calendar.month_name[m] for m in range(1, 13)}
    elif len(view):
        keys, labels, _order = _group_keys(view, by)
    if len(view):
        total_money = float(view["sale_value"].sum()) or 1.0
        total_n = float(len(view)) or 1.0
        for key, g in view.groupby(keys):
            k = str(key)
            rows.append(
                {
                    "key": k,
                    "label": labels.get(k, k) if by != "pattern" else PATTERN_LABELS.get(k, k),
                    "value": _value(g, metric),
                    "n": int(len(g)),
                    "total": _money(g["sale_value"].sum()),
                    "mean": _avg(g["sale_value"]),
                    "share": float(round(100 * (float(g["sale_value"].sum()) / total_money if metric != "n" else len(g) / total_n), 1)),
                }
            )
        rows.sort(key=lambda r: -(r["value"] or 0))
        if len(rows) > limit:
            head, tail = rows[: limit - 1], rows[limit - 1 :]
            n_tail = sum(r["n"] for r in tail)
            tot_tail = sum(r["total"] for r in tail)
            other = {
                "key": "other_tail",
                "label": "Other",
                "n": n_tail,
                "total": tot_tail,
                "mean": int(round(tot_tail / n_tail)) if n_tail else 0,
                "share": float(round(sum(r["share"] for r in tail), 1)),
            }
            other["value"] = {"aed": tot_tail, "n": n_tail, "avg": other["mean"]}[metric]
            rows = head + [other]
    if focus:
        # the asked pair is never folded away into "Other"
        named = {r["key"] for r in rows}
        missing = [k for k in focus if k not in named]
        if missing and len(view):
            keys2, _labels2, _o = _group_keys(view, by) if by != "month" else (view["sale_date"].dt.month, {}, None)
            for k, g in view.groupby(keys2):
                if str(k) in missing:
                    rows.insert(-1, {
                        "key": str(k), "label": str(k), "value": _value(g, metric), "n": int(len(g)),
                        "total": _money(g["sale_value"].sum()), "mean": _avg(g["sale_value"]), "share": 0.0,
                    })
    return {
        "by": by,
        "metric": metric,
        "focus": list(focus or []),
        "rows": rows,
        "n": int(len(view)),
        "total": _money(view["sale_value"].sum()) if len(view) else 0,
        "slice": _slice_echo(plate_type=plate_type, digits=digits, pattern=pattern, channel=channel, category_id=category_id, year=year, min_price=min_price, max_price=max_price, month=month),
    }


def top_sales(
    *,
    n: int = 10,
    plate_type: str = "all",
    digits: int | None = None,
    pattern: str | None = None,
    channel: str | None = None,
    category_id: int | None = None,
    year: int | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
    order: str | None = None,
) -> dict[str, Any]:
    view = _slice(plate_type, digits, pattern, channel, category_id, year, min_price, max_price)
    n = max(3, min(int(n or 10), 25))
    low = order == "asc"
    top = view.sort_values(["sale_value", "sale_date"], ascending=[low, False]).head(n)
    rows = [
        {
            "plate": str(r.get("plate_display") or int(r["plate_number"])),
            "plate_type": str(r["plate_type"]),
            "category_id": int(r["category_id"]),
            "value": int(r["sale_value"]),
            "date": str(pd.Timestamp(r["sale_date"]).date()),
            "auction": str(r.get("auction_number") or ""),
        }
        for _, r in top.iterrows()
    ]
    return {
        "rows": rows,
        "order": "asc" if low else "desc",
        "n_total": int(len(view)),
        "slice": _slice_echo(plate_type=plate_type, digits=digits, pattern=pattern, channel=channel, category_id=category_id, year=year, min_price=min_price, max_price=max_price),
    }


def data_years() -> list[int]:
    """Every year with at least one sale on file, oldest first. Suggestions only offer these."""
    _, sold, _ = load_artifacts()
    return sorted({int(y) for y in sold["sale_date"].dt.year.dropna().unique()})


def data_end_month() -> tuple[int, int]:
    """The (year, month) of the latest sale on file: "show december" means the last December that has sales."""
    _, sold, _ = load_artifacts()
    end = pd.Timestamp(sold["sale_date"].max())
    return int(end.year), int(end.month)


def year_months(
    year: int,
    *,
    plate_type: str = "all",
    digits: int | None = None,
    pattern: str | None = None,
    channel: str | None = None,
    metric: str = "aed",
) -> list[int | None]:
    """Twelve monthly values for one year (None after the last month on file), for year-vs-year lines."""
    view = _slice(plate_type, digits, pattern, channel, None, year)
    _, sold, _ = load_artifacts()
    data_end = pd.Timestamp(sold["sale_date"].max())
    out: list[int | None] = []
    for m in range(1, 13):
        if int(year) > int(data_end.year) or (int(year) == int(data_end.year) and m > int(data_end.month)):
            out.append(None)
            continue
        g = view[view["sale_date"].dt.month == m]
        out.append(_value(g, metric))
    return out
