"""Collect what Plate AI got wrong in real use, for the next fine-tune round.

Sources (both written by the running desk, both local):
  data/uncovered_turns.jsonl     wording the rules could not read
  data/assistant_feedback.jsonl  thumbs up / down on replies

Writes training/review.csv: one row per distinct message, most frequent first, with what the desk
answered and an empty `should_do` column. Fill that column (for example "estimate 7777 private
category 8", "topic:own_steps", "refuse"), then add the rows to SEEDS_EXTRA / FIXED in
build_dataset.py and rebuild + retrain.

    py -3.12 -X utf8 training/harvest.py
"""

from __future__ import annotations

import collections
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def main() -> None:
    seen: dict[str, dict] = {}
    count: collections.Counter[str] = collections.Counter()
    for r in rows(DATA / "uncovered_turns.jsonl"):
        text = str(r.get("text") or "").strip()
        if not text:
            continue
        key = text.lower()
        count[key] += 1
        seen.setdefault(key, {"text": text, "lang": r.get("lang"), "tab": r.get("tab"), "why": "uncovered", "desk_said": ""})
    for r in rows(DATA / "assistant_feedback.jsonl"):
        if int(r.get("vote") or 0) >= 0:
            continue
        text = str(r.get("text") or "").strip()
        if not text:
            continue
        key = text.lower()
        count[key] += 3  # a thumbs-down outweighs a silent miss
        row = seen.setdefault(key, {"text": text, "lang": r.get("lang"), "tab": r.get("tab"), "why": "", "desk_said": ""})
        row["why"] = "thumbs down" if not row["why"] else row["why"] + " + thumbs down"
        row["desk_said"] = str(r.get("reply") or "")[:300]
    out = ROOT / "training" / "review.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["weight", "lang", "tab", "why", "text", "desk_said", "should_do"])
        for key, n in count.most_common():
            r = seen[key]
            w.writerow([n, r["lang"], r["tab"], r["why"], r["text"], r["desk_said"], ""])
    print(f"{len(count)} distinct messages -> {out}")


if __name__ == "__main__":
    main()
