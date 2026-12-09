"""Small, pure helpers for plate numbers, prices, counts and dates.

Pattern labels follow the plates desk so the two apps describe a plate the same way.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

UTC = timezone.utc


def now_utc() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    if " " in text and "T" not in text:
        text = text.replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        try:
            dt = datetime.fromisoformat(text[:19])
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


# ---------- numbers ----------

def clean_number(raw) -> str:
    """Digits only. '12 345' -> '12345'. Anything else -> ''."""
    text = re.sub(r"\s+", "", str(raw or ""))
    return text if text.isdigit() else ""


def pattern_signature(number: str) -> str:
    """Registry-style template, same as the desk: 60000 -> X0000, 20006 -> X000Y."""
    letters = "XYZKWV"
    mapping: dict[str, str] = {}
    out: list[str] = []
    for ch in number:
        if ch == "0":
            out.append("0")
            continue
        if ch not in mapping:
            mapping[ch] = letters[len(mapping)] if len(mapping) < len(letters) else chr(65 + len(mapping))
        out.append(mapping[ch])
    return "".join(out)


def _max_run(s: str) -> int:
    if not s:
        return 0
    best = run = 1
    for i in range(1, len(s)):
        run = run + 1 if s[i] == s[i - 1] else 1
        best = max(best, run)
    return best


def _monotonic(s: str, step: int) -> bool:
    if len(s) < 3:
        return False
    return all(ord(s[i + 1]) - ord(s[i]) == step for i in range(len(s) - 1))


PATTERN_FAMILIES = (
    "repdigit",
    "round",
    "year",
    "palindrome",
    "paired",
    "alternating",
    "sequence",
    "run",
    "other",
)

PATTERN_LABELS = {
    "repdigit": "Same digit",
    "round": "Round",
    "year": "Year",
    "palindrome": "Mirror",
    "paired": "Pairs",
    "alternating": "Alternating",
    "sequence": "Sequence",
    "run": "Triple run",
    "other": "Other",
}


def pattern_family(number: str) -> str:
    """One label per plate, in the desk's order of priority."""
    s = clean_number(number)
    n = len(s)
    if not s:
        return "other"
    if n >= 2 and len(set(s)) == 1:
        return "repdigit"
    trailing = len(s) - len(s.rstrip("0"))
    if trailing >= 3:
        return "round"
    if n == 4 and 1950 <= int(s) <= 2030:
        return "year"
    if n >= 3 and s == s[::-1]:
        return "palindrome"
    if n == 4 and s[0] == s[1] and s[2] == s[3] and s[0] != s[2]:
        return "paired"
    if n == 4 and s[0] == s[2] and s[1] == s[3] and s[0] != s[1]:
        return "alternating"
    if _monotonic(s, 1) or _monotonic(s, -1):
        return "sequence"
    if _max_run(s) >= 3:
        return "run"
    return "other"


# ---------- money and counts ----------

_HIDDEN_PRICE = re.compile(r"price\s+hidden|call\s+for\s+price|price\s+on\s+request|on\s+request|ask\s+for\s+price|negotiable", re.I)


def is_hidden_price(text: str | None) -> bool:
    """'Price hidden', 'Call For Price', 'Price on request'... the seller shows no number."""
    return bool(text and _HIDDEN_PRICE.search(str(text)))

_PRICE_RE = re.compile(r"(?:AED|Dhs?|درهم)\s*([\d][\d,\.]*)", re.I)


def parse_price(text: str | None) -> int | None:
    """'AED 16,500' -> 16500. 'Call For Price' -> None."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        value = int(text)
        return value if value > 0 else None
    m = _PRICE_RE.search(str(text))
    raw = m.group(1) if m else str(text)
    digits = re.sub(r"[^\d]", "", raw.split(".")[0])
    if not digits:
        return None
    value = int(digits)
    return value if value > 0 else None


def parse_count(text: str | None) -> int | None:
    """'16.8K' -> 16800, '508.7K' -> 508700, '1.2M' -> 1200000, '950' -> 950."""
    if text is None:
        return None
    m = re.search(r"([\d][\d,]*(?:\.\d+)?)\s*([KkMm]?)", str(text))
    if not m:
        return None
    number = float(m.group(1).replace(",", ""))
    suffix = m.group(2).lower()
    if suffix == "k":
        number *= 1_000
    elif suffix == "m":
        number *= 1_000_000
    return int(round(number))


# ---------- dates ----------

_REL_RE = re.compile(r"(\d+|an?|one)\s+(second|minute|min|hour|day|week|month|year)s?\s+ago", re.I)
_UNIT_SECONDS = {
    "second": 1,
    "minute": 60,
    "min": 60,
    "hour": 3600,
    "day": 86400,
    "week": 7 * 86400,
    "month": 30 * 86400,
    "year": 365 * 86400,
}


def parse_relative(text: str | None, now: datetime | None = None) -> datetime | None:
    """'4 minutes ago' -> now - 4 min. 'just now' -> now."""
    if not text:
        return None
    now = now or now_utc()
    low = str(text).strip().lower()
    if low in ("just now", "now", "moments ago", "a moment ago"):
        return now
    m = _REL_RE.search(low)
    if not m:
        return None
    qty_raw = m.group(1)
    qty = 1 if qty_raw in ("a", "an", "one") else int(qty_raw)
    return now - timedelta(seconds=qty * _UNIT_SECONDS[m.group(2)])


_MONTHS = {
    name: i
    for i, names in enumerate(
        [
            ("jan", "january"),
            ("feb", "february"),
            ("mar", "march"),
            ("apr", "april"),
            ("may",),
            ("jun", "june"),
            ("jul", "july"),
            ("aug", "august"),
            ("sep", "sept", "september"),
            ("oct", "october"),
            ("nov", "november"),
            ("dec", "december"),
        ],
        start=1,
    )
    for name in names
}


def parse_day_month_year(text: str | None) -> date | None:
    """'8 September 2026' -> date(2026, 9, 8)."""
    if not text:
        return None
    m = re.search(r"(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})", str(text))
    if not m:
        return None
    month = _MONTHS.get(m.group(2).lower())
    if not month:
        return None
    try:
        return date(int(m.group(3)), month, int(m.group(1)))
    except ValueError:
        return None


def from_unix(value) -> datetime | None:
    try:
        stamp = int(value)
    except (TypeError, ValueError):
        return None
    if stamp < 1_400_000_000 or stamp > 4_000_000_000:
        return None
    dt = datetime.fromtimestamp(stamp, UTC)
    if dt > now_utc() + timedelta(days=1):
        return None
    return dt


def short_money(value: int | None) -> str:
    if value is None:
        return "—"
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M".replace(".0M", "M")
    if value >= 10_000:
        return f"{round(value / 1000):.0f}k"
    if value >= 1_000:
        return f"{value / 1000:.1f}k".replace(".0k", "k")
    return str(value)
