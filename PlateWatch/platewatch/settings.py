"""User settings, stored as JSON in the data folder. Unknown keys are dropped, bad values fall back."""

from __future__ import annotations

import copy
import json
import os
import threading
from pathlib import Path

from . import paths

SITES = ("licenseplate", "xplate", "buyanycar", "autotraders", "luxuryplates")

DEFAULTS: dict = {
    "agents": {
        # quick = newest page(s) only, to catch new listings and price changes fast
        # sweep = every page, slowly, to catch listings that disappeared
        "licenseplate": {"enabled": True, "quick_minutes": 5, "sweep_hours": 3, "delay_seconds": 4},
        "xplate": {"enabled": True, "quick_minutes": 5, "sweep_hours": 2, "delay_seconds": 5},
        "buyanycar": {"enabled": True, "quick_minutes": 5, "sweep_hours": 6, "delay_seconds": 5},
        "autotraders": {"enabled": True, "quick_minutes": 5, "sweep_hours": 1, "delay_seconds": 5},
        "luxuryplates": {"enabled": True, "quick_minutes": 5, "sweep_hours": 3, "delay_seconds": 5},
    },
    "excel": {"autosave": True, "every_minutes": 15, "path": ""},
    "desk": {"show": False, "url": "http://127.0.0.1:8766", "email": ""},
    # the office PC passes its live look at xplate on to a Mac (relay.py). Off everywhere else.
    "share": {"send": False},
    "theme": "night",
}

LIMITS = {
    "quick_minutes": (2, 120),
    "sweep_hours": (1, 48),
    "delay_seconds": (3, 60),
    "every_minutes": (5, 240),
}

_lock = threading.RLock()
_cache: dict | None = None


def _clamp(key: str, value, fallback):
    lo, hi = LIMITS[key]
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return max(lo, min(hi, number))


def _clean(raw: dict) -> dict:
    out = copy.deepcopy(DEFAULTS)
    if not isinstance(raw, dict):
        return out
    agents = raw.get("agents") if isinstance(raw.get("agents"), dict) else {}
    for site in SITES:
        src = agents.get(site) if isinstance(agents.get(site), dict) else {}
        dst = out["agents"][site]
        if "enabled" in src:
            dst["enabled"] = bool(src["enabled"])
        for key in ("quick_minutes", "sweep_hours", "delay_seconds"):
            if key in src:
                dst[key] = _clamp(key, src[key], dst[key])
    excel = raw.get("excel") if isinstance(raw.get("excel"), dict) else {}
    if "autosave" in excel:
        out["excel"]["autosave"] = bool(excel["autosave"])
    if "every_minutes" in excel:
        out["excel"]["every_minutes"] = _clamp("every_minutes", excel["every_minutes"], out["excel"]["every_minutes"])
    if isinstance(excel.get("path"), str):
        out["excel"]["path"] = excel["path"].strip()
    desk = raw.get("desk") if isinstance(raw.get("desk"), dict) else {}
    if "show" in desk:
        out["desk"]["show"] = bool(desk["show"])
    if isinstance(desk.get("url"), str) and desk["url"].strip():
        url = desk["url"].strip().rstrip("/")
        if url.startswith(("http://", "https://")):
            out["desk"]["url"] = url
    if isinstance(desk.get("email"), str):
        out["desk"]["email"] = desk["email"].strip()[:320]
    share = raw.get("share") if isinstance(raw.get("share"), dict) else {}
    if "send" in share:
        out["share"]["send"] = share["send"] is True
    if raw.get("theme") in ("night", "day"):
        out["theme"] = raw["theme"]
    return out


def load() -> dict:
    global _cache
    with _lock:
        if _cache is not None:
            return copy.deepcopy(_cache)
        path = paths.settings_path()
        raw = {}
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raw = {}
        _cache = _clean(raw)
        return copy.deepcopy(_cache)


def save(new: dict) -> dict:
    global _cache
    with _lock:
        cleaned = _clean(new)
        path = paths.settings_path()
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(cleaned, indent=2), encoding="utf-8")
        os.replace(tmp, path)
        _cache = cleaned
        return copy.deepcopy(cleaned)


def update(patch: dict) -> dict:
    """Merge a partial settings dict into the current one and save."""
    with _lock:
        current = load()
        merged = _deep_merge(current, patch if isinstance(patch, dict) else {})
        return save(merged)


def _deep_merge(base: dict, patch: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def excel_path(cfg: dict | None = None) -> Path:
    cfg = cfg or load()
    raw = (cfg.get("excel") or {}).get("path") or ""
    return Path(raw) if raw else paths.default_excel_path()


def reset_cache() -> None:
    global _cache
    with _lock:
        _cache = None
