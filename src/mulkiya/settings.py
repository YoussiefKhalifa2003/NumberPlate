"""Ownership settings. Multiplier and years are knobs, not hard-coded forever."""

from __future__ import annotations

from copy import deepcopy

from .store import SETTINGS_NAME, locked, read_json, write_json

BASE_CATEGORIES = (4, 5, 6, 7, 8, 9, 10)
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
        "year_options": [3, 5, 10],
        "percent_options": [25],
        "include_category_10": True,
        "reviewer_count": n,
        "reviewer_names": [f"Reviewer {i}" for i in range(1, n + 1)],
        "support_contact": "",
        "extra_docs": [],
        "users": [
            {"name": "Company", "role": "company"},
            {"name": "Evaluator", "role": "evaluator"},
            {"name": "Reviewer 1", "role": "reviewer-1"},
            {"name": "Reviewer 2", "role": "reviewer-2"},
            {"name": "Reviewer 3", "role": "reviewer-3"},
            {"name": "Director General", "role": "dg"},
            {"name": "ITC admin", "role": "admin"},
        ],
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
    year_options = _int_list(raw.get("year_options"), out["year_options"], MIN_YEARS, MAX_YEARS)
    if years not in year_options:
        year_options.append(years)
        year_options.sort()
    percent_options = _int_list(raw.get("percent_options"), out["percent_options"], 1, 200)
    if pct not in percent_options:
        percent_options.append(pct)
        percent_options.sort()
    extra_docs = []
    for item in raw.get("extra_docs") or []:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()
        entity = str(item.get("entity_type") or "all").strip() or "all"
        if label:
            extra_docs.append({"entity_type": entity, "label": label})
    users = []
    for item in raw.get("users") or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        role = str(item.get("role") or "").strip()
        if name and role:
            users.append({"name": name, "role": role})
    if not users:
        users = list(out["users"])
    support = str(raw.get("support_contact") or "").strip()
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
            "year_options": year_options,
            "percent_options": percent_options,
            "include_category_10": True,
            "reviewer_count": n,
            "reviewer_names": clean[:n],
            "support_contact": support,
            "extra_docs": extra_docs,
            "users": users,
        }
    )
    return out


def _int_list(raw, fallback: list[int], lo: int, hi: int) -> list[int]:
    if not isinstance(raw, list) or not raw:
        return list(fallback)
    out = []
    for item in raw:
        try:
            n = int(item)
        except (TypeError, ValueError):
            continue
        if lo <= n <= hi and n not in out:
            out.append(n)
    return sorted(out) or list(fallback)


def load_settings() -> dict:
    with locked():
        return _clamp_settings(read_json(SETTINGS_NAME, default_settings()))


def save_settings(raw: dict) -> dict:
    out = _clamp_settings(raw)
    with locked():
        write_json(SETTINGS_NAME, out)
    return deepcopy(out)


def allowed_categories(settings: dict | None = None) -> list[int]:
    return list(BASE_CATEGORIES)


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
