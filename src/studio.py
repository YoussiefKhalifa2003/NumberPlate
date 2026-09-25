"""Scratch-gallery aggregations for the Studio tab. Safe to delete with the tab."""

from __future__ import annotations

from calendar import month_abbr

import numpy as np
import pandas as pd

from .dashboard import (
    _channel,
    _digit_cliff,
    _display,
    _is_electronic,
    _kinds,
    _money,
    _pattern_lift,
    series,
)
from .predict import load_artifacts

KIND_ORDER = ["private", "classic", "motorcycle"]
KIND_LABELS = {"private": "Private", "classic": "Classic", "motorcycle": "Motorcycle"}
BUCKETS = [
    (0, 25_000, "Under 25k"),
    (25_000, 50_000, "25–50k"),
    (50_000, 100_000, "50–100k"),
    (100_000, 250_000, "100–250k"),
    (250_000, 500_000, "250–500k"),
    (500_000, 1_000_000, "500k–1m"),
    (1_000_000, 2_000_000, "1–2m"),
    (2_000_000, None, "2m and up"),
]


def _inv_live(inv: pd.DataFrame) -> pd.DataFrame:
    if inv.empty:
        return inv
    if "available_for_sale" in inv.columns:
        return inv[inv["available_for_sale"] == 1]
    return inv


def _group_rows(view: pd.DataFrame, key, labels: dict | None = None) -> list[dict]:
    rows = []
    for name, g in view.groupby(key):
        lab = str(name)
        if labels:
            lab = labels.get(name, labels.get(str(name), lab))
        rows.append(
            {
                "id": str(name),
                "label": lab,
                "n": int(len(g)),
                "total": _money(g["sale_value"].sum()),
                "median": _money(g["sale_value"].median()),
                "p10": _money(g["sale_value"].quantile(0.10)),
                "p90": _money(g["sale_value"].quantile(0.90)),
            }
        )
    rows.sort(key=lambda r: r["total"], reverse=True)
    return rows


def _categories(view: pd.DataFrame) -> list[dict]:
    private = view[view["plate_type"] == "private"]
    if private.empty:
        return []
    rows = []
    for (cid, title), g in private.groupby(["category_id", "category_title"]):
        rows.append(
            {
                "id": str(int(cid)),
                "label": "Golden Jubilee" if int(cid) == 50 else f"Cat {int(cid)}",
                "title": str(title),
                "n": int(len(g)),
                "total": _money(g["sale_value"].sum()),
                "median": _money(g["sale_value"].median()),
            }
        )
    rows.sort(key=lambda r: r["median"], reverse=True)
    return rows


def _buckets(view: pd.DataFrame) -> list[dict]:
    rows = []
    for lo, hi, label in BUCKETS:
        if hi is None:
            g = view[view["sale_value"] >= lo]
        else:
            g = view[(view["sale_value"] >= lo) & (view["sale_value"] < hi)]
        rows.append({"label": label, "n": int(len(g)), "total": _money(g["sale_value"].sum())})
    return rows


def _heatmap(view: pd.DataFrame) -> dict:
    if view.empty:
        return {"years": [], "months": list(range(1, 13)), "cells": []}
    years = sorted(int(y) for y in view["sale_date"].dt.year.unique())
    cells = []
    max_total = 1
    for y in years:
        for m in range(1, 13):
            g = view[(view["sale_date"].dt.year == y) & (view["sale_date"].dt.month == m)]
            total = _money(g["sale_value"].sum()) if len(g) else 0
            max_total = max(max_total, total)
            cells.append(
                {
                    "year": y,
                    "month": m,
                    "label": month_abbr[m],
                    "n": int(len(g)),
                    "total": total,
                    "median": _money(g["sale_value"].median()) if len(g) else 0,
                }
            )
    return {"years": years, "months": list(range(1, 13)), "max": max_total, "cells": cells}


