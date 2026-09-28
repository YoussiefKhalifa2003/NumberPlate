"""Plate-level auction model for ownership evaluation. Real sold book, not sample JSON.

Used only when Across categories is on. Same-category sales stay on the
comparable mean, or empty when that category has no sale. Tests can inject a
function or turn the model off.
"""

from __future__ import annotations

from collections.abc import Callable

from .pricing import quote_price

_override: Callable[..., int | None] | None | bool = None
_art = None
_sold = None
_inv = None


def reset_model() -> None:
    global _override, _art, _sold, _inv
    _override = None
    _art = None
    _sold = None
    _inv = None


def use_model(fn: Callable[..., int | None] | None | bool) -> None:
    """Tests: pass False to keep the comparable mean, or a function (plate, category_id, plate_type) -> AED."""
    global _override, _art, _sold, _inv
    _override = fn
    _art = None
    _sold = None
    _inv = None


def _load() -> tuple:
    global _art, _sold, _inv
    if _art is None:
        from src.predict import load_artifacts

        _art, _sold, _inv = load_artifacts()
    return _art, _sold, _inv


def model_mid(
    plate: str,
    category_id: int,
    plate_type: str = "private",
) -> int | None:
    """Auction-model mid for this plate. None if the model is off or cannot price it."""
    if _override is False:
        return None
    if callable(_override):
        try:
            raw = _override(plate, int(category_id), plate_type or "private")
        except TypeError:
            raw = _override(plate, int(category_id))
        if raw is None:
            return None
        try:
            mid = int(round(float(raw)))
        except (TypeError, ValueError):
            return None
        return mid if mid > 0 else None
    try:
        from src.predict import estimate_price

        art, sold, inv = _load()
        out = estimate_price(
            plate,
            plate_type or "private",
            int(category_id),
            art=art,
            sold=sold,
            inv=inv,
        )
        mid = int(out.get("mid") or 0)
        return mid if mid > 0 else None
    except Exception:
        return None


def priced_quote(
    *,
    plate: str,
    category_id: int,
    plate_type: str = "private",
    pattern: str | None = None,
    years: int | None = None,
    multiplier_pct: int | None = None,
    as_of: str | None = None,
    settings: dict | None = None,
    categories: list[int] | None = None,
    across_categories: bool = False,
    include_rows: bool = True,
) -> dict:
    """Same-category sales only, unless Across categories is on.

    Off: previous sales in that category, or an honest empty row.
    On: other-category sales, then the auction model if it can price the plate.
    """
    args = dict(
        plate=plate,
        category_id=category_id,
        pattern=pattern,
        years=years,
        multiplier_pct=multiplier_pct,
        as_of=as_of,
        settings=settings,
        categories=categories,
        across_categories=across_categories,
        include_rows=include_rows,
    )
    hist = quote_price(**args)
    if not across_categories or _override is False:
        return hist
    mid = model_mid(hist["plate"], int(hist["category_id"]), plate_type or "private")
    if mid is None:
        return hist
    pct = int(hist["multiplier_pct"])
    return {
        **hist,
        "empty": False,
        "average": mid,
        "price": int(round(mid * (pct / 100.0))),
        "source": "model",
        "remark": "model",
    }
