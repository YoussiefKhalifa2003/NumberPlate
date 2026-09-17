"""Ownership price = average of matching sample sales × multiplier%. Not LightGBM."""

from __future__ import annotations

from datetime import date

from .history import matching_sales
from .patterns import PATTERNS, suggest_pattern
from .settings import MAX_YEARS, MIN_YEARS, allowed_categories, load_settings


class QuoteError(ValueError):
    pass


def _as_of(raw: str | date | None) -> date:
    if raw is None:
        return date.today()
    if isinstance(raw, date):
        return raw
    return date.fromisoformat(str(raw)[:10])


def quote_price(
    *,
    plate: str,
    category_id: int,
    pattern: str | None = None,
    years: int | None = None,
    as_of: str | date | None = None,
    settings: dict | None = None,
) -> dict:
    cfg = settings if settings is not None else load_settings()
    cats = allowed_categories(cfg)
    try:
        cid = int(category_id)
    except (TypeError, ValueError) as exc:
        raise QuoteError("category is required") from exc
    if cid not in cats:
        raise QuoteError("this category is not in the ownership service")
    n = str(plate or "").strip()
    if not n.isdigit() or not (1 <= len(n) <= 6):
        raise QuoteError("plate must be 1 to 6 digits")
    pat = str(pattern or "").strip() or suggest_pattern(n)
    if pat not in PATTERNS:
        raise QuoteError("unknown pattern")
    try:
        lookback = int(years if years is not None else cfg["default_years"])
    except (TypeError, ValueError) as exc:
        raise QuoteError("years must be a number") from exc
    lo = int(cfg.get("years_min") or MIN_YEARS)
    hi = int(cfg.get("years_max") or MAX_YEARS)
    if lookback < lo or lookback > hi:
        raise QuoteError(f"years must be between {lo} and {hi}")
    day = _as_of(as_of)
    rows = matching_sales(category_id=cid, pattern=pat, years=lookback, as_of=day)
    pct = int(cfg["multiplier_pct"])
    n_sales = len(rows)
    if n_sales == 0:
        return {
            "empty": True,
            "plate": n,
            "category_id": cid,
            "pattern": pat,
            "suggested_pattern": suggest_pattern(n),
            "years": lookback,
            "as_of": day.isoformat(),
            "n": 0,
            "average": None,
            "multiplier_pct": pct,
            "price": None,
            "rows": [],
            "source": "sample",
        }
    total = sum(int(r["sale_price"]) for r in rows)
    average = int(round(total / n_sales))
    price = int(round(average * (pct / 100.0)))
    return {
        "empty": False,
        "plate": n,
        "category_id": cid,
        "pattern": pat,
        "suggested_pattern": suggest_pattern(n),
        "years": lookback,
        "as_of": day.isoformat(),
        "n": n_sales,
        "average": average,
        "multiplier_pct": pct,
        "price": price,
        "rows": rows,
        "source": "sample",
    }