def _concentration(view: pd.DataFrame) -> dict:
    if view.empty:
        return {"points": [], "top1": 0, "top10": 0, "top50": 0}
    ranked = view.sort_values("sale_value", ascending=False)["sale_value"].to_numpy(dtype=float)
    total = float(ranked.sum()) or 1.0
    n = len(ranked)
    cum = np.cumsum(ranked) / total

    def share(p: float) -> float:
        k = max(1, int(round(n * p)))
        return round(float(cum[min(k, n) - 1]) * 100, 1)

    points = [{"p": 0, "share": 0.0}]
    for i in range(5, 101, 5):
        k = max(1, int(round(n * i / 100.0)))
        points.append({"p": i, "share": round(float(cum[min(k, n) - 1]) * 100, 1)})
    return {
        "n": n,
        "top1": share(0.01),
        "top10": share(0.10),
        "top50": share(0.50),
        "points": points,
    }


def _year_kind(view: pd.DataFrame) -> dict:
    years = sorted(int(y) for y in view["sale_date"].dt.year.unique()) if not view.empty else []
    points = []
    for y in years:
        chunk = view[view["sale_date"].dt.year == y]
        inc_v = {}
        inc_n = {}
        for k in KIND_ORDER:
            g = chunk[chunk["plate_type"] == k]
            inc_v[k] = _money(g["sale_value"].sum()) if len(g) else 0
            inc_n[k] = int(len(g))
        points.append({"t": str(y), "label": str(y), "year": y, "inc_value": inc_v, "inc_n": inc_n})
    keys = [{"id": k, "label": KIND_LABELS[k], "n": int((view["plate_type"] == k).sum()), "total": 0} for k in KIND_ORDER]
    for k in keys:
        k["total"] = sum(p["inc_value"].get(k["id"], 0) for p in points)
    return {"grain": "year", "keys": keys, "points": points}


def _year_digits(view: pd.DataFrame) -> dict:
    years = sorted(int(y) for y in view["sale_date"].dt.year.unique()) if not view.empty else []
    order = [str(d) for d in range(1, 6)]
    points = []
    for y in years:
        chunk = view[view["sale_date"].dt.year == y]
        inc_v = {d: 0 for d in order}
        inc_n = {d: 0 for d in order}
        for d, g in chunk.groupby("n_digits"):
            inc_v[str(int(d))] = _money(g["sale_value"].sum())
            inc_n[str(int(d))] = int(len(g))
        points.append({"t": str(y), "label": str(y), "year": y, "inc_value": inc_v, "inc_n": inc_n})
    keys = [{"id": d, "label": f"{d} digit" if d == "1" else f"{d} digits", "n": 0, "total": 0} for d in order]
    for k in keys:
        k["total"] = sum(p["inc_value"].get(k["id"], 0) for p in points)
        k["n"] = sum(p["inc_n"].get(k["id"], 0) for p in points)
    return {"grain": "year", "keys": keys, "points": points}


def _year_channel(view: pd.DataFrame) -> dict:
    years = sorted(int(y) for y in view["sale_date"].dt.year.unique()) if not view.empty else []
    elec_mask = _is_electronic(view["auction_type"]) if "auction_type" in view.columns else pd.Series(False, index=view.index)
    points = []
    for y in years:
        chunk = view[view["sale_date"].dt.year == y]
        mask = elec_mask.loc[chunk.index]
        e = chunk[mask]
        live = chunk[~mask]
        points.append(
            {
                "t": str(y),
                "label": str(y),
                "year": y,
                "inc_value": {"live": _money(live["sale_value"].sum()) if len(live) else 0, "electronic": _money(e["sale_value"].sum()) if len(e) else 0},
                "inc_n": {"live": int(len(live)), "electronic": int(len(e))},
            }
        )
    keys = [
        {"id": "live", "label": "Live", "n": int((~elec_mask).sum()) if len(view) else 0, "total": 0},
        {"id": "electronic", "label": "Electronic", "n": int(elec_mask.sum()) if len(view) else 0, "total": 0},
    ]
    for k in keys:
        k["total"] = sum(p["inc_value"].get(k["id"], 0) for p in points)
    return {"grain": "year", "keys": keys, "points": points}


def _year_stats(view: pd.DataFrame) -> list[dict]:
    rows = []
    if view.empty:
        return rows
    for y, g in view.groupby(view["sale_date"].dt.year):
        rows.append(
            {
                "year": int(y),
                "n": int(len(g)),
                "total": _money(g["sale_value"].sum()),
                "median": _money(g["sale_value"].median()),
                "mean": _money(g["sale_value"].mean()),
                "p90": _money(g["sale_value"].quantile(0.90)),
                "max": _money(g["sale_value"].max()),
            }
        )
    rows.sort(key=lambda r: r["year"])
    return rows


