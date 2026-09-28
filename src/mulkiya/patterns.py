"""Pattern names for mulkiya. Same list as auction strategy, plus other."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.features import extract_number_features
from src.mulkiya.words import COMBOS, plate_combo

PATTERNS = (
    "combination",
    "palindrome",
    "repdigit",
    "round",
    "sequence",
    "paired",
    "alternating",
    "year",
    "run",
    "other",
)

_COMBO_PLATES = {plate for plate, _, _ in COMBOS}


def suggest_pattern(number) -> str:
    """Best single label from the digits. Applicant may override."""
    try:
        feats = extract_number_features(number)
    except Exception:
        return "other"
    if plate_combo(str(feats.get("plate_display") or number or "")):
        return "combination"
    if feats["is_repdigit"]:
        return "repdigit"
    if int(feats["trailing_zeros"] or 0) >= 3:
        return "round"
    if feats["is_year"]:
        return "year"
    if feats["is_palindrome"] and int(feats["n_digits"] or 0) >= 3:
        return "palindrome"
    if feats["is_aabb"]:
        return "paired"
    if feats["is_abab"]:
        return "alternating"
    if feats["is_ascending"] or feats["is_descending"]:
        return "sequence"
    if int(feats["max_run"] or 0) >= 3:
        return "run"
    return "other"


def _plate_text(value) -> str:
    try:
        return str(int(str(value).strip()))
    except (TypeError, ValueError):
        return ""


def _max_run(s: str) -> int:
    if not s:
        return 0
    best = run = 1
    for i in range(1, len(s)):
        if s[i] == s[i - 1]:
            run += 1
            if run > best:
                best = run
        else:
            run = 1
    return best


def _monotonic(s: str, step: int) -> bool:
    n = len(s)
    if n < 3:
        return False
    for i in range(n - 1):
        if ord(s[i + 1]) - ord(s[i]) != step:
            return False
    return True


def pattern_family_series(plates: pd.Series) -> pd.Series:
    """Same labels as suggest_pattern, vectorized for a column of plate numbers."""
    text = plates.map(_plate_text)
    raw = text.to_numpy(dtype=object)
    n = pd.Series([len(s) for s in raw], index=plates.index)
    n4 = n.eq(4)
    a = text.str[0]
    b = text.str[1]
    c = text.str[2]
    d = text.str[3]
    nums = pd.to_numeric(text, errors="coerce")
    stripped = text.str.rstrip("0")
    trail = n - stripped.str.len()
    trail = trail.mask(stripped.eq(""), n)
    combo = text.isin(_COMBO_PLATES)
    rep = pd.Series([bool(s) and s == s[0] * len(s) for s in raw], index=plates.index)
    round_n = trail.ge(3)
    year = n4 & nums.ge(1950) & nums.le(2030)
    pal = n.ge(3) & pd.Series([s == s[::-1] for s in raw], index=plates.index)
    paired = n4 & a.eq(b) & c.eq(d) & a.ne(c)
    alternating = n4 & a.eq(c) & b.eq(d) & a.ne(b)
    seq = pd.Series(
        [_monotonic(s, 1) or _monotonic(s, -1) for s in raw],
        index=plates.index,
    )
    run = pd.Series([_max_run(s) >= 3 for s in raw], index=plates.index)
    labels = np.select(
        [combo, rep, round_n, year, pal, paired, alternating, seq, run],
        ["combination", "repdigit", "round", "year", "palindrome", "paired", "alternating", "sequence", "run"],
        default="other",
    )
    return pd.Series(labels, index=plates.index)


def attach_pattern_family(df: pd.DataFrame) -> pd.DataFrame:
    """Add pattern_family once. Safe to call on an already-annotated frame."""
    if df is None or df.empty:
        return df
    if "pattern_family" in df.columns:
        return df
    out = df.copy()
    out["pattern_family"] = pattern_family_series(out["plate_number"])
    return out
