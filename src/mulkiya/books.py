"""ADTR ownership extracts: stock snapshot, grants, and transfers.

Facts only. Prices stay in sample_sales.json. Auction sales are labelled
separately and never become a grant or transfer price.
"""

from __future__ import annotations

import calendar
import re
import threading
from datetime import date
from pathlib import Path

import pandas as pd

_lock = threading.RLock()
_cache: dict | None = None

ROOT = Path(__file__).resolve().parents[2]
BOOKS_DIR = ROOT / "translated_files"
STOCK_NAME = "Ownership old categories.xlsx"
GRANTS_NAME = "Ownership transactions.xlsx"
TRANSFERS_NAME = "Distinctive plate transfers.xlsx"

_KIND = {
    "private": "private",
    "classic": "classic",
    "motorcycle": "motorcycle",
}


def reset_books() -> None:
    """Drop the in-memory extract so the next call reads disk again."""
    global _cache
    with _lock:
        _cache = None


def use_frames(
    stock: pd.DataFrame,
    grants: pd.DataFrame,
    transfers: pd.DataFrame,
    auction: pd.DataFrame | None = None,
) -> None:
    """Tests inject small frames. Auction stays empty unless a frame is passed."""
    global _cache
    with _lock:
        _cache = _assemble(stock, grants, transfers, auction if auction is not None else pd.DataFrame())


def lookup(plate: str | int, category_id: int) -> dict:
    n = _plate_arg(plate)
    cid = _category_arg(category_id)
    books = _books()
    key = (n, cid)
    stock = books["stock"].get(key)
    grant_rows = books["grants"].get(key) or []
    transfer_rows = books["transfers"].get(key) or []
    grant_dates = [row["date"] for row in grant_rows]
    transfer_dates = [row["date"] for row in transfer_rows]
    latest = transfer_rows[-1] if transfer_rows else None
    source = latest or (grant_rows[-1] if grant_rows else stock)
    auction = books["auction"].get(key)
    on_stock = stock is not None
    grant_count = len(grant_rows)
    return {
        "plate": str(n),
        "category_id": cid,
        "on_stock": on_stock,
        "grant_count": grant_count,
        "grant_first": _iso(min(grant_dates)) if grant_dates else None,
        "grant_last": _iso(max(grant_dates)) if grant_dates else None,
        "transfer_count": len(transfer_rows),
        "transfer_first": _iso(min(transfer_dates)) if transfer_dates else None,
        "transfer_last": _iso(max(transfer_dates)) if transfer_dates else None,
        "transfer_dates": [_iso(day) for day in transfer_dates],
        "latest_pattern": latest["pattern"] if latest else None,
        "plate_type": source["plate_type"] if source else None,
        "digit_class": source["digit_class"] if source else None,
        "already_titled": on_stock or grant_count > 0,
        "auction": dict(auction) if auction else None,
    }


def activity() -> dict:
    return dict(_books()["activity"])


def move_line(*, year: int | None = None, month: int | None = None) -> dict:
    """Transfer counts over time. One row in the transfers file is one move.

    No year: one point per year. A year: its months. A year and month: each day.
    """
    days = _books()["transfer_days"]
    by_year = _by_year(days)
    peak = max(by_year, key=lambda row: (row["n"], -row["year"])) if by_year else None
    if year is not None and month is not None:
        y, m = int(year), int(month)
        if m < 1 or m > 12:
            raise ValueError("month must be 1 to 12")
        last = calendar.monthrange(y, m)[1]
        counts: dict[int, int] = {}
        for day in days:
            if day.year == y and day.month == m:
                counts[day.day] = counts.get(day.day, 0) + 1
        points = [{"day": d, "n": counts.get(d, 0)} for d in range(1, last + 1)]
        grain = "day"
    elif year is not None:
        y = int(year)
        counts = {}
        for day in days:
            if day.year == y:
                counts[day.month] = counts.get(day.month, 0) + 1
        present = [day.month for day in days if day.year == y]
        start, end = (min(present), max(present)) if present else (1, 12)
        points = [{"month": m, "n": counts.get(m, 0)} for m in range(start, end + 1)]
        grain = "month"
    else:
        points = [
            {
                "year": row["year"],
                "n": row["n"],
                "partial": row["partial"],
                "peak": bool(peak and row["year"] == peak["year"]),
            }
            for row in by_year
        ]
        grain = "year"
    latest_year = max((day.year for day in days), default=None)
    month_counts: dict[int, int] = {}
    if latest_year is not None:
        for day in days:
            if day.year == latest_year:
                month_counts[day.month] = month_counts.get(day.month, 0) + 1
    busy_month = max(month_counts, key=month_counts.get) if month_counts else None
    return {
        "grain": grain,
        "peak": (
            {"year": peak["year"], "n": peak["n"], "partial": peak["partial"]} if peak else None
        ),
        "busiest_month": (
            {"year": latest_year, "month": busy_month, "n": month_counts[busy_month]}
            if busy_month is not None
            else None
        ),
        "points": points,
    }


