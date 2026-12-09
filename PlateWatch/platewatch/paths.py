"""Where PlateWatch keeps its files.

The database, settings and logs live in %LOCALAPPDATA%\\PlateWatch on Windows and in
~/Library/Application Support/PlateWatch on a Mac (never synced, safe for SQLite). PLATEWATCH_DATA overrides both.
The Excel workbook goes to Documents\\PlateWatch so it is easy to find.
Bundled files (the web page) are found next to the code, or inside the .exe when frozen.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def resource_dir() -> Path:
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        return Path(frozen)
    return Path(__file__).resolve().parent.parent


def static_dir() -> Path:
    return resource_dir() / "static"


def data_dir() -> Path:
    override = (os.environ.get("PLATEWATCH_DATA") or "").strip()
    if override:
        path = Path(override)
    elif sys.platform == "darwin":
        path = Path.home() / "Library" / "Application Support" / "PlateWatch"
    else:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        path = Path(base) / "PlateWatch"
    path.mkdir(parents=True, exist_ok=True)
    return path


def documents_dir() -> Path:
    if sys.platform == "win32":
        try:
            import ctypes

            buf = ctypes.create_unicode_buffer(520)
            # CSIDL_PERSONAL = 5 (the real Documents folder, even when redirected)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
                return Path(buf.value)
        except Exception:
            pass
    return Path.home() / "Documents"


def default_excel_path() -> Path:
    return documents_dir() / "PlateWatch" / "PlateWatch.xlsx"


def db_path() -> Path:
    return data_dir() / "platewatch.db"


def settings_path() -> Path:
    return data_dir() / "settings.json"


def desk_session_path() -> Path:
    return data_dir() / "desk_session.json"


def log_path() -> Path:
    return data_dir() / "platewatch.log"
