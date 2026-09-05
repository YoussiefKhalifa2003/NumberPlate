"""Shared sold / unsold filters. HTTP routes and the assistant both call these."""

from __future__ import annotations

import pandas as pd

from .dashboard import filter_sales

SOLD_CHANNELS = ("live", "electronic")
SOLD_PATTERNS = ("repdigit", "palindrome", "round", "paired")
KINDS = ("private", "classic", "motorcycle")


class QueryError(ValueError):
    pass


def sold_query(
    sold: pd.DataFrame,
    *,
    plate_type: str = "private",
    digits: int | None = None,
    category_id: int | None = None,
    channel: str = "",
    pattern: str = "",
    q: str = "",
    auction: str = "",
    year: str = "",
    sort: str = "date",
) -> pd.DataFrame:
    """Filter the sold book. Exact plate match on q. Does not paginate."""
    if channel and channel not in SOLD_CHANNELS:
        raise QueryError("Channel must be live or electronic")
    if pattern and pattern not in SOLD_PATTERNS:
        raise QueryError("Unknown pattern")
    if plate_type not in KINDS:
        raise QueryError("Kind must be private, classic, or motorcycle")
    view = sold[sold["plate_type"] == plate_type]
    if digits:
        view = view[view["n_digits"] == int(digits)]
    if category_id is not None and plate_type == "private":
        view = view[view["category_id"] == int(category_id)]
    if channel or pattern:
        view = filter_sales(view, channel=channel or None, pattern=pattern or None)
    q_s = str(q or "").strip()
    if q_s.isdigit():
        view = view[view["plate_number"] == int(q_s)]
    auction_s = str(auction or "").strip()
    if auction_s.isdigit() and "auction_number" in view.columns:
        view = view[view["auction_number"] == int(auction_s)]
    year_s = str(year or "").strip()
    if len(year_s) == 4 and year_s.isdigit():
        view = view[view["sale_date"].dt.year == int(year_s)]
    if sort == "price":
        view = view.sort_values("sale_value", ascending=False)
    else:
        view = view.sort_values("sale_date", ascending=False)
    return view


def available_query(
    inv: pd.DataFrame,
    *,
    plate_type: str = "private",
    digits: int | None = None,
    category_id: int | None = None,
    q: str = "",
) -> pd.DataFrame:
    """Filter unsold stock. Exact plate match on q. Does not paginate."""
    if plate_type not in KINDS:
        raise QueryError("Kind must be private, classic, or motorcycle")
    view = inv[inv["plate_type"] == plate_type].copy()
    if digits:
        view = view[view["n_digits"] == int(digits)]
    if category_id is not None and plate_type == "private":
        view = view[view["category_id"] == int(category_id)]
    q_s = str(q or "").strip()
    if q_s.isdigit():
        view = view[view["plate_number"] == int(q_s)]
    view = view[view["available_for_sale"] == 1]
    return view.sort_values(["n_digits", "plate_number"])
