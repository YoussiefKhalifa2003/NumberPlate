"""Utterance eval. Uses FakeLLM-free rule extractors first; optional live Ollama.

Run: py -3.11 -m tests.eval_utterances
Live: py -3.11 -m tests.eval_utterances --live
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.assistant.llm import FakeLLM, OllamaClient, OllamaError
from src.assistant.schema import ChatIn
from src.assistant.service import chat

CASES = [
    ("en", "I want to make an auction strategy.", ["navigate"], None),
    ("en", "I'd like to place an auction.", ["navigate"], "pattern"),
    ("en", "all of them", ["strategy.set_kind"], "all"),
    ("en", "Private.", ["strategy.set_kind"], "private"),
    ("en", "Classic.", ["strategy.set_kind"], "classic"),
    ("en", "Motorcycle.", ["strategy.set_kind"], "motorcycle"),
    ("en", "All kinds.", ["strategy.set_kind"], "all"),
    ("en", "40 plates.", ["strategy.set_lots"], 40),
    ("en", "Set list size to 20.", ["strategy.set_lots"], 20),
    ("en", "500 plates.", [], None),
    ("en", "Prioritize palindromes.", ["strategy.set_patterns"], "palindrome"),
    ("en", "Prioritize all the same digits.", ["strategy.set_patterns"], "repdigit"),
    ("en", "I don't care about patterns.", ["strategy.set_patterns"], "any"),
    ("en", "Just proceed.", ["strategy.set_patterns"], "any"),
    ("en", "Set target sales to 500 million.", ["strategy.set_target"], 500_000_000),
    ("en", "Target 2 million.", ["strategy.set_target"], 2_000_000),
    ("en", "October 15th 2026.", ["strategy.set_date"], "2026-10-15"),
    ("en", "November 1st 2026.", ["strategy.set_date"], "2026-11-01"),
    ("en", "Show me unsold plate 333.", ["unsold.search"], "333"),
    ("en", "Show me unsold plates containing 333.", [], None),
    ("en", "How many unsold private plates?", ["data.count_unsold"], None),
    ("en", "Open past sales.", ["sold.search", "navigate"], None),
    ("en", "Open market.", ["navigate"], "market"),
    ("en", "show sales", ["market.filter"], "n"),
    ("en", "in market put the digits as 4", ["market.filter"], 4),
    ("en", "Estimate plate 777.", ["estimate.value"], "777"),
    ("en", "take me to estimate now", ["estimate.value"], None),
    ("en", "estimate 7777 private category 17", ["estimate.value"], 17),
    ("en", "Sequences please.", ["strategy.set_patterns"], "sequence"),
    ("en", "Round numbers.", ["strategy.set_patterns"], "round"),
    ("en", "Yes.", [], None),
    ("en", "Change the target sales to 400 million.", ["strategy.set_target"], 400_000_000),
    ("en", "Make that 30 plates.", ["strategy.set_lots"], 30),
    ("en", "Paired 4-digit.", ["strategy.set_patterns"], "paired"),
    ("en", "Looks like a year.", ["strategy.set_patterns"], "year"),
    ("en", "Search sold 111.", ["sold.search"], "111"),
    ("en", "Find unsold private 55555.", ["unsold.search"], "55555"),
    ("en", "Arabic please.", [], None),
    ("en", "Set date to 2026-10-15.", ["strategy.set_date"], "2026-10-15"),
    ("en", "Target 50,000.", ["strategy.set_target"], 50_000),
    ("en", "80 plates.", ["strategy.set_lots"], 80),
    ("en", "8 plates.", ["strategy.set_lots"], 8),
    ("en", "Prioritize runs.", ["strategy.set_patterns"], "run"),
    ("en", "Show unsold motorcycle.", ["unsold.search"], None),
    ("en", "Past sales for 777.", ["sold.search"], "777"),
    ("en", "Value 12 as a motorcycle.", ["estimate.value"], "12"),
    ("ar", "خصوصي", ["strategy.set_kind"], "private"),
    ("ar", "كلاسيك", ["strategy.set_kind"], "classic"),
    ("ar", "دراجة نارية", ["strategy.set_kind"], "motorcycle"),
    ("ar", "الكل", ["strategy.set_kind"], "all"),
    ("ar", "كلهم", ["strategy.set_kind"], "all"),
    ("ar", "٤٠ لوحة", ["strategy.set_lots"], 40),
    ("ar", "٢٠ لوحة", ["strategy.set_lots"], 20),
    ("ar", "٥٠٠ لوحة", [], None),
    ("ar", "فضّل المتناظر", ["strategy.set_patterns"], "palindrome"),
    ("ar", "نفس الأرقام", ["strategy.set_patterns"], "repdigit"),
    ("ar", "ما يهم الأنماط", ["strategy.set_patterns"], "any"),
    ("ar", "كمل", ["strategy.set_patterns"], "any"),
    ("ar", "خلّي المبيعات المستهدفة ٥٠٠ مليون", ["strategy.set_target"], 500_000_000),
    ("ar", "المستهدف ٢ مليون", ["strategy.set_target"], 2_000_000),
    ("ar", "١٥ أكتوبر ٢٠٢٦", ["strategy.set_date"], "2026-10-15"),
    ("ar", "١ نوفمبر ٢٠٢٦", ["strategy.set_date"], "2026-11-01"),
    ("ar", "اعرض اللوحة غير المباعة ٣٣٣", ["unsold.search"], "333"),
    ("ar", "لوحات غير مباعة فيها ٣٣٣", [], None),
    ("ar", "كم لوحة غير مباعة خصوصي؟", ["data.count_unsold"], None),
    ("ar", "افتح البيوع السابقة", ["sold.search", "navigate"], None),
    ("ar", "افتح السوق", ["navigate"], "market"),
    ("ar", "قدّر اللوحة ٧٧٧", ["estimate.value"], "777"),
    ("ar", "تسلسل", ["strategy.set_patterns"], "sequence"),
    ("ar", "أصفار", ["strategy.set_patterns"], "round"),
    ("ar", "نعم", [], None),
    ("ar", "خلّي المستهدف ٤٠٠ مليون", ["strategy.set_target"], 400_000_000),
    ("ar", "خلّي العدد ٣٠ لوحة", ["strategy.set_lots"], 30),
    ("ar", "أزواج", ["strategy.set_patterns"], "paired"),
    ("ar", "يشبه سنة", ["strategy.set_patterns"], "year"),
    ("ar", "ابحث المباع ١١١", ["sold.search"], "111"),
    ("ar", "غير مباع خصوصي ٥٥٥٥٥", ["unsold.search"], "55555"),
    ("ar", "تاريخ ٢٠٢٦-١٠-١٥", ["strategy.set_date"], "2026-10-15"),
    ("ar", "المستهدف ٥٠٠٠٠", ["strategy.set_target"], 50_000),
    ("ar", "٨٠ لوحة", ["strategy.set_lots"], 80),
    ("ar", "٨ لوحات", ["strategy.set_lots"], 8),
    ("ar", "تكرار متتالٍ", ["strategy.set_patterns"], "run"),
    ("ar", "غير مباع دراجة", ["unsold.search"], None),
    ("ar", "البيوع ٧٧٧", ["sold.search"], "777"),
    ("ar", "قدّر ١٢ دراجة", ["estimate.value"], "12"),
    ("ar", "استراتيجية المزاد", ["navigate"], "pattern"),
]


def _match(plan, expect_names, expect_val) -> bool:
    names = [a.name for a in plan.actions]
    if plan.tool_results:
        names.extend([tr.get("name") for tr in plan.tool_results if tr.get("name")])
    if expect_names == []:
        return "unsold.search" not in names and "strategy.set_lots" not in names
    if not any(n in names for n in expect_names):
        return False
    if expect_val is None:
        return True
    blobs = [a.model_dump() for a in plan.actions]
    blobs.extend(plan.tool_results or [])
    for dumped in blobs:
        if expect_val in dumped.values() or dumped.get("patterns") == [expect_val] or dumped.get("q") == str(expect_val) or dumped.get("number") == str(expect_val) or dumped.get("tab") == expect_val or dumped.get("kind") == expect_val or dumped.get("n") == expect_val or dumped.get("amount_aed") == expect_val or dumped.get("date") == expect_val or dumped.get("plate_type") == expect_val:
            return True
        if dumped.get("patterns") and expect_val in (dumped.get("patterns") or []):
            return True
        res = dumped.get("result") or {}
        if expect_val in res.values() if isinstance(res, dict) else False:
            return True
    return False


def _empty_llm_plan():
    return {"reply": "", "actions": [], "ask": None, "confirm": False, "lang": "en"}


def _seed_ui(expect_names):
    """Pattern/date/target/lots-only utterances need prior wizard fields in state."""
    names = expect_names or []
    if "market.filter" in names:
        return {
            "tab": "market",
            "market": {"plate_type": "all", "year": "all", "group_by": "digits", "metric": "aed"},
        }
    if "strategy.set_kind" in names or not any(n.startswith("strategy.set_") for n in names):
        if "strategy.set_lots" in names and "strategy.set_kind" not in names:
            return {
                "strategy": {
                    "kind": "private",
                    "n_lots": 8,
                    "lots_committed": False,
                    "prefer": [],
                }
            }
        return {}
    s = {
        "kind": "private",
        "n_lots": 20,
        "lots_committed": True,
        "prefer": ["any"],
        "auction_date": "2026-10-15",
        "target_aed": None,
    }
    if "strategy.set_patterns" in names:
        s["prefer"] = []
    if "strategy.set_date" in names:
        s["auction_date"] = None
    if "strategy.set_target" in names:
        s["target_aed"] = None
    return {"strategy": s}


def run(live: bool) -> int:
    llm = None
    if live:
        try:
            client = OllamaClient()
            h = client.health()
            if not h.get("ok"):
                print("Ollama offline; run without --live")
                return 2
            llm = client
            print("live model", h.get("model"))
        except OllamaError:
            print("Ollama offline")
            return 2
    ok = 0
    n = 0
    fails = []
    for lang, text, expect_names, expect_val in CASES:
        n += 1
        fake = FakeLLM([_empty_llm_plan(), _empty_llm_plan()])
        used = llm if live else fake
        try:
            plan = chat(ChatIn(messages=[{"role": "user", "content": text}], ui_state=_seed_ui(expect_names), lang=lang), llm=used)
        except Exception as exc:
            fails.append((lang, text, str(exc)))
            continue
        # empty expect_names means we do not want the typical action (contains / 500 plates)
        if expect_names == []:
            names = [a.name for a in plan.actions]
            good = "unsold.search" not in names and "strategy.set_lots" not in names
        else:
            good = _match(plan, expect_names, expect_val)
        if good:
            ok += 1
        else:
            fails.append((lang, text, [a.name for a in plan.actions], plan.ask))
    rate = 100.0 * ok / n if n else 0
    print(f"{ok}/{n}  ({rate:.0f}%)")
    for f in fails[:20]:
        print(" FAIL", f)
    if len(fails) > 20:
        print(f" ... {len(fails) - 20} more")
    return 0 if rate >= 90 else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    raise SystemExit(run(args.live))
