"""Ownership price = average of matching auction sales × multiplier%. Not LightGBM."""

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
    multiplier_pct: int | None = None,
    as_of: str | date | None = None,
    settings: dict | None = None,
    categories: list[int] | None = None,
    across_categories: bool = False,
    include_rows: bool = True,
    match: bool = True,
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
    year_options = [int(x) for x in (cfg.get("year_options") or [])]
    if year_options and lookback not in year_options:
        raise QuoteError("years are not in the admin list")
    try:
        pct = int(multiplier_pct if multiplier_pct is not None else cfg["multiplier_pct"])
    except (TypeError, ValueError) as exc:
        raise QuoteError("percentage must be a number") from exc
    percent_options = [int(x) for x in (cfg.get("percent_options") or [])]
    if percent_options and pct not in percent_options:
        raise QuoteError("percentage is not in the admin list")
    day = _as_of(as_of)
    length = len(n)
    if not match:
        return {
            "plate": n,
            "category_id": cid,
            "pattern": pat,
            "suggested_pattern": suggest_pattern(n),
            "years": lookback,
            "as_of": day.isoformat(),
            "n": 0,
            "multiplier_pct": pct,
            "n_digits": length,
            "across_categories": bool(across_categories),
            "source": "auction",
            "empty": True,
            "average": None,
            "price": None,
            "rows": [],
            "remark": "no_sale",
        }
    own = matching_sales(
        category_id=cid,
        pattern=pat,
        years=lookback,
        as_of=day,
        categories=[cid],
        n_digits=length,
    )
    used_across = False
    rows = own
    if not rows and across_categories:
        if categories is not None:
            pool = sorted({int(c) for c in categories})
            if not pool:
                raise QuoteError("category is required")
        else:
            pool = list(cats)
        rows = matching_sales(
            category_id=cid,
            pattern=pat,
            years=lookback,
            as_of=day,
            categories=pool,
            n_digits=length,
        )
        used_across = bool(rows)
    n_sales = len(rows)
    base = {
        "plate": n,
        "category_id": cid,
        "pattern": pat,
        "suggested_pattern": suggest_pattern(n),
        "years": lookback,
        "as_of": day.isoformat(),
        "n": n_sales,
        "multiplier_pct": pct,
        "n_digits": length,
        "across_categories": bool(across_categories),
        "source": "auction",
    }
    if n_sales == 0:
        return {
            **base,
            "empty": True,
            "average": None,
            "price": None,
            "rows": [],
            "remark": "no_sale",
        }
    total = sum(int(r["sale_price"]) for r in rows)
    average = int(round(total / n_sales))
    price = int(round(average * (pct / 100.0)))
    return {
        **base,
        "empty": False,
        "average": average,
        "price": price,
        "rows": rows if include_rows else [],
        "remark": "across" if used_across else None,
    }
