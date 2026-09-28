"""ADTR ownership extracts: stock snapshot, grants, and transfers.

Facts only. Ownership prices come from matching auction sales. Auction sales
are labelled separately and never become a grant or transfer price.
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


def titled_matching(
    *,
    pattern: str | None = None,
    patterns: list[str] | None = None,
    category_from: int | None = None,
    category_to: int | None = None,
    categories: list[int] | None = None,
    allowed: list[int] | None = None,
) -> list[dict]:
    """Titled stock keys whose exclusive pattern matches. One row per plate + category."""
    from src.mulkiya.patterns import PATTERNS, suggest_pattern

    want_pats: set[str] = set()
    for raw in list(patterns or []) + ([pattern] if pattern else []):
        pat = str(raw or "").strip()
        if pat in PATTERNS:
            want_pats.add(pat)
    if not want_pats:
        return []
    want_cats: set[int] = set()
    if categories is not None:
        for raw in categories:
            try:
                want_cats.add(int(raw))
            except (TypeError, ValueError):
                continue
    else:
        try:
            lo = int(category_from)
            hi = int(category_to)
        except (TypeError, ValueError):
            return []
        if lo > hi:
            lo, hi = hi, lo
        want_cats = set(range(lo, hi + 1))
    if not want_cats:
        return []
    allowed_set = {int(c) for c in allowed} if allowed is not None else None
    hits = []
    for (plate, cid), row in _books()["stock"].items():
        cid_i = int(cid)
        if cid_i not in want_cats:
            continue
        if allowed_set is not None and cid_i not in allowed_set:
            continue
        text = str(int(plate))
        pat = suggest_pattern(text)
        if pat not in want_pats:
            continue
        hits.append(
            {
                "plate": text,
                "category_id": cid_i,
                "plate_type": row.get("plate_type") or "private",
                "digit_class": row.get("digit_class") or "",
                "n_digits": len(text),
                "pattern": pat,
            }
        )
    hits.sort(key=lambda r: (r["category_id"], r["n_digits"], r["plate"]))
    return hits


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
    categories: list[int] | None = None,
    digits: list[int] | None = None,
    patterns: list[str] | None = None,
    q: str = "",
    sort: str = "moves",
    offset: int = 0,
    limit: int = 50,
) -> dict:
    """Plates that changed hands more than once. Identity is plate + category.

    ``moves`` is an exact count. Without it, ``min_moves`` keeps every plate
    that moved at least that many times.
    """
    books = _books()
    exact = int(moves) if moves is not None else None
    rows = books["movers"]
    if exact == 1:
        rows = []
        for (plate, cid), events in books["transfers"].items():
            if len(events) != 1:
                continue
            event = events[0]
            day = _iso(event.get("date"))
            rows.append({
                "plate": str(plate),
                "category_id": cid,
                "plate_type": event.get("plate_type") or "",
                "digit_class": event.get("digit_class") or "",
                "moves": 1,
                "first": day,
                "last": day,
                "on_stock": (plate, cid) in books["stock"],
                "grant_count": len(books["grants"].get((plate, cid)) or []),
                "auction": books["auction"].get((plate, cid)),
            })
    text = str(q or "").strip()
    if text and not text.isdigit():
        raise ValueError("plate must be digits")
    least = 1 if exact == 1 else max(2, int(min_moves or 2))
    from src.mulkiya.patterns import suggest_pattern

    wanted_cats = {int(c) for c in categories} if categories else None
    wanted_digits = {int(n) for n in digits} if digits else None
    wanted_pats = {str(p) for p in patterns} if patterns else None
    base = []
    for row in rows:
        if plate_type not in ("", "all") and row["plate_type"] != plate_type:
            continue
        if digit_class and row["digit_class"] != digit_class:
            continue
        if category_id is not None and row["category_id"] != int(category_id):
            continue
        if wanted_cats is not None and int(row["category_id"]) not in wanted_cats:
            continue
        length = len(str(row["plate"]))
        if wanted_digits is not None and length not in wanted_digits:
            continue
        if wanted_pats is not None and suggest_pattern(row["plate"]) not in wanted_pats:
            continue
        if text and not str(row["plate"]).startswith(text):
            continue
        base.append(row)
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
        "transfer_rows": transfer_rows,
        "plate_sales": _plate_sales(auction),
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


def _count_mix(rows: list[dict], *, dated: bool) -> dict:
    """Category / type / pattern / digit counts. Dated rows also split by year."""
    from src.mulkiya.patterns import suggest_pattern

    years = sorted({row["date"].year for row in rows if dated and row.get("date")}) if dated else []

    def bucket() -> dict:
        return {"n": 0, "by_year": {str(year): 0 for year in years}}

    cats: dict[int, dict] = {}
    types: dict[str, dict] = {}
    pats: dict[str, dict] = {}
    digits: dict[int, dict] = {}

    def bump(store: dict, key, year: int | None) -> None:
        slot = store.setdefault(key, bucket())
        slot["n"] += 1
        if year is not None:
            label = str(year)
            slot["by_year"][label] = slot["by_year"].get(label, 0) + 1

    for row in rows:
        plate = row["plate"]
        cid = int(row["category_id"])
        kind = str(row.get("plate_type") or "").strip() or "other"
        if kind not in ("private", "classic", "motorcycle"):
            kind = "other"
        year = row["date"].year if dated and row.get("date") else None
        bump(cats, cid, year)
        bump(types, kind, year)
        bump(pats, suggest_pattern(plate), year)
        bump(digits, len(str(plate)), year)

    def pack(store: dict, order: list | None = None) -> list[dict]:
        items = [{"id": key, "n": val["n"], "by_year": val["by_year"]} for key, val in store.items()]
        if order:
            rank = {key: i for i, key in enumerate(order)}
            items.sort(key=lambda row: (rank.get(row["id"], 99), str(row["id"])))
        else:
            items.sort(key=lambda row: (-row["n"], str(row["id"])))
        return items

    return {
        "years": years,
        "categories": pack(cats),
        "types": pack(types, ["private", "classic", "motorcycle", "other"]),
        "patterns": pack(pats),
        "digits": pack(digits, list(range(1, 7))),
    }


def ownership_desk() -> dict:
    """Counts from titled stock and grants. No prices."""
    books = _books()
    stock = books["stock"]
    grants = books["grants"]
    stock_digits: dict[int, int] = {}
    stock_cats: dict[int, int] = {}
    for plate, cid in stock:
        length = len(str(plate))
        stock_digits[length] = stock_digits.get(length, 0) + 1
        stock_cats[int(cid)] = stock_cats.get(int(cid), 0) + 1
    grant_digits: dict[int, int] = {}
    grant_cats: dict[int, int] = {}
    months: dict[tuple[int, int], int] = {}
    days: list[date] = []
    grant_n = 0
    for (plate, cid), rows in grants.items():
        for row in rows:
            grant_n += 1
            length = len(str(plate))
            grant_digits[length] = grant_digits.get(length, 0) + 1
            grant_cats[int(cid)] = grant_cats.get(int(cid), 0) + 1
            day = row.get("date")
            if day:
                days.append(day)
                months[(day.year, day.month)] = months.get((day.year, day.month), 0) + 1
    stock_cross: dict[int, dict[int, int]] = {}
    grant_cross: dict[int, dict[int, int]] = {}
    for plate, cid in stock:
        length = len(str(plate))
        cid_n = int(cid)
        stock_cross.setdefault(length, {})
        stock_cross[length][cid_n] = stock_cross[length].get(cid_n, 0) + 1
    for (plate, cid), rows in grants.items():
        length = len(str(plate))
        cid_n = int(cid)
        grant_cross.setdefault(length, {})
        grant_cross[length][cid_n] = grant_cross[length].get(cid_n, 0) + len(rows)

    def _tree(cross: dict[int, dict[int, int]], total: int) -> dict:
        return {
            "total": total,
            "digits": [
                {
                    "n": n,
                    "count": sum(cats.values()),
                    "categories": [{"category_id": cid, "n": cats[cid]} for cid in sorted(cats)],
                }
                for n, cats in sorted(cross.items())
            ],
        }

    lengths = sorted(set(stock_digits) | set(grant_digits))
    cats = sorted(set(stock_cats) | set(grant_cats))
    stock_mix = _count_mix(
        [
            {"plate": plate, "category_id": cid, "plate_type": row.get("plate_type"), "date": None}
            for (plate, cid), row in stock.items()
        ],
        dated=False,
    )
    grant_event_rows = [row for rows in grants.values() for row in rows]
    grant_mix = _count_mix(grant_event_rows, dated=True)
    return {
        "stock_n": len(stock),
        "grant_n": grant_n,
        "grant_min": _iso(min(days)) if days else None,
        "grant_max": _iso(max(days)) if days else None,
        "on_both": sum(1 for key in stock if key in grants),
        "digits": [
            {"n": n, "stock": stock_digits.get(n, 0), "grants": grant_digits.get(n, 0)}
            for n in lengths
        ],
        "categories": [
            {"category_id": cid, "stock": stock_cats.get(cid, 0), "grants": grant_cats.get(cid, 0)}
            for cid in cats
        ],
        "tree": {"stock": _tree(stock_cross, len(stock)), "grants": _tree(grant_cross, grant_n)},
        "months": [
            {"year": year, "month": month, "n": months[(year, month)]}
            for year, month in sorted(months)
        ],
        "mix": {
            "years": grant_mix["years"],
            "stock": {key: stock_mix[key] for key in ("categories", "types", "patterns", "digits")},
            "grants": {key: grant_mix[key] for key in ("categories", "types", "patterns", "digits")},
        },
    }


def _iso(day: date | None) -> str | None:
    if day is None:
        return None
    return day.isoformat()


def _plate_sales(frame: pd.DataFrame) -> dict:
    """Highest auction sale for a plate number, any category."""
    if frame is None or frame.empty:
        return {}
    plate_col = "plate_number" if "plate_number" in frame.columns else "Plate number"
    date_col = "sale_date" if "sale_date" in frame.columns else "Transaction date"
    price_col = "sale_value" if "sale_value" in frame.columns else "sale_price"
    cat_col = "category_id" if "category_id" in frame.columns else "Category"
    if plate_col not in frame.columns:
        return {}
    best: dict[str, dict] = {}
    for raw in frame.to_dict(orient="records"):
        plate = _plate_cell(raw.get(plate_col))
        day = _date_cell(raw.get(date_col))
        try:
            price = int(raw.get(price_col))
        except (TypeError, ValueError):
            continue
        if plate is None or day is None:
            continue
        if cat_col == "category_id":
            try:
                cid = int(raw.get(cat_col))
            except (TypeError, ValueError):
                cid = None
        else:
            cid = _category_cell(raw.get(cat_col))
        key = str(plate)
        prev = best.get(key)
        if prev is None or price > int(prev["sale_value"]):
            best[key] = {"sale_value": price, "date": _iso(day), "category_id": cid}
    return best


def _signed_pct(before: int, after: int) -> int | None:
    if before == 0:
        return 0 if after == 0 else None
    return int(round((after - before) / before * 100))


def _complete_years(days: list[date]) -> list[int]:
    if not days:
        return []
    latest = max(days)
    years = sorted({day.year for day in days})
    return [year for year in years if latest >= date(year, 12, 31)]


def _years_on_file(days: list[date]) -> list[int]:
    return sorted({day.year for day in days})


def combination_sales() -> list[dict]:
    """Client combination list with the highest auction sale for each number."""
    from src.mulkiya.words import all_combos

    sales = _books().get("plate_sales") or {}
    return [{**combo, "sale": sales.get(combo["plate"])} for combo in all_combos()]


def move_story(
    *,
    months: list[int] | None = None,
    year_a: int | None = None,
    year_b: int | None = None,
    digits: list[int] | None = None,
    categories: list[int] | None = None,
    patterns: list[str] | None = None,
    plate_type: str | None = None,
) -> dict:
    """Transfer counts for the Transfer page. One row is one move."""
    from src.mulkiya.patterns import suggest_pattern
    from src.mulkiya.words import all_combos

    books = _books()
    rows = list(books.get("transfer_rows") or [])
    all_days = [row["date"] for row in rows if row.get("date")]
    complete = _complete_years(all_days)
    all_years = _years_on_file(all_days)
    chosen_months = sorted({int(m) for m in months}) if months else list(range(1, 13))
    for month in chosen_months:
        if month < 1 or month > 12:
            raise ValueError("month must be 1 to 12")
    if year_a is None or year_b is None:
        plot_years = list(all_years)
        year_a = all_years[0] if all_years else None
        year_b = all_years[-1] if all_years else None
    else:
        year_a = int(year_a)
        year_b = int(year_b)
        plot_years = [year for year in all_years if min(year_a, year_b) <= year <= max(year_a, year_b)]
    if not plot_years:
        plot_years = list(all_years)
    digit_set = {int(n) for n in digits} if digits else {3, 4, 5}
    if not digit_set <= {3, 4, 5}:
        raise ValueError("digits must be 3, 4, or 5")
    cat_set = {int(c) for c in categories} if categories else None
    pat_set = {str(p) for p in patterns} if patterns else None

    picked = []
    for row in rows:
        day = row.get("date")
        if day is None:
            continue
        plate = str(row["plate"])
        length = len(plate)
        if length not in digit_set:
            continue
        kind = str(plate_type or "").strip()
        if kind and kind != "all" and str(row.get("plate_type") or "") != kind:
            continue
        if cat_set is not None and int(row["category_id"]) not in cat_set:
            continue
        pattern = suggest_pattern(plate)
        if pat_set is not None and pattern not in pat_set:
            continue
        picked.append({**row, "plate": plate, "length": length, "suggest": pattern, "day": day})

    by_month: dict[tuple[int, int], int] = {}
    by_len: dict[tuple[int, int, int], int] = {}
    by_pat: dict[tuple[int, int, str], int] = {}
    for row in picked:
        key = (row["day"].year, row["day"].month)
        by_month[key] = by_month.get(key, 0) + 1
        len_key = (row["day"].year, row["day"].month, row["length"])
        by_len[len_key] = by_len.get(len_key, 0) + 1
        pat_key = (row["day"].year, row["day"].month, row["suggest"])
        by_pat[pat_key] = by_pat.get(pat_key, 0) + 1

    def count(year: int | None, month: int | None = None) -> int:
        if year is None:
            return 0
        if month is None:
            return sum(n for (y, _m), n in by_month.items() if y == year)
        return by_month.get((year, month), 0)

    month_rows = []
    for month in chosen_months:
        before = count(year_a, month)
        after = count(year_b, month)
        years = {str(year): count(year, month) for year in plot_years}
        high = max(years, key=lambda y: (years[y], -int(y))) if years else None
        low = min(years, key=lambda y: (years[y], int(y))) if years else None
        month_rows.append(
            {
                "month": month,
                "a": before,
                "b": after,
                "diff": after - before,
                "pct": _signed_pct(before, after),
                "years": years,
                "high_year": int(high) if high else None,
                "low_year": int(low) if low else None,
            }
        )
    ranked = [row for row in month_rows if row["pct"] is not None]
    ranked.sort(key=lambda row: (-abs(row["pct"]), -max(row["a"], row["b"]), row["month"]))
    headline = ranked[0] if ranked else (month_rows[0] if month_rows else None)
    sum_a = sum(row["a"] for row in month_rows)
    sum_b = sum(row["b"] for row in month_rows)

    span = []
    for month in range(1, 13):
        years = {str(year): count(year, month) for year in complete}
        if not years:
            span.append({"month": month, "years": {}, "high_year": None, "low_year": None})
            continue
        high = max(years, key=lambda y: (years[y], -int(y)))
        low = min(years, key=lambda y: (years[y], int(y)))
        span.append({"month": month, "years": years, "high_year": int(high), "low_year": int(low)})

    busy = None
    for year in complete:
        for month in range(1, 13):
            n = count(year, month)
            if busy is None or n > busy["n"] or (n == busy["n"] and (year, month) < (busy["year"], busy["month"])):
                busy = {"year": year, "month": month, "n": n}
    year_counts = {year: count(year) for year in complete}
    busiest_year = max(year_counts, key=lambda y: (year_counts[y], -y)) if year_counts else None
    q_a = sum(count(year_a, month) for month in (1, 2, 3))
    q_b = sum(count(year_b, month) for month in (1, 2, 3))
    prior = complete[-2] if len(complete) >= 2 else None
    latest = complete[-1] if complete else None

    digit_counts = {n: sum(1 for row in picked if row["length"] == n and row["day"].year in complete) for n in (3, 4, 5)}
    # Digit and pattern ranks use the filtered rows in complete years only.
    digit_winner = max(digit_counts, key=lambda n: (digit_counts[n], -n))
    pat_counts: dict[str, int] = {}
    for row in picked:
        if row["day"].year not in set(complete):
            continue
        pat_counts[row["suggest"]] = pat_counts.get(row["suggest"], 0) + 1
    pat_winner = max(pat_counts, key=lambda p: (pat_counts[p], p)) if pat_counts else None

    month_forecast = []
    for month in range(1, 13):
        vals = [count(year, month) for year in complete]
        month_forecast.append(round(sum(vals) / len(vals)) if vals else 0)
    next_year = sum(month_forecast)
    raw_year = round(sum(count(year) for year in complete) / len(complete)) if complete else 0
    if month_forecast and next_year != raw_year:
        gap = raw_year - next_year
        richest = max(range(12), key=lambda i: month_forecast[i])
        month_forecast[richest] = max(0, month_forecast[richest] + gap)
        next_year = sum(month_forecast)

    def slice_forecast(counter, keys) -> dict:
        out = {}
        for key in keys:
            per_month = []
            for month in range(1, 13):
                vals = [counter.get((year, month, key), 0) for year in complete]
                per_month.append(round(sum(vals) / len(vals)) if vals else 0)
            out[str(key)] = {"next_year": sum(per_month), "months": per_month}
        return out

    key_moves: dict[tuple, int] = {}
    for row in picked:
        key = (int(row["plate"]) if str(row["plate"]).isdigit() else row["plate"], int(row["category_id"]))
        key_moves[key] = key_moves.get(key, 0) + 1
    keyset = list(key_moves)
    stock = books["stock"]
    grants = books["grants"]
    auctions = books["auction"]
    overlap = {
        "transfer_keys": len(keyset),
        "on_stock": sum(1 for key in keyset if key in stock),
        "granted": sum(1 for key in keyset if key in grants),
        "auction": sum(1 for key in keyset if key in auctions),
        "none_of_three": sum(1 for key in keyset if key not in stock and key not in grants and key not in auctions),
    }
    move_counts: dict[int, int] = {}
    bars = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    for n in key_moves.values():
        if n >= 2:
            move_counts[n] = move_counts.get(n, 0) + 1
        bars[5 if n >= 5 else n] += 1
    plate_total = sum(bars.values()) or 1
    move_bars = [
        {
            "moves": key,
            "label": "5+" if key == 5 else str(key),
            "n": bars[key],
            "pct": int(round(100 * bars[key] / plate_total)),
        }
        for key in (1, 2, 3, 4, 5)
    ]

    sales = books.get("plate_sales") or {}
    transferred = {str(row["plate"]) for row in picked}
    combo_lengths = {int(n) for n in digits} if digits else None
    words = []
    for combo in all_combos():
        if combo_lengths is not None and len(combo["plate"]) not in combo_lengths:
            continue
        words.append(
            {
                "plate": combo["plate"],
                "word": combo["word"],
                "group": combo["group"],
                "in_transfers": combo["plate"] in transferred,
                "sale": sales.get(combo["plate"]),
            }
        )

    return {
        "complete_years": complete,
        "plot_years": plot_years,
        "year_a": year_a,
        "year_b": year_b,
        "partial_year": max(all_days).year if all_days and max(all_days).year not in complete else None,
        "headline": headline,
        "period": {"a": sum_a, "b": sum_b, "diff": sum_b - sum_a, "pct": _signed_pct(sum_a, sum_b), "months": chosen_months},
        "growth": month_rows,
        "month_span": span,
        "busiest_month": busy,
        "busiest_year": {"year": busiest_year, "n": year_counts[busiest_year]} if busiest_year is not None else None,
        "year_totals": [{"year": year, "n": year_counts[year]} for year in complete],
        "vs_prior": {
            "year": latest,
            "prior": prior,
            "n": year_counts.get(latest, 0) if latest else 0,
            "prior_n": year_counts.get(prior, 0) if prior else 0,
            "pct": _signed_pct(year_counts.get(prior, 0), year_counts.get(latest, 0)) if prior and latest else None,
            "finished_total": sum(year_counts.values()),
        },
        "quarter": {"a": q_a, "b": q_b, "pct": _signed_pct(q_a, q_b)},
        "digits": {"counts": {str(n): digit_counts[n] for n in (3, 4, 5)}, "top": digit_winner},
        "patterns": {"counts": pat_counts, "top": pat_winner},
        "mix": _count_mix(
            [
                {
                    "plate": row["plate"],
                    "category_id": row["category_id"],
                    "plate_type": row.get("plate_type"),
                    "date": row["day"],
                }
                for row in picked
            ],
            dated=True,
        ),
        "forecast": {
            "next_year": next_year,
            "months": month_forecast,
            "ghost_year": (complete[-1] + 1) if complete else None,
            "note": "average of the finished years, rounded",
            "by_pattern": slice_forecast(by_pat, sorted({row["suggest"] for row in picked})),
            "by_digits": slice_forecast(by_len, [3, 4, 5]),
        },
        "overlap": overlap,
        "by_moves": [{"moves": n, "n": move_counts[n]} for n in sorted(move_counts)],
        "move_bars": move_bars,
        "words": words,
        "as_of": max(all_days).isoformat() if all_days else None,
    }