def movers(
    *,
    min_moves: int = 2,
    moves: int | None = None,
    plate_type: str = "all",
    digit_class: str = "",
    category_id: int | None = None,
    q: str = "",
    sort: str = "moves",
    offset: int = 0,
    limit: int = 50,
) -> dict:
    """Plates that changed hands more than once. Identity is plate + category.

    ``moves`` is an exact count. Without it, ``min_moves`` keeps every plate
    that moved at least that many times.
    """
    rows = _books()["movers"]
    text = str(q or "").strip()
    if text and not text.isdigit():
        raise ValueError("plate must be digits")
    least = max(2, int(min_moves or 2))
    exact = int(moves) if moves is not None else None
    base = [
        row
        for row in rows
        if (plate_type in ("", "all") or row["plate_type"] == plate_type)
        and (not digit_class or row["digit_class"] == digit_class)
        and (category_id is None or row["category_id"] == int(category_id))
        and (not text or row["plate"].startswith(text))
    ]
    counts: dict[int, int] = {}
    for row in base:
        counts[row["moves"]] = counts.get(row["moves"], 0) + 1
    if exact is not None:
        picked = [row for row in base if row["moves"] == exact]
    else:
        picked = [row for row in base if row["moves"] >= least]
    if sort == "recent":
        picked.sort(key=lambda r: (r["last"] or "", r["moves"]), reverse=True)
    elif sort == "plate":
        picked.sort(key=lambda r: (len(r["plate"]), r["plate"], r["category_id"]))
    else:
        picked.sort(key=lambda r: (-r["moves"], len(r["plate"]), r["plate"], r["category_id"]))
    start = max(0, int(offset or 0))
    size = min(max(1, int(limit or 50)), 200)
    return {
        "total": len(picked),
        "offset": start,
        "limit": size,
        "rows": picked[start : start + size],
        "moves_max": max((row["moves"] for row in picked), default=0),
        "by_moves": [{"moves": n, "n": counts[n]} for n in sorted(counts)],
    }


def mover_facets() -> dict:
    """Choices for the movers filters, plus how many keys moved n times."""
    rows = _books()["movers"]
    counts: dict[int, int] = {}
    cats: dict[int, int] = {}
    digits: dict[str, int] = {}
    kinds = {"private": 0, "classic": 0, "motorcycle": 0}
    for row in rows:
        counts[row["moves"]] = counts.get(row["moves"], 0) + 1
        cats[row["category_id"]] = cats.get(row["category_id"], 0) + 1
        if row["digit_class"]:
            digits[row["digit_class"]] = digits.get(row["digit_class"], 0) + 1
        if row["plate_type"] in kinds:
            kinds[row["plate_type"]] += 1
    return {
        "keys": len(rows),
        "by_moves": [{"moves": n, "n": counts[n]} for n in sorted(counts)],
        "categories": [
            {"category_id": cid, "n": n}
            for cid, n in sorted(cats.items(), key=lambda item: (-item[1], item[0]))
        ],
        "digit_classes": [
            {"digit_class": label, "n": digits[label]} for label in sorted(digits, key=_digit_key)
        ],
        "kinds": kinds,
    }


def _books() -> dict:
    global _cache
    with _lock:
        if _cache is None:
            _cache = _assemble(
                _read_xlsx(STOCK_NAME),
                _read_xlsx(GRANTS_NAME),
                _read_xlsx(TRANSFERS_NAME),
                _auction_frame(),
            )
        return _cache


def _read_xlsx(name: str) -> pd.DataFrame:
    path = BOOKS_DIR / name
    if not path.exists():
        return pd.DataFrame()
    return pd.read_excel(path)


def _auction_frame() -> pd.DataFrame:
    from src.predict import load_artifacts

    _, sold, _ = load_artifacts()
    return sold


