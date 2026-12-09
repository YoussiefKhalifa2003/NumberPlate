"""What an agent reads from a site, and the checks that keep only real Abu Dhabi plates.

An agent produces RawListing objects. validate() turns each one into a clean row for the
database, or returns the reason it was kept out. Nothing about the seller is ever read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

from .plates import clean_number, iso, pattern_family, pattern_signature

PLATE_TYPES = ("private", "classic", "motorcycle")

# Abu Dhabi private plate categories (the desk knows 1-23 and 50).
AD_CATEGORIES = {str(i) for i in range(1, 24)} | {"50"}
HIDDEN_CODES = {"", "?", "@", "_", "-", "x", "none", "null", "undefined"}

MIN_PRICE = 100
MAX_PRICE = 500_000_000

REASONS = {
    "not_abu_dhabi": "Not an Abu Dhabi plate",
    "category_hidden": "Seller hid the category",
    "unknown_category": "Category is not an Abu Dhabi one",
    "bad_number": "Number is not 1 to 5 digits",
    "bad_price": "Price looks wrong",
    "bad_type": "Unknown plate type",
}

SITE_LABELS = {
    "licenseplate": "licenseplate.ae",
    "xplate": "xplate.com",
    "buyanycar": "buyanycar.com",
    "autotraders": "autotraders.ae",
    "luxuryplates": "luxuryplates.ae",
}


@dataclass
class RawListing:
    site: str
    site_id: str
    url: str
    city: str  # what the site says, e.g. "Abu Dhabi" or the slug "abu-dhabi"
    plate_type: str  # private | classic | motorcycle
    code: str | None  # category code as shown on the site
    number: str
    price: int | None = None
    call_for_price: bool = False
    views: int | None = None
    listed_at: datetime | None = None  # first listed, when the site says so
    bumped_at: datetime | None = None  # last pushed to the top, when the site says so
    featured: bool = False
    extra: dict = field(default_factory=dict)


def is_abu_dhabi(city: str | None) -> bool:
    flat = re.sub(r"[^a-z]", "", (city or "").lower())
    return flat.startswith("abudhabi") or flat in ("ad", "auh")


def validate(raw: RawListing) -> tuple[dict | None, str | None]:
    """Return (clean row, None) or (None, reason key)."""
    if not is_abu_dhabi(raw.city):
        return None, "not_abu_dhabi"
    if raw.plate_type not in PLATE_TYPES:
        return None, "bad_type"
    number = clean_number(raw.number)
    if not number or len(number) > 5 or number.startswith("0"):
        return None, "bad_number"
    code = (raw.code or "").strip()
    if raw.plate_type == "private":
        if code.lower() in HIDDEN_CODES:
            return None, "category_hidden"
        code = code.lstrip("0") or code
        if code not in AD_CATEGORIES:
            return None, "unknown_category"
        category = code
    elif raw.plate_type == "classic":
        category = "classic"
    else:
        category = "motorcycle"
    price = raw.price
    if price is not None and not (MIN_PRICE <= price <= MAX_PRICE):
        return None, "bad_price"
    if price is None and not raw.call_for_price:
        return None, "bad_price"
    row = {
        "site": raw.site,
        "site_id": str(raw.site_id),
        "url": raw.url,
        "plate_type": raw.plate_type,
        "category": category,
        "code": code if raw.plate_type != "private" else category,
        "number": number,
        "digits": len(number),
        "pattern": pattern_signature(number),
        "family": pattern_family(number),
        "plate_key": f"{raw.plate_type}:{category}:{number}",
        "price": price,
        "call_for_price": 1 if price is None else 0,
        "views": raw.views,
        "listed_at": iso(raw.listed_at),
        "bumped_at": iso(raw.bumped_at),
        "featured": 1 if raw.featured else 0,
    }
    return row, None