def _slope_digits(view: pd.DataFrame) -> list[dict]:
    if view.empty:
        return []
    years = sorted(int(y) for y in view["sale_date"].dt.year.unique())
    if len(years) < 2:
        return []
    a, b = years[0], years[-1]
    left = view[view["sale_date"].dt.year == a]
    right = view[view["sale_date"].dt.year == b]
    rows = []
    for d in range(1, 6):
        lg = left[left["n_digits"] == d]
        rg = right[right["n_digits"] == d]
        if lg.empty or rg.empty:
            continue
        rows.append(
            {
                "label": f"{d} digit" if d == 1 else f"{d} digits",
                "left": _money(lg["sale_value"].median()),
                "right": _money(rg["sale_value"].median()),
                "left_year": a,
                "right_year": b,
                "n_left": int(len(lg)),
                "n_right": int(len(rg)),
            }
        )
    return rows


def _top_prices(view: pd.DataFrame) -> list[dict]:
    if view.empty:
        return []
    rows = []
    for r in view.sort_values("sale_value", ascending=False).head(10).itertuples():
        rows.append(
            {
                "label": str(int(r.plate_number)),
                "sub": f"{r.plate_type} · {pd.Timestamp(r.sale_date).date()}",
                "value": int(r.sale_value),
                "n": 1,
            }
        )
    return rows


def _first_digit(view: pd.DataFrame) -> list[dict]:
    if view.empty:
        return []
    disp = _display(view)
    d = disp.str[0]
    rows = []
    for digit in [str(i) for i in range(1, 10)]:
        g = view[d.eq(digit)]
        if g.empty:
            continue
        rows.append(
            {
                "label": digit,
                "n": int(len(g)),
                "median": _money(g["sale_value"].median()),
                "total": _money(g["sale_value"].sum()),
            }
        )
    return rows


def _zeros(view: pd.DataFrame) -> list[dict]:
    if view.empty or "trailing_zeros" not in view.columns:
        return []
    labels = {0: "No trailing zero", 1: "One zero", 2: "Two zeros", 3: "Three or more"}
    z = view["trailing_zeros"].clip(upper=3)
    rows = []
    for k, lab in labels.items():
        g = view[z == k]
        rows.append({"label": lab, "n": int(len(g)), "median": _money(g["sale_value"].median()) if len(g) else 0})
    return rows


def _weekday(view: pd.DataFrame) -> list[dict]:
    if view.empty:
        return []
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    rows = []
    for i, name in enumerate(names):
        g = view[view["sale_date"].dt.dayofweek == i]
        rows.append({"label": name, "n": int(len(g)), "total": _money(g["sale_value"].sum()) if len(g) else 0})
    return rows


def _scarcity(sold: pd.DataFrame, inv: pd.DataFrame) -> list[dict]:
    live = _inv_live(inv)
    rows = []
    for d in range(1, 6):
        s = sold[sold["n_digits"] == d]
        u = live[live["n_digits"] == d] if not live.empty else live
        rows.append(
            {
                "label": f"{d} digit" if d == 1 else f"{d} digits",
                "sold": int(len(s)),
                "unsold": int(len(u)),
                "median": _money(s["sale_value"].median()) if len(s) else 0,
            }
        )
    return rows


def _kind_year_medians(view: pd.DataFrame) -> list[dict]:
    years = sorted(int(y) for y in view["sale_date"].dt.year.unique()) if not view.empty else []
    rows = []
    for k in KIND_ORDER:
        series_pts = []
        chunk = view[view["plate_type"] == k]
        for y in years:
            g = chunk[chunk["sale_date"].dt.year == y]
            series_pts.append({"year": y, "n": int(len(g)), "median": _money(g["sale_value"].median()) if len(g) else 0})
        rows.append({"id": k, "label": KIND_LABELS[k], "points": series_pts})
    return rows


def _source(view: pd.DataFrame) -> list[dict]:
    if view.empty or "plate_source" not in view.columns:
        return []
    src = view["plate_source"].fillna("Unknown").astype(str)
    return _group_rows(view.assign(_s=src), "_s")


