"""Aggregate premium auction sales for the Market tab."""

from __future__ import annotations

import json
from calendar import month_abbr, monthrange
from datetime import date

import numpy as np
import pandas as pd

from .clean import DATA_DIR
from .predict import load_artifacts, _auction_label, _safe_auction_no, _safe_str


def _money(v) -> int:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return 0
    return int(round(float(v)))


def _avg(s: pd.Series) -> int:
    """Mean of sale values: sum divided by count. Empty is 0."""
    if s is None or len(s) == 0:
        return 0
    return _money(s.mean())


def _filter(sold: pd.DataFrame, plate_type: str, digits: int | None, category_id: int | None = None) -> pd.DataFrame:
    view = sold
    if plate_type and plate_type != "all":
        view = view[view["plate_type"] == plate_type]
    if digits:
        view = view[view["n_digits"] == int(digits)]
    if category_id is not None:
        view = view[view["category_id"] == int(category_id)]
    return view.copy()


def _price_band(view: pd.DataFrame, price_min: int | None = None, price_max: int | None = None) -> pd.DataFrame:
    """Keep sales inside the price filter. Same rule as the KPI cards."""
    if view is None or view.empty:
        return view
    if price_min is not None:
        view = view[view["sale_value"] >= int(price_min)]
    if price_max is not None:
        view = view[view["sale_value"] <= int(price_max)]
    return view


