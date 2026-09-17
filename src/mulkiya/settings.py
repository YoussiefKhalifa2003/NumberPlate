"""Ownership settings. Multiplier and years are knobs, not hard-coded forever."""

from __future__ import annotations

from copy import deepcopy

from .store import SETTINGS_NAME, locked, read_json, write_json

BASE_CATEGORIES = (4, 5, 6, 7, 8, 9)
KINDS = ("private", "classic", "motorcycle", "government")
ENTITY_TYPES = ("private", "government", "semi_government", "other")
DEFAULT_REVIEWER_COUNT = 3
MIN_REVIEWERS = 1
MAX_REVIEWERS = 7
MIN_YEARS = 1
MAX_YEARS = 10


def default_settings() -> dict:
    n = DEFAULT_REVIEWER_COUNT
    return {
        "multiplier_pct": 25,
        "default_years": 5,
        "years_min": MIN_YEARS,
        "years_max": MAX_YEARS,
        "include_category_10": False,
        "reviewer_count": n,
        "reviewer_names": [f"Reviewer {i}" for i in range(1, n + 1)],
    }


def _clamp_settings(raw: dict) -> dict:
    out = default_settings()
    if not isinstance(raw, dict):
        return out
    try:
        pct = int(raw.get("multiplier_pct", out["multiplier_pct"]))
    except (TypeError, ValueError):
        pct = out["multiplier_pct"]
    if pct < 1 or pct > 200:
        pct = out["multiplier_pct"]
    try:
        years = int(raw.get("default_years", out["default_years"]))
    except (TypeError, ValueError):
        years = out["default_years"]
    years = max(MIN_YEARS, min(MAX_YEARS, years))
    try:
        n = int(raw.get("reviewer_count", out["reviewer_count"]))
    except (TypeError, ValueError):
        n = DEFAULT_REVIEWER_COUNT
    n = max(MIN_REVIEWERS, min(MAX_REVIEWERS, n))
    names = raw.get("reviewer_names")
    if not isinstance(names, list):
        names = []
    clean = [str(x).strip() or f"Reviewer {i}" for i, x in enumerate(names, start=1)]
    while len(clean) < n:
        clean.append(f"Reviewer {len(clean) + 1}")
    out.update(
        {
            "multiplier_pct": pct,
            "default_years": years,
            "include_category_10": bool(raw.get("include_category_10")),
            "reviewer_count": n,
            "reviewer_names": clean[:n],
        }
    )
    return out


def load_settings() -> dict:
    with locked():
        return _clamp_settings(read_json(SETTINGS_NAME, default_settings()))


def save_settings(raw: dict) -> dict:
    out = _clamp_settings(raw)
    with locked():
        write_json(SETTINGS_NAME, out)
    return deepcopy(out)


def allowed_categories(settings: dict | None = None) -> list[int]:
    cfg = settings if settings is not None else load_settings()
    cats = list(BASE_CATEGORIES)
    if cfg.get("include_category_10"):
        cats.append(10)
    return cats


def reviewer_ids(settings: dict | None = None) -> list[str]:
    cfg = settings if settings is not None else load_settings()
    n = int(cfg["reviewer_count"])
    return [f"reviewer-{i}" for i in range(1, n + 1)]


def reviewer_label(role: str, settings: dict | None = None) -> str:
    cfg = settings if settings is not None else load_settings()
    ids = reviewer_ids(cfg)
    if role not in ids:
        return role
    idx = ids.index(role)
    names = cfg.get("reviewer_names") or []
    if idx < len(names) and names[idx]:
        return str(names[idx])
    return f"Reviewer {idx + 1}"