def _kind_ranges(view: pd.DataFrame) -> list[dict]:
    rows = []
    for k in KIND_ORDER:
        g = view[view["plate_type"] == k]
        if g.empty:
            continue
        rows.append(
            {
                "id": k,
                "label": KIND_LABELS[k],
                "n": int(len(g)),
                "p10": _money(g["sale_value"].quantile(0.10)),
                "median": _money(g["sale_value"].median()),
                "p90": _money(g["sale_value"].quantile(0.90)),
                "mean": _money(g["sale_value"].mean()),
            }
        )
    return rows


def _log_hist(view: pd.DataFrame) -> list[dict]:
    if view.empty:
        return []
    edges = [3_000, 10_000, 25_000, 50_000, 100_000, 250_000, 500_000, 1_000_000, 2_000_000, 5_000_000, 10_000_000, None]
    labels = ["3–10k", "10–25k", "25–50k", "50–100k", "100–250k", "250–500k", "500k–1m", "1–2m", "2–5m", "5–10m", "10m+"]
    rows = []
    for i, lab in enumerate(labels):
        lo = edges[i]
        hi = edges[i + 1]
        if hi is None:
            g = view[view["sale_value"] >= lo]
        else:
            g = view[(view["sale_value"] >= lo) & (view["sale_value"] < hi)]
        rows.append({"label": lab, "n": int(len(g)), "total": _money(g["sale_value"].sum()) if len(g) else 0})
    return rows


def _seasonal(view: pd.DataFrame) -> list[dict]:
    rows = []
    for m in range(1, 13):
        g = view[view["sale_date"].dt.month == m] if not view.empty else view
        rows.append(
            {
                "label": month_abbr[m],
                "n": int(len(g)),
                "total": _money(g["sale_value"].sum()) if len(g) else 0,
                "median": _money(g["sale_value"].median()) if len(g) else 0,
            }
        )
    return rows


def _million(view: pd.DataFrame) -> dict:
    if view.empty:
        return {"n": 0, "share_n": 0, "share_aed": 0, "years": []}
    hit = view[view["sale_value"] >= 1_000_000]
    total = float(view["sale_value"].sum()) or 1.0
    years = []
    for y, g in view.groupby(view["sale_date"].dt.year):
        h = g[g["sale_value"] >= 1_000_000]
        years.append(
            {
                "year": int(y),
                "n": int(len(h)),
                "share_n": round(100.0 * len(h) / max(len(g), 1), 1),
                "share_aed": round(100.0 * float(h["sale_value"].sum()) / max(float(g["sale_value"].sum()), 1), 1),
            }
        )
    years.sort(key=lambda r: r["year"])
    return {
        "n": int(len(hit)),
        "share_n": round(100.0 * len(hit) / len(view), 1),
        "share_aed": round(100.0 * float(hit["sale_value"].sum()) / total, 1),
        "median_hit": _money(hit["sale_value"].median()) if len(hit) else 0,
        "years": years,
    }


def _conc_year(view: pd.DataFrame) -> list[dict]:
    rows = []
    if view.empty:
        return rows
    for y, g in view.groupby(view["sale_date"].dt.year):
        c = _concentration(g)
        rows.append({"year": int(y), "label": str(int(y)), "top1": c["top1"], "top10": c["top10"], "top50": c["top50"]})
    rows.sort(key=lambda r: r["year"])
    return rows


def _matrix(view: pd.DataFrame) -> dict:
    cols = [str(d) for d in range(1, 6)]
    rows = [str(i) for i in range(1, 10)]
    if view.empty:
        return {"rows": rows, "cols": cols, "max": 1, "cells": []}
    disp = _display(view)
    first = disp.str[0]
    cells = []
    max_n = 1
    for r in rows:
        for c in cols:
            g = view[first.eq(r) & (view["n_digits"].astype(int) == int(c))]
            n = int(len(g))
            max_n = max(max_n, n)
            cells.append(
                {
                    "row": r,
                    "col": c,
                    "n": n,
                    "median": _money(g["sale_value"].median()) if n else 0,
                }
            )
    return {"rows": rows, "cols": cols, "max": max_n, "cells": cells, "row_title": "First digit", "col_title": "Length"}


