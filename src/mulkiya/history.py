"""Auction sales for the ownership formula. Not sample JSON, not LightGBM."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pandas as pd

from src.clean import DATA_DIR

from .patterns import PATTERNS, attach_pattern_family, suggest_pattern

_override: list[dict] | None = None
_auction_rows: list[dict] | None = None


def reset_sales() -> None:
    """Drop injected rows and the auction cache. Tests call this on teardown."""
    global _override, _auction_rows
    _override = None
    _auction_rows = None


def use_sales(rows: list[dict] | None) -> None:
    """Tests: inject auction-shaped rows. Pass None to read the sold book again."""
    global _override, _auction_rows
    _override = None if rows is None else [dict(r) for r in rows]
    _auction_rows = None


def _parse_day(raw) -> date:
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    return pd.Timestamp(raw).date()


def _plate_text(value) -> str:
    try:
        return str(int(str(value).strip()))
    except (TypeError, ValueError):
        return str(value or "").strip()


def _from_auction() -> list[dict]:
    path = DATA_DIR / "sold.parquet"
    if not path.exists():
        return []
    df = pd.read_parquet(path)
    if df is None or df.empty:
        return []
    df = attach_pattern_family(df)
    out: list[dict] = []
    for row in df.itertuples(index=False):
        plate = _plate_text(getattr(row, "plate_number", ""))
        if not plate or not plate.isdigit():
            continue
        try:
            cid = int(getattr(row, "category_id"))
            price = int(round(float(getattr(row, "sale_value"))))
            day = _parse_day(getattr(row, "sale_date"))
        except (TypeError, ValueError):
            continue
        if price <= 0:
            continue
        pat = str(getattr(row, "pattern_family", "") or suggest_pattern(plate))
        if pat not in PATTERNS:
            pat = "other"
        kind = str(getattr(row, "plate_type", "") or "private").strip().lower() or "private"
        out.append(
            {
                "plate": plate,
                "category_id": cid,
                "pattern": pat,
                "plate_type": kind,
                "sale_price": price,
                "sale_date": day.isoformat(),
                "n_digits": len(plate),
                "source": "auction",
            }
        )
    return out


def load_sales() -> list[dict]:
    if _override is not None:
        return list(_override)
    global _auction_rows
    if _auction_rows is None:
        _auction_rows = _from_auction()
    return list(_auction_rows)


def matching_sales(
    *,
    category_id: int,
    pattern: str,
    years: int,
    as_of: date | None = None,
    categories: list[int] | None = None,
    n_digits: int | None = None,
) -> list[dict]:
    today = as_of or date.today()
    start = today - timedelta(days=int(years) * 365)
    if categories is not None:
        allowed = {int(c) for c in categories}
    else:
        allowed = {int(category_id)}
    want_len = int(n_digits) if n_digits else None
    want_pat = str(pattern)
    hit = []
    for row in load_sales():
        if int(row["category_id"]) not in allowed:
            continue
        if str(row.get("pattern") or "") != want_pat:
            continue
        row_len = int(row.get("n_digits") or len(_plate_text(row.get("plate") or "")))
        if want_len is not None and row_len != want_len:
            continue
        day = _parse_day(row["sale_date"])
        if day < start or day > today:
            continue
        hit.append(row)
    hit.sort(key=lambda r: r["sale_date"], reverse=True)
    return hit