def _is_electronic(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip().eq("Electronic Auction")


def _xxyy_4(s: pd.Series) -> pd.Series:
    """True 4-digit pairs: XXYY like 1122. XYXY is alternating; XYYX is a palindrome."""
    p = s.astype(str)
    n4 = p.str.len().eq(4)
    a, b, c, d = p.str[0], p.str[1], p.str[2], p.str[3]
    return n4 & a.eq(b) & c.eq(d) & a.ne(c)


def _xyxy_4(s: pd.Series) -> pd.Series:
    """True 4-digit alternating pairs: XYXY like 1212. XXYY is paired; XYYX is a palindrome."""
    p = s.astype(str)
    n4 = p.str.len().eq(4)
    a, b, c, d = p.str[0], p.str[1], p.str[2], p.str[3]
    return n4 & a.eq(c) & b.eq(d) & a.ne(b)


def _display(df: pd.DataFrame) -> pd.Series:
    if "plate_display" in df.columns:
        return df["plate_display"].astype(str)
    return df["plate_number"].astype(int).astype(str)


def _combo_mask(disp: pd.Series) -> pd.Series:
    from src.mulkiya.words import COMBOS

    plates = {plate for plate, _, _ in COMBOS}
    return disp.astype(str).str.strip().isin(plates)


MIN_N = 25
FILTER_PATTERNS = (
    "repdigit",
    "palindrome",
    "round",
    "paired",
    "alternating",
    "sequence",
    "year",
    "run",
    "combination",
    "other",
)


def _examples(disp: pd.Series, mask: pd.Series, want: int = 3, prefer_sig: tuple[str, ...] | None = None) -> list[str]:
    """Real plates that match the pattern, one per digit length so the
    examples show the shape rather than three near-identical numbers."""
    hit = disp[mask]
    if hit.empty:
        return []
    frame = pd.DataFrame({"p": hit.astype(str)})
    frame["len"] = frame["p"].str.len()
    frame["val"] = pd.to_numeric(frame["p"], errors="coerce")
    frame = frame.dropna(subset=["val"])
    if frame.empty:
        return []
    sort_cols = ["val"]
    if prefer_sig:
        from src.features import pattern_signature

        rank = {sig: i for i, sig in enumerate(prefer_sig)}
        frame["pref"] = frame["p"].map(lambda p: rank.get(pattern_signature(str(p)), len(rank)))
        sort_cols = ["pref", "val"]
    # Prefer the lengths this pattern actually shows up in most often.
    common = frame["len"].value_counts().index.tolist()[:want]
    picks = []
    for ln in sorted(common):
        chunk = frame[frame["len"] == ln].sort_values(sort_cols)
        picks.append(str(chunk.iloc[0]["p"]))
    if len(picks) < want:
        used = set(picks)
        extra = frame.sort_values(sort_cols)["p"].tolist()
        for p in extra:
            if p not in used:
                picks.append(p)
                used.add(p)
            if len(picks) >= want:
                break
    if prefer_sig:
        from src.features import pattern_signature

        rank = {sig: i for i, sig in enumerate(prefer_sig)}
        picks.sort(key=lambda p: (len(p), rank.get(pattern_signature(str(p)), len(rank)), int(p) if str(p).isdigit() else str(p)))
    else:
        picks.sort(key=lambda p: (len(p), str(p)))
    return picks[:want]


def _pattern_lift(view: pd.DataFrame) -> list[dict]:
    if view.empty:
        return []
    disp = _display(view)
    masks = {
        "combination": ("Meaningful numbers", _combo_mask(disp)),
        "repdigit": ("All same digits (XXX)", view["is_repdigit"] == 1),
        "palindrome": ("Palindrome (XYYX)", (view["is_palindrome"] == 1) & (view["is_repdigit"] == 0)),
        "round": ("Round (X000)", view["trailing_zeros"] >= 3),
        "paired": ("Paired (XXYY)", _xxyy_4(disp)),
        "alternating": ("Alternating (XYXY)", _xyxy_4(disp)),
    }
    rows = []
    for pid, (label, mask) in masks.items():
        g = view[mask]
        if g.empty:
            continue
        lifts = []
        for n_digits, chunk in g.groupby("n_digits"):
            base = view[(view["n_digits"] == n_digits) & ~mask]
            if base.empty:
                continue
            patterned = _avg(chunk["sale_value"])
            baseline = _avg(base["sale_value"])
            lifts.append(
                {
                    "n_digits": int(n_digits),
                    "n": int(len(chunk)),
                    "mean": patterned,
                    "median": patterned,
                    "baseline": baseline,
                    "lift": patterned - baseline,
                }
            )
        if not lifts:
            continue
        n = sum(x["n"] for x in lifts)
        if n < MIN_N:
            continue
        prefer = None
        if pid == "paired":
            prefer = ("XXYY",)
        elif pid == "alternating":
            prefer = ("XYXY",)
        wlift = int(round(sum(x["lift"] * x["n"] for x in lifts) / n))
        wavg = int(round(sum(x["mean"] * x["n"] for x in lifts) / n))
        rows.append(
            {
                "id": pid,
                "label": label,
                "examples": _examples(disp, mask, prefer_sig=prefer),
                "n": n,
                "mean": wavg,
                "median": wavg,
                "lift": wlift,
                "by_digits": lifts,
            }
        )
    rows.sort(key=lambda r: r["lift"], reverse=True)
    return rows


def _digit_cliff(view: pd.DataFrame) -> list[dict]:
    if view.empty:
        return []
    out = []
    for n_digits, g in view.groupby("n_digits"):
        out.append(
            {
                "n_digits": int(n_digits),
                "n": int(len(g)),
                "mean": _avg(g["sale_value"]),
                "median": _money(g["sale_value"].median()),
                "low": _money(g["sale_value"].min()),
                "high": _money(g["sale_value"].max()),
                "p10": _money(g["sale_value"].quantile(0.10)),
                "p90": _money(g["sale_value"].quantile(0.90)),
                "total": _money(g["sale_value"].sum()),
            }
        )
    out.sort(key=lambda r: r["n_digits"])
    return out


def _kinds(sold: pd.DataFrame, digits: int | None) -> list[dict]:
    """Mix of private / classic / motorcycle. Ignores the kind filter so the
    pie still compares the three even when the rest of the tab is narrowed."""
    view = sold
    if digits:
        view = view[view["n_digits"] == int(digits)]
    labels = {"private": "Private", "classic": "Classic", "motorcycle": "Motorcycle"}
    rows = []
    for key in ("private", "classic", "motorcycle"):
        g = view[view["plate_type"] == key]
        if g.empty:
            continue
        rows.append(
            {
                "id": key,
                "label": labels[key],
                "n": int(len(g)),
                "total": _money(g["sale_value"].sum()),
                "mean": _avg(g["sale_value"]),
                "median": _money(g["sale_value"].median()),
            }
        )
    return rows


def _channel(view: pd.DataFrame) -> dict:
    if view.empty or "auction_type" not in view.columns:
        return {
            "electronic": {"n": 0, "mean": 0, "median": 0},
            "live": {"n": 0, "mean": 0, "median": 0},
        }
    elec = view[_is_electronic(view["auction_type"])]
    live = view[~_is_electronic(view["auction_type"])]
    return {
        "electronic": {
            "n": int(len(elec)),
            "mean": _avg(elec["sale_value"]) if len(elec) else 0,
            "median": _money(elec["sale_value"].median()) if len(elec) else 0,
        },
        "live": {
            "n": int(len(live)),
            "mean": _avg(live["sale_value"]) if len(live) else 0,
            "median": _money(live["sale_value"].median()) if len(live) else 0,
        },
    }


def _n_auctions(view: pd.DataFrame) -> int:
    if view.empty or "auction_number" not in view.columns:
        return 0
    years = view["sale_date"].dt.year.astype(int)
    auc = view["auction_number"].fillna(0)
    return int(pd.Series(list(zip(years.tolist(), auc.tolist()))).nunique())


def _pct_change(now: float, then: float) -> float | None:
    if then is None or then == 0:
        return None
    return round(100.0 * (float(now) - float(then)) / float(then), 1)


def _yoy(view: pd.DataFrame) -> dict | None:
    """Same months this year vs last year in the file. Not a forecast."""
    if view is None or view.empty:
        return None
    years = sorted(int(y) for y in view["sale_date"].dt.year.dropna().unique())
    if len(years) < 2:
        return None
    y1, y0 = years[-1], years[-2]
    cur = view[view["sale_date"].dt.year == y1]
    prev = view[view["sale_date"].dt.year == y0]
    through = int(cur["sale_date"].dt.month.max())
    prev = prev[prev["sale_date"].dt.month <= through]
    if cur.empty or prev.empty:
        return None

    def pack(g: pd.DataFrame) -> dict:
        return {
            "n": int(len(g)),
            "total": _money(g["sale_value"].sum()),
            "mean": _avg(g["sale_value"]),
            "median": _money(g["sale_value"].median()),
        }

    current, prior = pack(cur), pack(prev)
    return {
        "year": y1,
        "vs_year": y0,
        "through_month": through,
        "n_pct": _pct_change(current["n"], prior["n"]),
        "total_pct": _pct_change(current["total"], prior["total"]),
        "median_pct": _pct_change(current["median"], prior["median"]),
        "mean_pct": _pct_change(current["mean"], prior["mean"]),
        "current": current,
        "prior": prior,
    }


def _record(view: pd.DataFrame) -> dict | None:
    if view.empty:
        return None
    row = view.loc[view["sale_value"].idxmax()]
    return {
        "sale_value": int(row["sale_value"]),
        "plate_number": str(int(row["plate_number"])),
        "plate_type": str(row["plate_type"]),
        "category_id": int(row["category_id"]),
        "category_title": str(row["category_title"]),
        "sale_date": str(pd.Timestamp(row["sale_date"]).date()),
        "n_digits": int(row["n_digits"]),
    }


def _top_sales(view: pd.DataFrame, n: int = 16) -> list[dict]:
    if view.empty:
        return []
    top = view.sort_values(["sale_value", "sale_date"], ascending=[False, False]).head(n)
    rows = []
    for r in top.itertuples():
        rows.append(
            {
                "plate_number": str(int(r.plate_number)),
                "plate_type": r.plate_type,
                "category_id": int(r.category_id),
                "category_title": r.category_title,
                "sale_value": int(r.sale_value),
                "sale_date": str(pd.Timestamp(r.sale_date).date()),
                "n_digits": int(r.n_digits),
            }
        )
    return rows


def _in_year(view: pd.DataFrame, year_i: int | None) -> pd.DataFrame:
    if year_i is None or view is None or view.empty:
        return view
    return view[view["sale_date"].dt.year == int(year_i)]


def _year_bars(view: pd.DataFrame) -> list[dict]:
    if view.empty:
        return []
    rows = []
    for y, g in view.groupby(view["sale_date"].dt.year):
        rows.append(
            {
                "year": int(y),
                "n": int(len(g)),
                "total": _money(g["sale_value"].sum()),
                "mean": _avg(g["sale_value"]),
                "median": _money(g["sale_value"].median()),
            }
        )
    rows.sort(key=lambda r: r["year"])
    return rows


def auction_pattern_prices(limit: int = 6) -> list[dict]:
    """Auction average and middle price for pattern and category. Not a transfer price."""
    _, sold, _ = load_artifacts()
    if sold is None or sold.empty or "_trend_pattern" not in sold.columns:
        return []
    rows = []
    for (pat, cid), group in sold.groupby(["_trend_pattern", "category_id"], dropna=False):
        try:
            category = int(cid)
        except (TypeError, ValueError):
            continue
        if str(pat) in ("", "none", "786", "run") or category < 4 or len(group) < 25:
            continue
        rows.append(
            {
                "pattern": str(pat),
                "category_id": category,
                "n": int(len(group)),
                "average": _money(group["sale_value"].mean()),
                "median": _money(group["sale_value"].median()),
            }
        )
    rows.sort(key=lambda row: (-row["n"], row["pattern"], row["category_id"]))
    return rows[:limit]


def overview(
    plate_type: str = "private",
    digits: int | None = None,
    year: int | str | None = None,
    channel: str | None = None,
    pattern: str | None = None,
    price_min: int | None = None,
    price_max: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    category_id: int | None = None,
) -> dict:
    _, sold, inv = load_artifacts()
    base = _filter(sold, plate_type, digits, category_id)
    year_i = None
    if year not in (None, "", "all"):
        year_i = int(year)
    view = _in_year(base, year_i)
    yoy_src = base
    if year_i:
        yoy_src = base[base["sale_date"].dt.year.isin([year_i, year_i - 1])]
    scoped = view
    view = filter_sales(view, channel, pattern)
    yoy_src = filter_sales(yoy_src, channel, pattern)
    if price_min is not None:
        view = view[view["sale_value"] >= int(price_min)]
    if price_max is not None:
        view = view[view["sale_value"] <= int(price_max)]
    if date_from:
        view = view[view["sale_date"] >= pd.Timestamp(date_from)]
    if date_to:
        view = view[view["sale_date"] <= pd.Timestamp(date_to) + pd.Timedelta(days=1)]
    # Channel / pattern / digit charts keep their own rows so a click on one
    # does not empty another. Digit length ignores pattern; patterns ignore digits.
    year_all_digits = _in_year(_filter(sold, plate_type, None, category_id), year_i)
    channel_src = filter_sales(scoped, None, pattern)
    pattern_src = filter_sales(year_all_digits, channel, None)
    digit_src = filter_sales(year_all_digits, channel, None)
    kinds_src = filter_sales(_in_year(_filter(sold, "all", digits, category_id), year_i), channel, pattern)
    holdout = {}
    path = DATA_DIR / "market.json"
    if path.exists():
        snap = json.loads(path.read_text(encoding="utf-8"))
        holdout = snap.get("holdout", {})
    unsold_n = 0
    iv = None
    if plate_type in ("private", "classic", "motorcycle"):
        iv = inv[inv["plate_type"] == plate_type]
        if digits:
            iv = iv[iv["n_digits"] == int(digits)]
        if "available_for_sale" in iv.columns:
            iv = iv[iv["available_for_sale"] == 1]
        unsold_n = int(len(iv))
    elif plate_type == "all":
        iv = inv
        if digits:
            iv = iv[iv["n_digits"] == int(digits)]
        if "available_for_sale" in iv.columns:
            iv = iv[iv["available_for_sale"] == 1]
        unsold_n = int(len(iv))
    unsold_digits = (
        {int(k): int(v) for k, v in iv["n_digits"].value_counts().sort_index().items()} if iv is not None and len(iv) else {}
    )
    last = ""
    if not view.empty:
        last = str(view["sale_date"].max().date())
    return {
        "unsold_by_digits": unsold_digits,
        "plate_type": plate_type,
        "digits": digits,
        "year": year_i,
        "n_sales": int(len(view)),
        "total": _money(view["sale_value"].sum()) if len(view) else 0,
        "mean": _money(view["sale_value"].mean()) if len(view) else 0,
        "median": _money(view["sale_value"].median()) if len(view) else 0,
        "p10": _money(view["sale_value"].quantile(0.10)) if len(view) else 0,
        "p90": _money(view["sale_value"].quantile(0.90)) if len(view) else 0,
        "last_sale": last,
        "n_unsold": unsold_n,
        "n_auctions": _n_auctions(view),
        "record": _record(view),
        "top": _top_sales(view),
        "yoy": _yoy(yoy_src),
        "by_digits": _digit_cliff(digit_src),
        "patterns": _pattern_lift(pattern_src),
        "channel": _channel(channel_src),
        "kinds": _kinds(kinds_src, None),
        "holdout": holdout,
    }


def _event_row(chunk: pd.DataFrame) -> dict:
    elec = chunk[_is_electronic(chunk["auction_type"])] if "auction_type" in chunk.columns else chunk.iloc[0:0]
    live_n = int(len(chunk) - len(elec))
    first = chunk["sale_date"].min()
    return {
        "auction_number": _safe_auction_no(chunk["auction_number"].iloc[0]),
        "date": str(pd.Timestamp(first).date()),
        "n": int(len(chunk)),
        "mean": _avg(chunk["sale_value"]),
        "median": _money(chunk["sale_value"].median()),
        "max": _money(chunk["sale_value"].max()),
        "total": _money(chunk["sale_value"].sum()),
        "electronic": int(len(elec)),
        "live": live_n,
    }


def timeline(
    plate_type: str = "private",
    digits: int | None = None,
    channel: str | None = None,
    pattern: str | None = None,
    category_id: int | None = None,
    price_min: int | None = None,
    price_max: int | None = None,
) -> dict:
    _, sold, _ = load_artifacts()
    view = _price_band(filter_sales(_filter(sold, plate_type, digits, category_id), channel, pattern), price_min, price_max)
    if view.empty:
        return {"years": []}
    view = view.copy()
    view["year"] = view["sale_date"].dt.year.astype(int)
    view["month"] = view["sale_date"].dt.month.astype(int)
    if "auction_number" in view.columns:
        view["auction_number"] = view["auction_number"].fillna(0)
    events: dict[int, list[dict]] = {}
    if "auction_number" in view.columns:
        for (year, _auc), chunk in view.groupby(["year", "auction_number"]):
            row = _event_row(chunk)
            first = pd.Timestamp(chunk["sale_date"].min())
            row["month"] = int(first.month)
            events.setdefault(int(year), []).append(row)
    years = []
    min_year = int(view["year"].min())
    max_year = int(view["year"].max())
    for year, yg in view.groupby("year"):
        year_i = int(year)
        lo, hi = 1, 12
        if year_i == min_year:
            lo = int(yg["month"].min())
        if year_i == max_year:
            hi = int(yg["month"].max())
        year_events = events.get(year_i, [])
        months = []
        for month in range(lo, hi + 1):
            mg = yg[yg["month"] == month]
            auctions = [e for e in year_events if e["month"] == month]
            auctions.sort(key=lambda a: a["date"])
            months.append(
                {
                    "month": month,
                    "label": month_abbr[month],
                    "n_auctions": len(auctions),
                    "n_sales": int(len(mg)),
                    "mean": _avg(mg["sale_value"]) if len(mg) else 0,
                    "median": _money(mg["sale_value"].median()) if len(mg) else 0,
                    "total": _money(mg["sale_value"].sum()) if len(mg) else 0,
                    "has_sales": bool(len(mg)),
                    "auctions": auctions,
                }
            )
        years.append(
            {
                "year": year_i,
                "n_auctions": len(year_events),
                "n_sales": int(len(yg)),
                "mean": _avg(yg["sale_value"]),
                "median": _money(yg["sale_value"].median()),
                "total": _money(yg["sale_value"].sum()),
                "months": months,
            }
        )
    years.sort(key=lambda y: y["year"])
    return {"years": years}


def auction_event(
    year: int,
    auction: int,
    plate_type: str = "private",
    digits: int | None = None,
    channel: str | None = None,
    pattern: str | None = None,
    category_id: int | None = None,
    price_min: int | None = None,
    price_max: int | None = None,
) -> dict:
    _, sold, _ = load_artifacts()
    view = _price_band(filter_sales(_filter(sold, plate_type, digits, category_id), channel, pattern), price_min, price_max)
    if "auction_number" in view.columns:
        view = view.copy()
        view["auction_number"] = view["auction_number"].fillna(0)
    view = view[(view["sale_date"].dt.year == int(year)) & (view["auction_number"] == int(auction))]
    if view.empty:
        return {"n": 0, "top": []}
    stats = _event_row(view)
    top = view.sort_values("sale_value", ascending=False).head(5)
    top_sales = []
    for r in top.itertuples():
        top_sales.append(
            {
                "plate_number": str(int(r.plate_number)),
                "category_title": r.category_title,
                "category_id": int(r.category_id),
                "plate_type": r.plate_type,
                "sale_value": int(r.sale_value),
                "sale_date": str(pd.Timestamp(r.sale_date).date()),
                "n_digits": int(r.n_digits),
                "auction_number": _safe_auction_no(getattr(r, "auction_number", 0)),
                "auction_type": _auction_label(getattr(r, "auction_type", "")),
                "plate_source": _safe_str(getattr(r, "plate_source", ""), "Abu Dhabi"),
                "color_in_file": _safe_str(getattr(r, "color_raw", "")),
            }
        )
    stats["year"] = int(year)
    stats["top"] = top_sales
    return stats


MAX_SERIES = 10


def _pattern_bucket(view: pd.DataFrame) -> pd.Series:
    disp = _display(view)
    n = view["plate_number"].astype(int)
    paired = _xxyy_4(disp)
    alternating = _xyxy_4(disp)
    is_786 = disp.eq("786") | n.eq(786)
    out = np.full(len(view), "other", dtype=object)
    pal = (view["is_palindrome"] == 1).to_numpy() if "is_palindrome" in view.columns else np.zeros(len(view), dtype=bool)
    zeros = (view["trailing_zeros"] >= 3).to_numpy() if "trailing_zeros" in view.columns else np.zeros(len(view), dtype=bool)
    same = (view["is_repdigit"] == 1).to_numpy() if "is_repdigit" in view.columns else np.zeros(len(view), dtype=bool)
    out[np.asarray(alternating)] = "alternating"
    out[np.asarray(paired)] = "paired"
    out[pal] = "palindrome"
    out[zeros] = "round"
    out[same] = "repdigit"
    out[np.asarray(is_786)] = "786"
    return pd.Series(out, index=view.index)


PATTERN_LABELS = {
    "786": "786",
    "repdigit": "All same digits (XXX)",
    "paired": "Paired (XXYY)",
    "alternating": "Alternating (XYXY)",
    "round": "Round (X000)",
    "palindrome": "Palindrome (XYYX)",
    "other": "No special pattern",
}
PATTERN_ORDER = ["786", "repdigit", "paired", "alternating", "round", "palindrome", "other"]


def _group_keys(view: pd.DataFrame, group_by: str) -> tuple[pd.Series, dict[str, str], list[str]]:
    if view.empty:
        return pd.Series(dtype=str), {}, []
    if group_by == "channel":
        keys = np.where(_is_electronic(view["auction_type"]), "electronic", "live")
        labels = {"live": "Live", "electronic": "Electronic"}
        return pd.Series(keys, index=view.index), labels, ["live", "electronic"]
    if group_by == "kind":
        keys = view["plate_type"].astype(str)
        labels = {"private": "Private", "classic": "Classic", "motorcycle": "Motorcycle"}
        return keys, labels, ["private", "classic", "motorcycle"]
    if group_by == "pattern":
        keys = _pattern_bucket(view)
        return keys, PATTERN_LABELS, PATTERN_ORDER
    if group_by == "category":
        private = view["plate_type"].eq("private") if "plate_type" in view.columns else True
        cid = view["category_id"].astype(int)
        keys = np.where(private, cid.astype(str), "na")
        titles = {}
        if not view.empty:
            for r in view.drop_duplicates("category_id").itertuples():
                cid_i = int(r.category_id)
                title = "Golden Jubilee" if cid_i == 50 else str(r.category_title)
                titles[str(cid_i)] = title
        titles["na"] = "Not private"
        order = [str(i) for i in sorted(cid.unique())]
        if np.any(np.asarray(keys) == "na"):
            order.append("na")
        return pd.Series(keys, index=view.index), titles, order
    # digits
    keys = view["n_digits"].astype(int).astype(str)
    labels = {str(n): f"{n} digit" if n == 1 else f"{n} digits" for n in range(1, 6)}
    return keys, labels, [str(n) for n in range(1, 6)]


def _collapse_keys(keys: pd.Series, view: pd.DataFrame, order: list[str], labels: dict[str, str]):
    totals = view.groupby(keys)["sale_value"].sum().sort_values(ascending=False)
    keep = [str(k) for k in totals.index]
    if len(keep) <= MAX_SERIES:
        ordered = [k for k in order if k in keep] + [k for k in keep if k not in order]
        return keys.astype(str), labels, ordered
    top = keep[: MAX_SERIES - 1]
    mapped = keys.astype(str).where(keys.astype(str).isin(top), "other")
    lab = dict(labels)
    lab["other"] = "Other"
    ordered = [k for k in order if k in top] + [k for k in top if k not in order] + ["other"]
    return mapped, lab, ordered


def _window(year: int, month: int | None, sales: pd.DataFrame, today: date) -> tuple[str, list[date]]:
    if month:
        last = monthrange(year, month)[1]
        end = date(year, month, last)
        if year == today.year and month == today.month:
            end = today
        days = [date(year, month, d) for d in range(1, end.day + 1)]
        return "day", days
    if sales.empty:
        lo, hi = 1, 12
    else:
        lo = int(sales["sale_date"].dt.month.min())
        if year < today.year:
            hi = 12
        elif year == today.year:
            hi = today.month
        else:
            hi = int(sales["sale_date"].dt.month.max())
        if hi < lo:
            hi = lo
    months = [date(year, m, 1) for m in range(lo, hi + 1)]
    return "month", months


def _all_months(sales: pd.DataFrame) -> list[date]:
    """Every month from the first sale to the last, across all years."""
    if sales.empty:
        return []
    lo = pd.Timestamp(sales["sale_date"].min())
    hi = pd.Timestamp(sales["sale_date"].max())
    out = []
    y, m = int(lo.year), int(lo.month)
    while (y, m) <= (int(hi.year), int(hi.month)):
        out.append(date(y, m, 1))
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def series(
    plate_type: str = "private",
    digits: int | None = None,
    year: int | str | None = None,
    month: int | None = None,
    group_by: str = "digits",
    channel: str | None = None,
    pattern: str | None = None,
    category_id: int | None = None,
    price_min: int | None = None,
    price_max: int | None = None,
) -> dict:
    _, sold, _ = load_artifacts()
    full = _price_band(filter_sales(_filter(sold, plate_type, digits, category_id), channel, pattern), price_min, price_max)
    today = date.today()
    every_year = year in (None, "", "all")

    if every_year:
        year_i = None
        span = "all"
        grain = "month"
        stamps = _all_months(full)
        slice_view = full
    else:
        year_i = int(year)
        base = full[full["sale_date"].dt.year == year_i] if not full.empty else full
        grain, stamps = _window(year_i, month, base, today)
        span = "month" if month else "year"
        slice_view = base
        if month and not base.empty:
            slice_view = base[base["sale_date"].dt.month == int(month)]

    last_sale = str(slice_view["sale_date"].max().date()) if not slice_view.empty else ""
    keys, labels, order = _group_keys(slice_view, group_by)
    if not slice_view.empty:
        keys, labels, order = _collapse_keys(keys, slice_view, order, labels)
        work = slice_view.copy()
        work["_g"] = keys
    else:
        work = slice_view
        order = []

    points = []
    for stamp in stamps:
        if grain == "month":
            if work.empty:
                chunk = work
            elif every_year:
                chunk = work[
                    (work["sale_date"].dt.year == stamp.year)
                    & (work["sale_date"].dt.month == stamp.month)
                ]
            else:
                chunk = work[work["sale_date"].dt.month == stamp.month]
            label = month_abbr[stamp.month]
            t = f"{stamp.year}-{stamp.month:02d}"
        else:
            chunk = work if work.empty else work[work["sale_date"].dt.date == stamp]
            label = f"{month_abbr[stamp.month]} {stamp.day}"
            t = stamp.isoformat()
        inc_v = {k: 0 for k in order}
        inc_n = {k: 0 for k in order}
        if not chunk.empty and order:
            sums = chunk.groupby("_g")["sale_value"].sum()
            counts = chunk.groupby("_g").size()
            for k, v in sums.items():
                sk = str(k)
                if sk in inc_v:
                    inc_v[sk] = _money(v)
                    inc_n[sk] = int(counts.get(k, 0))
        points.append(
            {
                "t": t,
                "label": label,
                "year": stamp.year,
                "month": stamp.month,
                "day": None if grain == "month" else stamp.day,
                "inc_value": inc_v,
                "inc_n": inc_n,
            }
        )

    key_rows = []
    for k in order:
        hit = work[work["_g"] == k] if not work.empty else work
        key_rows.append(
            {
                "id": k,
                "label": labels.get(k, k),
                "n": int(len(hit)),
                "total": _money(hit["sale_value"].sum()) if len(hit) else 0,
            }
        )
    return {
        "plate_type": plate_type,
        "digits": digits,
        "year": year_i,
        "month": int(month) if month else None,
        "grain": grain,
        "span": span,
        "group_by": group_by,
        "channel": channel if channel in ("live", "electronic") else None,
        "pattern": pattern if pattern in FILTER_PATTERNS else None,
        "last_sale": last_sale,
        "keys": key_rows,
        "points": points,
    }


def _pattern_mask(view: pd.DataFrame, pattern: str) -> pd.Series:
    disp = _display(view)
    if pattern == "repdigit":
        return view["is_repdigit"] == 1 if "is_repdigit" in view.columns else pd.Series(False, index=view.index)
    if pattern == "palindrome":
        pal = view["is_palindrome"] == 1 if "is_palindrome" in view.columns else False
        same = view["is_repdigit"] == 1 if "is_repdigit" in view.columns else False
        return pal & ~same
    if pattern == "round":
        return view["trailing_zeros"] >= 3 if "trailing_zeros" in view.columns else pd.Series(False, index=view.index)
    if pattern == "paired":
        return _xxyy_4(disp)
    if pattern == "alternating":
        return _xyxy_4(disp)
    return pd.Series(True, index=view.index)


def filter_sales(
    view: pd.DataFrame,
    channel: str | None = None,
    pattern: str | None = None,
) -> pd.DataFrame:
    """Narrow sold rows to a live/electronic channel or a named pattern."""
    if view is None or view.empty:
        return view
    out = view
    if channel in ("live", "electronic") and "auction_type" in out.columns:
        elec = _is_electronic(out["auction_type"])
        out = out[elec] if channel == "electronic" else out[~elec]
    if pattern:
        if "pattern_family" in out.columns:
            out = out[out["pattern_family"].astype(str) == pattern]
        else:
            from src.mulkiya.patterns import pattern_family_series

            out = out[pattern_family_series(out["plate_number"]) == pattern]
    return out


# ---------------------------------------------------------------------------
# Compare: two slices side by side. Auctions are keyed (year, number) because
# auction numbers repeat across years.


class CompareError(ValueError):
    pass


def auction_catalog(plate_type: str = "all") -> list[dict]:
    """Every auction night on file, flat: year, number, date, lots, average, live/electronic split."""
    _, sold, _ = load_artifacts()
    view = _filter(sold, plate_type, None)
    if view.empty or "auction_number" not in view.columns:
        return []
    view = view.copy()
    view["auction_number"] = view["auction_number"].fillna(0)
    view["year"] = view["sale_date"].dt.year.astype(int)
    rows = []
    for (year, _auc), chunk in view.groupby(["year", "auction_number"]):
        row = _event_row(chunk)
        row["year"] = int(year)
        rows.append(row)
    rows.sort(key=lambda r: r["date"], reverse=True)
    return rows


def resolve_auction_year(auction: int, plate_type: str = "all") -> list[int]:
    """Years in which this auction number ran. Empty when unknown, 2+ when ambiguous."""
    years = sorted({int(r["year"]) for r in auction_catalog(plate_type) if int(r["auction_number"]) == int(auction)})
    return years


def _side_view(base: pd.DataFrame, side: dict) -> pd.DataFrame:
    view = base
    year = side.get("year")
    auction = side.get("auction")
    channel = side.get("channel")
    if auction is not None and year is None:
        raise CompareError("An auction needs its year")
    if year not in (None, "", "all"):
        view = view[view["sale_date"].dt.year == int(year)]
    if auction is not None and "auction_number" in view.columns:
        view = view[view["auction_number"].fillna(0).astype(int) == int(auction)]
    view = filter_sales(view, channel if channel in ("live", "electronic") else None, None)
    return view


def _side_label(side: dict) -> str:
    bits = []
    if side.get("auction") is not None:
        bits.append(f"Auction {int(side['auction'])} ({int(side['year'])})")
    elif side.get("year") not in (None, "", "all"):
        bits.append(str(int(side["year"])))
    if side.get("channel") in ("live", "electronic"):
        bits.append("Electronic" if side["channel"] == "electronic" else "Live")
    return " · ".join(bits) or "All sales"


def _by_category(view: pd.DataFrame, limit: int = 8) -> list[dict]:
    if view.empty:
        return []
    priv = view[view["plate_type"] == "private"] if "plate_type" in view.columns else view
    if priv.empty:
        return []
    rows = []
    for cid, g in priv.groupby("category_id"):
        title = "Golden Jubilee" if int(cid) == 50 else str(g["category_title"].iloc[0])
        rows.append(
            {
                "id": str(int(cid)),
                "label": title,
                "n": int(len(g)),
                "total": _money(g["sale_value"].sum()),
                "mean": _avg(g["sale_value"]),
                "median": _money(g["sale_value"].median()),
            }
        )
    rows.sort(key=lambda r: r["total"], reverse=True)
    return rows[:limit]


def slice_summary(
    plate_type: str = "all",
    digits: int | None = None,
    pattern: str | None = None,
    side: dict | None = None,
) -> dict:
    """One side of a comparison. Same keys as overview where it matters."""
    _, sold, _ = load_artifacts()
    side = dict(side or {})
    base = filter_sales(_filter(sold, plate_type, digits), None, pattern)
    view = _side_view(base, side)
    kinds_src = _side_view(filter_sales(_filter(sold, "all", digits), None, pattern), side)
    digit_src = _side_view(filter_sales(_filter(sold, plate_type, None), None, pattern), side)
    dates = view["sale_date"] if not view.empty else None
    return {
        "side": side,
        "label": _side_label(side),
        "n_sales": int(len(view)),
        "total": _money(view["sale_value"].sum()) if len(view) else 0,
        "mean": _money(view["sale_value"].mean()) if len(view) else 0,
        "median": _money(view["sale_value"].median()) if len(view) else 0,
        "p10": _money(view["sale_value"].quantile(0.10)) if len(view) else 0,
        "p90": _money(view["sale_value"].quantile(0.90)) if len(view) else 0,
        "n_auctions": _n_auctions(view),
        "date_first": str(dates.min().date()) if dates is not None else "",
        "date_last": str(dates.max().date()) if dates is not None else "",
        "kinds": _kinds(kinds_src, None),
        "by_digits": _digit_cliff(digit_src),
        "patterns": _pattern_lift(view),
        "channel": _channel(view),
        "by_category": _by_category(view),
        "top": _top_sales(view, 3),
    }


def compare(
    a: dict,
    b: dict,
    plate_type: str = "all",
    digits: int | None = None,
    pattern: str | None = None,
) -> dict:
    left = slice_summary(plate_type, digits, pattern, a)
    right = slice_summary(plate_type, digits, pattern, b)
    if left["n_sales"] == 0 and right["n_sales"] == 0:
        raise CompareError("No sales on either side")

    def delta(key: str) -> dict:
        x, y = left.get(key) or 0, right.get(key) or 0
        return {"a": x, "b": y, "abs": int(y) - int(x), "pct": _pct_change(y, x)}

    return {
        "plate_type": plate_type,
        "digits": digits,
        "pattern": pattern if pattern in FILTER_PATTERNS else None,
        "a": left,
        "b": right,
        "deltas": {k: delta(k) for k in ("n_sales", "total", "median", "mean")},
    }