def _assemble(
    stock: pd.DataFrame,
    grants: pd.DataFrame,
    transfers: pd.DataFrame,
    auction: pd.DataFrame,
) -> dict:
    stock_rows = _events(stock, dated=False)
    grant_rows = _events(grants, dated=True)
    transfer_rows = _events(transfers, dated=True)
    stock_map: dict[tuple[int, int], dict] = {}
    for row in stock_rows:
        stock_map[(row["plate"], row["category_id"])] = row
    grant_map: dict[tuple[int, int], list[dict]] = {}
    for row in sorted(grant_rows, key=lambda r: r["date"]):
        grant_map.setdefault((row["plate"], row["category_id"]), []).append(row)
    transfer_map: dict[tuple[int, int], list[dict]] = {}
    for row in sorted(transfer_rows, key=lambda r: (r["date"], r["pattern"])):
        transfer_map.setdefault((row["plate"], row["category_id"]), []).append(row)
    auction_index = _auction_index(auction)
    return {
        "stock": stock_map,
        "grants": grant_map,
        "transfers": transfer_map,
        "auction": auction_index,
        "activity": _activity(
            stock_map,
            grant_rows,
            transfer_rows,
            transfer_map,
            grant_map,
            auction_index,
        ),
        "transfer_days": [row["date"] for row in transfer_rows],
        "movers": _movers(stock_map, grant_map, transfer_map, auction_index),
    }


def _events(frame: pd.DataFrame, *, dated: bool) -> list[dict]:
    if frame is None or frame.empty:
        return []
    rows = []
    for raw in frame.to_dict(orient="records"):
        plate = _plate_cell(raw.get("Plate number"))
        cid = _category_cell(raw.get("Category"))
        if plate is None or cid is None:
            continue
        day = _date_cell(raw.get("Transaction date")) if dated else None
        if dated and day is None:
            continue
        rows.append(
            {
                "plate": plate,
                "category_id": cid,
                "date": day,
                "pattern": _text(raw.get("Pattern")),
                "plate_type": _kind(raw.get("Plate type")),
                "digit_class": _text(raw.get("Digit class")),
            }
        )
    return rows


def _auction_index(frame: pd.DataFrame) -> dict[tuple[int, int], dict]:
    if frame is None or frame.empty:
        return {}
    best: dict[tuple[int, int], tuple[date, int]] = {}
    plate_col = "plate_number" if "plate_number" in frame.columns else "Plate number"
    cat_col = "category_id" if "category_id" in frame.columns else "Category"
    date_col = "sale_date" if "sale_date" in frame.columns else "Transaction date"
    price_col = "sale_value" if "sale_value" in frame.columns else "sale_price"
    if plate_col not in frame.columns or cat_col not in frame.columns:
        return {}
    for raw in frame.to_dict(orient="records"):
        plate = _plate_cell(raw.get(plate_col))
        if cat_col == "category_id":
            try:
                cid = int(raw.get(cat_col))
            except (TypeError, ValueError):
                cid = None
        else:
            cid = _category_cell(raw.get(cat_col))
        day = _date_cell(raw.get(date_col))
        try:
            price = int(raw.get(price_col))
        except (TypeError, ValueError):
            price = None
        if plate is None or cid is None or day is None or price is None:
            continue
        key = (plate, cid)
        prev = best.get(key)
        if prev is None or (day, price) >= prev:
            best[key] = (day, price)
    return {
        key: {"date": _iso(day), "sale_value": price}
        for key, (day, price) in best.items()
    }


def _activity(
    stock_map: dict,
    grant_rows: list[dict],
    transfer_rows: list[dict],
    transfer_map: dict,
    grant_map: dict | None = None,
    auction_index: dict | None = None,
) -> dict:
    grant_dates = [row["date"] for row in grant_rows]
    transfer_dates = [row["date"] for row in transfer_rows]
    grants = grant_map or {}
    auctions = auction_index or {}
    keys = list(transfer_map)
    return {
        # Where the same plate + category shows up in the other two files.
        # Separate facts about one key, never a sum and never a price.
        "overlap": {
            "transfer_keys": len(keys),
            "transfer_plates": len({plate for plate, _ in keys}),
            "on_stock": sum(1 for key in keys if key in stock_map),
            "granted": sum(1 for key in keys if key in grants),
            "auction": sum(1 for key in keys if key in auctions),
            # Transfers only: the key is in none of the other two extracts, and never sold at auction.
            "none_of_three": sum(
                1 for key in keys if key not in stock_map and key not in grants and key not in auctions
            ),
        },
        "stock_keys": len(stock_map),
        "grant_keys": len(grants),
        "stock_n": len(stock_map),
        "grant_n": len(grant_rows),
        "grant_min": _iso(min(grant_dates)) if grant_dates else None,
        "grant_max": _iso(max(grant_dates)) if grant_dates else None,
        "transfer_n": len(transfer_rows),
        "transfer_min": _iso(min(transfer_dates)) if transfer_dates else None,
        "transfer_max": _iso(max(transfer_dates)) if transfer_dates else None,
        "grants_by_year": _by_year(grant_dates),
        "transfers_by_year": _by_year(transfer_dates),
        "transfers_by_category": _by_category(transfer_rows),
        "transfers_by_digits": _by_digits(transfer_rows),
        "transfers_by_kind": _by_kind(transfer_rows),
        "repeat_keys": sum(1 for rows in transfer_map.values() if len(rows) >= 2),
    }


