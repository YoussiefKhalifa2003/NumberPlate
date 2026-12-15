"""Accounts, sessions, and reset codes in one SQLite file under data/auth.

The folder is local to the machine that runs the desk and is not in git.
Tests and side servers point it somewhere else with ``use_dir`` or PLATE_AUTH_DIR.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from src.clean import DATA_DIR

_lock = threading.RLock()
_dir: Path | None = None

DB_NAME = "accounts.sqlite3"
OUTBOX_NAME = "outbox.jsonl"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id           TEXT PRIMARY KEY,
    email        TEXT NOT NULL UNIQUE,
    name         TEXT NOT NULL,
    org          TEXT NOT NULL DEFAULT '',
    role         TEXT NOT NULL,
    pw_hash      TEXT NOT NULL,
    active       INTEGER NOT NULL DEFAULT 1,
    created_at   REAL NOT NULL,
    last_login   REAL,
    failed       INTEGER NOT NULL DEFAULT 0,
    locked_until REAL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at REAL NOT NULL,
    last_seen  REAL NOT NULL,
    idle_s     INTEGER NOT NULL,
    expires_at REAL NOT NULL,
    act_role   TEXT
);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS resets (
    user_id   TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    code_hash TEXT NOT NULL,
    sent_at   REAL NOT NULL,
    expires_at REAL NOT NULL,
    attempts  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS settings (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at REAL NOT NULL
);
"""


def auth_dir() -> Path:
    if _dir is not None:
        root = _dir
    else:
        env = (os.environ.get("PLATE_AUTH_DIR") or "").strip()
        root = Path(env) if env else DATA_DIR / "auth"
    root.mkdir(parents=True, exist_ok=True)
    return root


def use_dir(path: Path | None) -> None:
    """Tests: keep accounts in a temp folder. None goes back to data/auth."""
    global _dir
    with _lock:
        _dir = Path(path) if path is not None else None


def outbox_path() -> Path:
    return auth_dir() / OUTBOX_NAME


def get_setting(key: str, default=None):
    import json

    with db() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    if row is None:
        return default
    try:
        return json.loads(row["value"])
    except ValueError:
        return default


def put_setting(key: str, value) -> None:
    import json
    import time

    with db() as conn:
        conn.execute(
            "INSERT INTO settings (key, value, updated_at) VALUES (?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (key, json.dumps(value, ensure_ascii=False), time.time()),
        )


@contextmanager
def db():
    """One connection per call, serialised in-process. Commits on success."""
    with _lock:
        conn = sqlite3.connect(auth_dir() / DB_NAME, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.executescript(_SCHEMA)
            if "act_role" not in {r["name"] for r in conn.execute("PRAGMA table_info(sessions)")}:
                conn.execute("ALTER TABLE sessions ADD COLUMN act_role TEXT")  # desks from before "view as"
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
