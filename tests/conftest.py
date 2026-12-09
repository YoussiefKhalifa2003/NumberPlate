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
os.environ.setdefault("MARKET_MODEL_TRAINER", "off")  # tests train the marketplace model on fake listings themselves
os.environ.setdefault("MARKET_MODEL_FILE", str(ROOT / "tests" / "_no_market_model.joblib"))  # never the live model
os.environ.setdefault("PLATEWATCH_URL", "http://127.0.0.1:9")  # never the live PlateWatch: refused at once
os.environ.setdefault("PLATE_LIVE_MODEL", "off")  # estimates in tests use the plain auction model
os.environ.setdefault("PLATE_LIVE_MODEL_FILE", str(ROOT / "tests" / "_no_live_model.joblib"))
os.environ.setdefault("PLATE_LIVE_DIR", str(ROOT / "tests" / "_live_out"))