def _channel_digits(view: pd.DataFrame) -> list[dict]:
    if view.empty or "auction_type" not in view.columns:
        return []
    elec = _is_electronic(view["auction_type"])
    rows = []
    for d in range(1, 6):
        chunk = view[view["n_digits"] == d]
        mask = elec.loc[chunk.index]
        live = chunk[~mask]
        online = chunk[mask]
        rows.append(
            {
                "label": f"{d} digit" if d == 1 else f"{d} digits",
                "live": _money(live["sale_value"].median()) if len(live) else 0,
                "electronic": _money(online["sale_value"].median()) if len(online) else 0,
                "n_live": int(len(live)),
                "n_electronic": int(len(online)),
            }
        )
    return rows


def _channel_rows(view: pd.DataFrame) -> list[dict]:
    if view.empty or "auction_type" not in view.columns:
        return []
    elec = view[_is_electronic(view["auction_type"])]
    live = view[~_is_electronic(view["auction_type"])]
    rows = []
    for key, g, lab in (("live", live, "Live"), ("electronic", elec, "Electronic")):
        if g.empty:
            continue
        rows.append(
            {
                "id": key,
                "label": lab,
                "n": int(len(g)),
                "total": _money(g["sale_value"].sum()),
                "median": _money(g["sale_value"].median()),
            }
        )
    return rows


def _flag(view: pd.DataFrame, col: str, yes: str, no: str) -> list[dict]:
    if view.empty or col not in view.columns:
        return []
    hit = view[view[col] == 1]
    rest = view[view[col] != 1]
    rows = []
    for lab, g in ((yes, hit), (no, rest)):
        if g.empty:
            continue
        rows.append(
            {
                "label": lab,
                "n": int(len(g)),
                "median": _money(g["sale_value"].median()),
                "total": _money(g["sale_value"].sum()),
            }
        )
    return rows


def _last_digit(view: pd.DataFrame) -> list[dict]:
    if view.empty:
        return []
    col = "last_digit" if "last_digit" in view.columns else None
    raw = view[col] if col else _display(view).str[-1]
    series = raw.astype(str).str.replace(r"\.0$", "", regex=True)
    rows = []
    for d in range(10):
        g = view[series.eq(str(d))]
        if g.empty:
            continue
        rows.append({"label": str(d), "n": int(len(g)), "median": _money(g["sale_value"].median())})
    return rows


def _count_feat(view: pd.DataFrame, col: str, labels: dict) -> list[dict]:
    if view.empty or col not in view.columns:
        return []
    rows = []
    for k, lab in labels.items():
        g = view[view[col] == k]
        if g.empty:
            continue
        rows.append({"label": lab, "n": int(len(g)), "median": _money(g["sale_value"].median())})
    return rows


def _golden(view: pd.DataFrame) -> list[dict]:
    private = view[view["plate_type"] == "private"] if not view.empty else view
    if private.empty or "category_id" not in private.columns:
        return []
    hit = private[private["category_id"] == 50]
    rest = private[private["category_id"] != 50]
    rows = []
    for lab, g in (("Golden Jubilee", hit), ("Other private", rest)):
        if g.empty:
            continue
        rows.append({"label": lab, "n": int(len(g)), "median": _money(g["sale_value"].median()), "total": _money(g["sale_value"].sum())})
    return rows


def _kind_shelf(sold: pd.DataFrame, inv: pd.DataFrame) -> list[dict]:
    live = _inv_live(inv)
    rows = []
    for k in KIND_ORDER:
        s = sold[sold["plate_type"] == k]
        u = live[live["plate_type"] == k] if not live.empty else live
        rows.append({"label": KIND_LABELS[k], "sold": int(len(s)), "unsold": int(len(u))})
    return rows


def _gini(view: pd.DataFrame) -> float:
    if view.empty:
        return 0.0
    x = np.sort(view["sale_value"].to_numpy(dtype=float))
    n = len(x)
    if n < 2 or x.sum() <= 0:
        return 0.0
    i = np.arange(1, n + 1)
    return round(float((2 * np.sum(i * x) / (n * x.sum())) - (n + 1) / n), 3)


