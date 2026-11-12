"""Assistant tests share the src package via the repo root."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# API tests drive roles through X-Mulkiya-Role. Account tests switch sign-in back on themselves.
os.environ.setdefault("PLATE_AUTH", "off")
os.environ.setdefault("PLATE_AI_LOG", "off")  # keep test wording out of data/uncovered_turns.jsonl