def _movers(
    stock_map: dict,
    grant_map: dict,
    transfer_map: dict,
    auction_index: dict,
) -> list[dict]:
    """One row per plate + category that appears twice or more in transfers."""
    out = []
    for key, rows in transfer_map.items():
        if len(rows) < 2:
            continue
        plate, cid = key
        days = [row["date"] for row in rows]
        first, last = min(days), max(days)
        latest = rows[-1]
        grants = grant_map.get(key) or []
        out.append(
            {
                "plate": str(plate),
                "category_id": cid,
                "plate_type": latest["plate_type"],
                "digit_class": latest["digit_class"],
                "moves": len(rows),
                "first": _iso(first),
                "last": _iso(last),
                "span_days": (last - first).days,
                "dates": [_iso(day) for day in days],
                "latest_pattern": latest["pattern"],
                "on_stock": key in stock_map,
                "grant_count": len(grants),
                "auction": dict(auction_index[key]) if key in auction_index else None,
            }
        )
    out.sort(key=lambda r: (-r["moves"], len(r["plate"]), r["plate"], r["category_id"]))
    return out


def _digit_key(label: str) -> tuple:
    found = re.search(r"(\d+)", label or "")
    return (int(found.group(1)) if found else 99, label or "")


def _by_year(days: list[date]) -> list[dict]:
    if not days:
        return []
    counts: dict[int, int] = {}
    for day in days:
        counts[day.year] = counts.get(day.year, 0) + 1
    latest = max(days)
    out = []
    for year in sorted(counts):
        partial = year == latest.year and (latest.month, latest.day) != (12, 31)
        out.append({"year": year, "n": counts[year], "partial": partial})
    return out


def _by_category(rows: list[dict]) -> list[dict]:
    counts: dict[int, int] = {}
    for row in rows:
        cid = int(row["category_id"])
        counts[cid] = counts.get(cid, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [{"category_id": cid, "n": n} for cid, n in ranked]


def _by_digits(rows: list[dict]) -> list[dict]:
    counts: dict[str, int] = {}
    for row in rows:
        label = row["digit_class"] or ""
        if not label:
            continue
        counts[label] = counts.get(label, 0) + 1

    return [{"digit_class": label, "n": counts[label]} for label in sorted(counts, key=_digit_key)]


def _by_kind(rows: list[dict]) -> dict[str, int]:
    counts = {"private": 0, "classic": 0, "motorcycle": 0}
    for row in rows:
        kind = row["plate_type"]
        if kind in counts:
            counts[kind] += 1
    return counts


def _plate_arg(plate: str | int) -> int:
    text = str(plate or "").strip()
    if not text.isdigit() or not (1 <= len(text) <= 6):
        raise ValueError("plate must be 1 to 6 digits")
    return int(text)


def _category_arg(category_id: int) -> int:
    try:
        return int(category_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("category is required") from exc


def _plate_cell(value) -> int | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    try:
        n = int(value)
    except (TypeError, ValueError):
        text = str(value).strip()
        if not text.isdigit():
            return None
        n = int(text)
    if n < 0:
        return None
    return n


def _category_cell(value) -> int | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return None
    if text.lower() == "red":
        return 0
    found = re.search(r"(\d+)", text)
    if not found:
        return None
    return int(found.group(1))


def _date_cell(value) -> date | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, date) and not isinstance(value, pd.Timestamp):
        return value
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        return None
    return parsed.date()


def _text(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return str(value).strip()


def _kind(value) -> str:
    text = _text(value).lower()
    return _KIND.get(text, text)


def _iso(day: date | None) -> str | None:
    if day is None:
        return None
    return day.isoformat()
