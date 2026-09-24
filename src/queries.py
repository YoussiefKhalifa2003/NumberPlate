"""Shared sold / unsold filters. HTTP routes and the assistant both call these."""

from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

from .dashboard import filter_sales

SOLD_CHANNELS = ("live", "electronic")
SOLD_PATTERNS = ("repdigit", "palindrome", "round", "paired")
KINDS = ("private", "classic", "motorcycle")
KIND_FILTERS = (*KINDS, "all")
_KIND_ORDER = {"private": 0, "classic": 1, "motorcycle": 2}


class QueryError(ValueError):
    pass


def _kind_rank(view: pd.DataFrame) -> pd.Series:
    return view["plate_type"].map(_KIND_ORDER).fillna(9)


def _mix_seed(*parts) -> int:
    raw = "|".join("" if p is None else str(p) for p in parts)
    return int(hashlib.md5(raw.encode("utf-8")).hexdigest()[:8], 16)


def _deal_kinds(view: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Mix kinds without a Private/Classic/Motorcycle stripe. Order inside each kind stays as sorted."""
    if view.empty or "plate_type" not in view.columns:
        return view
    decks = [view.index[view["plate_type"] == kind].to_numpy() for kind in KINDS]
    decks = [d for d in decks if len(d)]
    if len(decks) <= 1:
        return view
    rng = np.random.default_rng(_mix_seed(seed, "deal"))
    pos = [0] * len(decks)
    sizes = [len(d) for d in decks]
    live = list(range(len(decks)))
    order = np.empty(sum(sizes), dtype=decks[0].dtype)
    k = 0
    while live:
        j = int(rng.integers(0, len(live)))
        i = live[j]
        order[k] = decks[i][pos[i]]
        k += 1
        pos[i] += 1
        if pos[i] >= sizes[i]:
            live.pop(j)
    return view.loc[order]

SOLD_CHANNELS = ("live", "electronic")
SOLD_PATTERNS = ("repdigit", "palindrome", "round", "paired")
KINDS = ("private", "classic", "motorcycle")
KIND_FILTERS = (*KINDS, "all")
_KIND_ORDER = {"private": 0, "classic": 1, "motorcycle": 2}


class QueryError(ValueError):
    pass


def _kind_rank(view: pd.DataFrame) -> pd.Series:
    return view["plate_type"].map(_KIND_ORDER).fillna(9)


def sold_query(
    sold: pd.DataFrame,
    *,
    plate_type: str = "all",
    digits: int | None = None,
    category_id: int | None = None,
    channel: str = "",
    pattern: str = "",
    q: str = "",
    auction: str = "",
    year: str = "",
    sort: str = "date",
    mix: bool = True,
) -> pd.DataFrame:
    """Filter the sold book. Exact plate match on q. Does not paginate."""
    if channel and channel not in SOLD_CHANNELS:
        raise QueryError("Channel must be live or electronic")
    if pattern and pattern not in SOLD_PATTERNS:
        raise QueryError("Unknown pattern")
    if plate_type not in KIND_FILTERS:
        raise QueryError("Kind must be private, classic, motorcycle, or all")
    view = sold if plate_type == "all" else sold[sold["plate_type"] == plate_type]
    if digits:
        view = view[view["n_digits"] == int(digits)]
    if category_id is not None and plate_type in ("private", "all"):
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
    ranked = view.copy()
    ranked["_kind_i"] = _kind_rank(ranked)
    if "auction_number" in ranked.columns:
        ranked["_auc"] = pd.to_numeric(ranked["auction_number"], errors="coerce").fillna(-1)
    else:
        ranked["_auc"] = -1
    if sort == "price":
        ranked = ranked.sort_values(["sale_value", "sale_date", "_kind_i"], ascending=[False, False, True])
    else:
        ranked = ranked.sort_values(
            ["sale_date", "_auc", "_kind_i", "sale_value"],
            ascending=[False, False, True, False],
        )
    ranked = ranked.drop(columns=["_kind_i", "_auc"])
    if plate_type == "all" and mix:
        ranked = _deal_kinds(
            ranked,
            _mix_seed(digits, category_id, channel, pattern, q, auction, year, sort),
        )
    return ranked


UNSOLD_PATTERNS = (
    "repdigit",
    "palindrome",
    "round",
    "sequence",
    "paired",
    "year",
    "run",
    "other",
)


def available_query(
    inv: pd.DataFrame,
    *,
    plate_type: str = "all",
    digits: int | None = None,
    category_id: int | None = None,
    pattern: str = "",
    q: str = "",
) -> pd.DataFrame:
    """Filter unsold stock. Exact plate match on q. Does not paginate."""
    if plate_type not in KIND_FILTERS:
        raise QueryError("Kind must be private, classic, motorcycle, or all")
    view = (inv if plate_type == "all" else inv[inv["plate_type"] == plate_type]).copy()
    if digits:
        view = view[view["n_digits"] == int(digits)]
    if category_id is not None and plate_type in ("private", "all"):
        view = view[view["category_id"] == int(category_id)]
    pat = str(pattern or "").strip()
    if pat:
        if pat not in UNSOLD_PATTERNS:
            raise QueryError("Unknown pattern")
        from src.mulkiya.patterns import suggest_pattern

        view = view[view["plate_number"].map(lambda n: suggest_pattern(n) == pat)]
    q_s = str(q or "").strip()
    if q_s.isdigit():
        view = view[view["plate_number"] == int(q_s)]
    view = view[view["available_for_sale"] == 1]
    if plate_type == "all":
        ranked = view.copy()
        ranked["_kind_i"] = ranked["plate_type"].map(_KIND_ORDER).fillna(9)
        view = ranked.sort_values(["n_digits", "plate_number", "_kind_i"]).drop(columns=["_kind_i"])
    else:
        view = view.sort_values(["n_digits", "plate_number"])
    return view