def _digit_pie(view: pd.DataFrame) -> list[dict]:
    rows = []
    for d in range(1, 6):
        g = view[view["n_digits"] == d]
        if g.empty:
            continue
        rows.append(
            {
                "id": str(d),
                "label": f"{d} digit" if d == 1 else f"{d} digits",
                "n": int(len(g)),
                "total": _money(g["sale_value"].sum()),
                "median": _money(g["sale_value"].median()),
            }
        )
    return rows


def _kind_digits(view: pd.DataFrame) -> list[dict]:
    rows = []
    for k in KIND_ORDER:
        chunk = view[view["plate_type"] == k]
        rows.append({"id": k, "label": KIND_LABELS[k], "digits": _digit_cliff(chunk)})
    return rows


def studio() -> dict:
    _, sold, inv = load_artifacts()
    live = _inv_live(inv)
    kinds = _kinds(sold, None)
    years = _year_stats(sold)
    conc = _concentration(sold)
    return {
        "n_sales": int(len(sold)),
        "n_unsold": int(len(live)),
        "total": _money(sold["sale_value"].sum()) if len(sold) else 0,
        "median": _money(sold["sale_value"].median()) if len(sold) else 0,
        "mean": _money(sold["sale_value"].mean()) if len(sold) else 0,
        "p90": _money(sold["sale_value"].quantile(0.90)) if len(sold) else 0,
        "max": _money(sold["sale_value"].max()) if len(sold) else 0,
        "gini": _gini(sold),
        "date_min": str(sold["sale_date"].min().date()) if len(sold) else "",
        "date_max": str(sold["sale_date"].max().date()) if len(sold) else "",
        "n_auctions": int(sold["auction_number"].nunique()) if "auction_number" in sold.columns else 0,
        "kinds": kinds,
        "kinds_value": kinds,
        "kind_ranges": _kind_ranges(sold),
        "channel": _channel(sold),
        "channel_rows": _channel_rows(sold),
        "digits": _digit_cliff(sold),
        "digit_pie": _digit_pie(sold),
        "digit_volume": [
            {"label": f"{d['n_digits']} digit" if d["n_digits"] == 1 else f"{d['n_digits']} digits", "n": d["n"], "value": d["n"]}
            for d in _digit_cliff(sold)
        ],
        "kind_digits": _kind_digits(sold),
        "patterns": _pattern_lift(sold),
        "categories": _categories(sold),
        "buckets": _buckets(sold),
        "log_hist": _log_hist(sold),
        "heatmap": _heatmap(sold),
        "years": years,
        "concentration": conc,
        "conc_year": _conc_year(sold),
        "top": _top_prices(sold),
        "first_digit": _first_digit(sold),
        "last_digit": _last_digit(sold),
        "zeros": _zeros(sold),
        "weekday": _weekday(sold),
        "seasonal": _seasonal(sold),
        "scarcity": _scarcity(sold, inv),
        "kind_shelf": _kind_shelf(sold, inv),
        "slope": _slope_digits(sold),
        "source": _source(sold),
        "year_kind": _year_kind(sold),
        "year_digits": _year_digits(sold),
        "year_channel": _year_channel(sold),
        "kind_years": _kind_year_medians(sold),
        "monthly": series("all", None, "all", None, "digits"),
        "monthly_kind": series("all", None, "all", None, "kind"),
        "million": _million(sold),
        "matrix": _matrix(sold),
        "channel_digits": _channel_digits(sold),
        "palindrome": _flag(sold, "is_palindrome", "Palindrome (XYX)", "Not a palindrome"),
        "repdigit": _flag(sold, "is_repdigit", "All same digits (XXX)", "Mixed digits"),
        "lucky_786": _flag(sold, "is_786", "786", "Not 786"),
        "year_plate": _flag(sold, "is_year", "Looks like a year (20XX)", "Not a year"),
        "unique_count": _count_feat(
            sold,
            "unique_digits",
            {1: "1 unique digit", 2: "2 unique", 3: "3 unique", 4: "4 unique", 5: "5 unique"},
        ),
        "max_run": _count_feat(
            sold,
            "max_run",
            {1: "No run", 2: "Run of 2", 3: "Run of 3", 4: "Run of 4", 5: "Run of 5"},
        ),
        "golden": _golden(sold),
        "unique_plates": True,
    }
