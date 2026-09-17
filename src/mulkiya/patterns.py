"""Pattern names for mulkiya. Same list as auction strategy, plus other."""

from __future__ import annotations

from src.features import extract_number_features

PATTERNS = (
    "palindrome",
    "repdigit",
    "round",
    "sequence",
    "paired",
    "year",
    "run",
    "other",
)


def suggest_pattern(number) -> str:
    """Best single label from the digits. Applicant may override."""
    try:
        feats = extract_number_features(number)
    except Exception:
        return "other"
    if feats["is_repdigit"]:
        return "repdigit"
    if int(feats["trailing_zeros"] or 0) >= 3:
        return "round"
    if feats["is_year"]:
        return "year"
    if feats["is_palindrome"] and int(feats["n_digits"] or 0) >= 3:
        return "palindrome"
    if feats["is_aabb"] or feats["is_abab"] or feats["is_abba"]:
        return "paired"
    if feats["is_ascending"] or feats["is_descending"]:
        return "sequence"
    if int(feats["max_run"] or 0) >= 3:
        return "run"
    return "other"
