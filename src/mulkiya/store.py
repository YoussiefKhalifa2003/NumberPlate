"""JSON files under data/mulkiya. Atomic writes. Tests can point at a temp dir."""

from __future__ import annotations

import json
import os
import threading
from contextvars import ContextVar
from pathlib import Path

from src.clean import DATA_DIR

_lock = threading.RLock()
_dir: Path | None = None

SETTINGS_NAME = "settings.json"
SALES_NAME = "sample_sales.json"
REQUESTS_NAME = "requests.json"
EVALUATIONS_NAME = "evaluations.json"
ADTR_NAME = "adtr.json"
SMS_NAME = "sms.json"
LETTERS_NAME = "letters"


def seed_dir() -> Path:
    return DATA_DIR / "mulkiya"


def mulkiya_dir() -> Path:
    """data/mulkiya, or PLATE_MULKIYA_DIR for a staging copy, or a test folder."""
    if _dir is not None:
        return _dir
    env = (os.environ.get("PLATE_MULKIYA_DIR") or "").strip()
    return Path(env) if env else seed_dir()


def reset_dir(path: Path | None) -> None:
    """Tests: isolate persistence. Pass None to use the real data/mulkiya folder."""
    global _dir
    _dir = Path(path) if path is not None else None
    if _dir is not None:
        _dir.mkdir(parents=True, exist_ok=True)
        (_dir / LETTERS_NAME).mkdir(parents=True, exist_ok=True)


def letters_dir() -> Path:
    path = mulkiya_dir() / LETTERS_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def _path(name: str) -> Path:
    root = mulkiya_dir()
    root.mkdir(parents=True, exist_ok=True)
    return root / name


def read_json(name: str, default):
    path = _path(name)
    if not path.exists() and name == SALES_NAME:
        seed = seed_dir() / SALES_NAME
        if seed.exists() and seed != path:
            return json.loads(seed.read_text(encoding="utf-8"))
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(name: str, payload) -> None:
    path = _path(name)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def locked():
    return _lock


_acting: ContextVar[str | None] = ContextVar("mulkiya_acting", default=None)


def set_acting(admin_id: str | None) -> None:
    """The administrator who is viewing the desk as another role in this request, if any."""
    _acting.set(admin_id)


def stamp(event: dict) -> dict:
    """History says so when a step was taken by an administrator viewing as that role."""
    admin = _acting.get()
    if admin:
        event["acting_admin"] = admin
    return event
