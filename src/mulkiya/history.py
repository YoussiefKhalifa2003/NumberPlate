"""Sample sales for the ownership formula. Never the auction parquet."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from .patterns import PATTERNS
from .store import SALES_NAME, read_json


def _parse_day(raw: str) -> date:
    return datetime.strptime(str(raw)[:10], "%Y-%m-%d").date()


def load_sales() -> list[dict]:
    rows = read_json(SALES_NAME, [])
    out = []
    if not isinstance(rows, list):
        return out
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            cid = int(row["category_id"])
            price = int(row["sale_price"])
            pattern = str(row.get("pattern") or "other")
            day = _parse_day(row["sale_date"])
        except (KeyError, TypeError, ValueError):
            continue
        if pattern not in PATTERNS:
            pattern = "other"
        if price <= 0:
            continue
        out.append(
            {
                "plate": str(row.get("plate") or ""),
                "category_id": cid,
                "pattern": pattern,
                "plate_type": str(row.get("plate_type") or "private"),
                "sale_price": price,
                "sale_date": day.isoformat(),
                "source": "sample",
            }
        )
    return out


def matching_sales(
    *,
    category_id: int,
    pattern: str,
    years: int,
    as_of: date | None = None,
    categories: list[int] | None = None,
) -> list[dict]:
    today = as_of or date.today()
    start = today - timedelta(days=int(years) * 365)
    if categories is not None:
        allowed = {int(c) for c in categories}
    else:
        allowed = {int(category_id)}
    hit = []
    for row in load_sales():
        if int(row["category_id"]) not in allowed:
            continue
        if str(row["pattern"]) != str(pattern):
            continue
        day = _parse_day(row["sale_date"])
        if day < start or day > today:
            continue
        hit.append(row)
    hit.sort(key=lambda r: r["sale_date"], reverse=True)
    return hit
