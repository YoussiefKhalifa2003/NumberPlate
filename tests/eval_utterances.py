"""Utterance eval. Uses FakeLLM-free rule extractors first; optional live Ollama.

Run: py -3.11 -m tests.eval_utterances
Live: py -3.11 -m tests.eval_utterances --live
"""

from __future__ import annotations

import argparse
import json
import re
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
    ("en", "Auction strategy", ["navigate"], "pattern"),
    ("en", "show me Auction strategy", ["navigate"], "pattern"),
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
    ("ar", "ليس مهما", ["strategy.set_patterns"], "any"),
    ("ar", "مش مهم", ["strategy.set_patterns"], "any"),
    ("ar", "عادي", ["strategy.set_patterns"], "any"),
    ("en", "it's not important", ["strategy.set_patterns"], "any"),
    ("en", "not important", ["strategy.set_patterns"], "any"),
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
    ("ar", "السوق", ["navigate"], "market", {"tab": "pattern", "strategy": {"kind": "private", "n_lots": 45, "lots_committed": True, "prefer": ["any"], "auction_date": "2026-10-15", "target_aed": 400000000, "built": True}}),
    ("ar", "روح السوق", ["navigate"], "market", {"tab": "pattern"}),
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
    ("ar", "خطوات المزاد", ["navigate"], "pattern"),
    ("ar", "الخطوات", ["navigate"], "pattern"),
    ("ar", "اعرض خطوات المزاد", ["navigate"], "pattern"),
]

# Screens for follow-ups that only make sense with something already on the page.
_UI_MARKET = {"tab": "market", "market": {"plate_type": "private", "digits": 3, "year": "all", "group_by": "digits", "metric": "aed"}}
_UI_MARKET_PLAIN = {"tab": "market", "market": {"plate_type": "all", "year": "all", "group_by": "digits", "metric": "aed"}}
_UI_COMPARE = {"tab": "compare", "compare": {"a": {"year": 2025}, "b": {"year": 2024}, "plate_type": "all"}}
_UI_PREFS = {"tab": "market", "prefs": {"kind": "private", "digits": 4, "patterns": ["palindrome"]}}
_UI_VALUE = {"tab": "value", "estimate": {"plate": "7777", "plate_type": "private", "category_id": 17}}
_UI_WIZARD_LOTS = {"tab": "pattern", "strategy": {"kind": "private", "n_lots": None, "lots_committed": False, "prefer": []}}
_UI_WIZARD_KIND = {"tab": "pattern", "strategy": {}}

# (lang, text, expected action names, expected value, ui_state)
CASES += [
    # Compare
    ("en", "compare 2025 vs 2024", ["compare.show"], 2024, {"tab": "market"}),
    ("en", "live vs electronic", ["compare.show"], "electronic", {"tab": "market"}),
    ("en", "auction 85 vs 86", ["compare.show"], 86, {"tab": "market"}),
    ("en", "this year vs last year", ["compare.show"], 2025, {"tab": "market"}),
    ("en", "swap sides", ["compare.show"], None, _UI_COMPARE),
    ("en", "only classic", ["compare.show"], "classic", _UI_COMPARE),
    ("en", "open compare", ["navigate"], "compare", {"tab": "market"}),
    # Estimate with a buy date
    ("en", "what would 7777 go for in october", ["estimate.value"], "7777", {"tab": "market"}),
    ("en", "estimate 500 category 17 by march 2027", ["estimate.value"], "2027-03-01", {"tab": "market"}),
    ("en", "if I buy it in december", ["estimate.value"], "-12-01", _UI_VALUE),
    # Preferences
    ("en", "remember I usually want private 4 digit palindromes", ["prefs.save"], "palindrome", {"tab": "market"}),
    ("en", "use my preferences", ["prefs.apply"], None, _UI_PREFS),
    ("en", "forget my preferences", ["prefs.clear"], None, _UI_PREFS),
    ("en", "what are my preferences", ["data.prefs_echo"], None, _UI_PREFS),
    # Questions answered from data
    ("en", "what is the typical price for 3-digit classic", ["data.market_summary"], "classic", {"tab": "market"}),
    ("en", "how much did they sell in 2025", ["data.market_summary"], 2025, {"tab": "market"}),
    ("en", "which auction was biggest", ["data.auction_catalog"], None, {"tab": "market"}),
    ("en", "how many 4-digit private sold in 2025", ["data.count_sold"], None, {"tab": "market"}),
    # Multi-step, follow-ups, relative time
    ("en", "private 4 digit palindromes in market then compare 2025 vs 2024", ["compare.show"], 2024, {"tab": "market"}),
    ("en", "one more digit", ["market.filter"], 4, _UI_MARKET),
    ("en", "fewer digits", ["market.filter"], 2, _UI_MARKET),
    ("en", "show me last month", ["market.filter"], None, _UI_MARKET_PLAIN),
    ("en", "same but electronic", ["market.filter"], "electronic", _UI_MARKET),
    # Number words, typos, dialect
    ("en", "twenty five plates", ["strategy.set_lots"], 25, _UI_WIZARD_LOTS),
    ("en", "motorbike", ["strategy.set_kind"], "motorcycle", _UI_WIZARD_KIND),
    ("en", "prioritize palindroms", ["strategy.set_patterns"], "palindrome", None),
    ("en", "clasic", ["strategy.set_kind"], "classic", _UI_WIZARD_KIND),
    ("en", "switch to arabic", ["set_language"], "ar", {"tab": "market"}),
    # Arabic
    ("ar", "قارن 2025 مقابل 2024", ["compare.show"], 2024, {"tab": "market"}),
    ("ar", "حضوري مقابل إلكتروني", ["compare.show"], "live", {"tab": "market"}),
    ("ar", "مزاد 85 مقابل 86", ["compare.show"], 86, {"tab": "market"}),
    ("ar", "هذه السنة مقابل السنة الماضية", ["compare.show"], 2025, {"tab": "market"}),
    ("ar", "بدله", ["compare.show"], None, _UI_COMPARE),
    ("ar", "الكلاسيك فقط", ["compare.show"], "classic", _UI_COMPARE),
    ("ar", "افتح المقارنة", ["navigate"], "compare", {"tab": "market"}),
    ("ar", "كم تجيب ٧٧٧٧ في أكتوبر", ["estimate.value"], "7777", {"tab": "market"}),
    ("ar", "قدّر ٥٠٠ فئة ١٧ في مارس ٢٠٢٧", ["estimate.value"], "2027-03-01", {"tab": "market"}),
    ("ar", "لو اشتريتها في ديسمبر", ["estimate.value"], "-12-01", _UI_VALUE),
    ("ar", "تذكر اني عادة ابي خصوصي ٤ خانات متناظر", ["prefs.save"], "palindrome", {"tab": "market"}),
    ("ar", "استخدم تفضيلاتي", ["prefs.apply"], None, _UI_PREFS),
    ("ar", "امسح تفضيلاتي", ["prefs.clear"], None, _UI_PREFS),
    ("ar", "شو تفضيلاتي", ["data.prefs_echo"], None, _UI_PREFS),
    ("ar", "كم المعتاد للكلاسيك ٣ خانات", ["data.market_summary"], "classic", {"tab": "market"}),
    ("ar", "كم باعوا في ٢٠٢٥", ["data.market_summary"], 2025, {"tab": "market"}),
    ("ar", "اكبر مزاد", ["data.auction_catalog"], None, {"tab": "market"}),
    ("ar", "كم عدد البيوع الخصوصي ٤ خانات في ٢٠٢٥", ["data.count_sold"], None, {"tab": "market"}),
    ("ar", "ورني الخصوصي ٤ خانات في السوق بعدين قارن 2025 مقابل 2024", ["compare.show"], 2024, {"tab": "market"}),
    ("ar", "زيد خانة", ["market.filter"], 4, _UI_MARKET),
    ("ar", "خانة أقل", ["market.filter"], 2, _UI_MARKET),
    ("ar", "الشهر الماضي", ["market.filter"], None, _UI_MARKET_PLAIN),
    ("ar", "نفس الشي بس إلكتروني", ["market.filter"], "electronic", _UI_MARKET),
    ("ar", "خمس وعشرين لوحه", ["strategy.set_lots"], 25, _UI_WIZARD_LOTS),
    ("ar", "دراجات", ["strategy.set_kind"], "motorcycle", _UI_WIZARD_KIND),
    ("ar", "عطني الكلاسيك في السوق", ["market.filter"], "classic", {"tab": "market"}),
    ("ar", "ابغى اسوي مزاد", ["navigate"], "pattern", {"tab": "market"}),
    ("ar", "اعرض غير المباعة ٤ خانات", ["unsold.search"], 4, {"tab": "market"}),
    ("ar", "دور لي على اللوحة ٥٥٥ في غير المباعة", ["unsold.search"], "555", {"tab": "market"}),
    ("ar", "حوّل للإنجليزي", ["set_language"], "en", {"tab": "market"}),
    ("ar", "قدر 500 في تشرين الاول", ["estimate.value"], "-10-01", _UI_VALUE),
    ("ar", "اعرض عدد المبيعات بدل المال", ["market.filter"], "n", {"tab": "market"}),
    ("ar", "اعرض غير المباعة رباعية الخانات", ["unsold.search"], 4, {"tab": "market"}),
    ("ar", "اعرض اللوحة 500 مرتبة من الأغلى", ["sold.search"], "500", {"tab": "book"}),
    ("ar", "افتح التقدير", ["estimate.value", "navigate"], None, {"tab": "market"}),
    ("ar", "يُقرأ من الجهتين", ["strategy.set_patterns"], "palindrome"),
    ("ar", "كل الأرقام واحدة", ["strategy.set_patterns"], "repdigit"),
    ("ar", "ابي اشوف 2025", ["market.filter"], "2025", {"tab": "market"}),
    ("ar", "كم في الملف", ["data.meta"], None, {"tab": "market"}),
    ("ar", "حمل الاكسل", ["strategy.export_list"], None, {"tab": "pattern", "strategy": {"kind": "private", "n_lots": 20, "lots_committed": True, "prefer": ["any"], "auction_date": "2026-10-15", "target_aed": 1000000, "built": True}}),
    ("ar", "ابني القائمة", ["strategy.build_list"], None, {"tab": "pattern", "strategy": {"kind": "private", "n_lots": 20, "lots_committed": True, "prefer": ["any"], "auction_date": "2026-10-15", "target_aed": 1000000, "built": True}}),
    ("ar", "اليوبيل الذهبي", ["estimate.value"], 50, _UI_VALUE),
    ("en", "Show me 2025", ["market.filter"], "2025", {"tab": "market"}),
    ("en", "Group the chart by category", ["market.filter"], "category", {"tab": "market"}),
    ("en", "export the list", ["strategy.export_list"], None, {"tab": "pattern", "strategy": {"kind": "private", "n_lots": 20, "lots_committed": True, "prefer": ["any"], "auction_date": "2026-10-15", "target_aed": 1000000, "built": True}}),
    ("en", "rebuild the list", ["strategy.build_list"], None, {"tab": "pattern", "strategy": {"kind": "private", "n_lots": 20, "lots_committed": True, "prefer": ["any"], "auction_date": "2026-10-15", "target_aed": 1000000, "built": True}}),
    ("en", "how many records in the file", ["data.meta"], None, {"tab": "market"}),
    ("en", "go to step 2", ["strategy.go_step"], 2, {"tab": "pattern"}),
    ("en", "golden jubilee", ["estimate.value"], 50, _UI_VALUE),
    ("en", "I want to sell", ["navigate"], "pattern", {"tab": "market"}),
    ("en", "show me the value tab", ["estimate.value", "navigate"], None, {"tab": "market"}),
    ("en", "this year", ["market.filter"], str(__import__("datetime").date.today().year), {"tab": "market"}),
    ("en", "how much is a 4 digit private", ["data.market_summary"], "private", {"tab": "market"}),
    ("en", "find 777", ["unsold.search"], "777", {"tab": "market"}),
    ("en", "export", ["strategy.export_list"], None, {"tab": "pattern", "strategy": {"kind": "private", "n_lots": 20, "lots_committed": True, "prefer": ["any"], "auction_date": "2026-10-15", "target_aed": 1000000, "built": True}}),
    ("en", "go to preview", ["strategy.go_step"], 4, {"tab": "pattern", "strategy": {"step": 3}}),
    ("en", "white plates", ["strategy.set_kind"], "private", _UI_WIZARD_KIND),
    ("ar", "هذه السنة", ["market.filter"], str(__import__("datetime").date.today().year), {"tab": "market"}),
    ("ar", "ابي ابيع", ["navigate"], "pattern", {"tab": "market"}),
    ("ar", "أرغب في بيع لوحات في المزاد", ["navigate"], "pattern", {"tab": "market"}),
    ("ar", "المزاد", ["navigate"], "pattern", {"tab": "market"}),
    ("ar", "افتح المزاد", ["navigate"], "pattern", {"tab": "market"}),
    ("ar", "اعرض غير المباعة خصوصي", ["unsold.search"], "private", {"tab": "market"}),
    ("ar", "اعرض المبيعات", ["market.filter"], "n", {"tab": "market"}),
    ("ar", "كم تسوى الخصوصي ٤ خانات", ["data.market_summary"], "private", {"tab": "market"}),
    ("ar", "ودني للسوق", ["navigate"], "market", {"tab": "book"}),
    ("ar", "تصدير", ["strategy.export_list"], None, {"tab": "pattern", "strategy": {"kind": "private", "n_lots": 20, "lots_committed": True, "prefer": ["any"], "auction_date": "2026-10-15", "target_aed": 1000000, "built": True}}),
    ("ar", "مسح التصفية", ["market.filter"], True, {"tab": "market"}),
    ("ar", "دباب", ["strategy.set_kind"], "motorcycle", _UI_WIZARD_KIND),
    ("ar", "هالشهر", ["market.filter"], None, _UI_MARKET_PLAIN),
    ("ar", "وش الفرق بين 2025 و 2024", ["compare.show"], 2024, {"tab": "market"}),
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
        # Nested values (compare sides) and partial dates ("-12-01" for any year).
        blob = json.dumps({k: v for k, v in dumped.items() if k != "result"}, ensure_ascii=False, default=str)
        if isinstance(expect_val, str) and expect_val.startswith("-") and expect_val in blob:
            return True
        if isinstance(expect_val, int) and re.search(rf"(?<!\d){expect_val}(?!\d)", blob):
            return True
        if isinstance(expect_val, str) and f'"{expect_val}"' in blob:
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
    per_lang = {"en": [0, 0], "ar": [0, 0]}
    for case in CASES:
        lang, text, expect_names, expect_val = case[:4]
        ui = case[4] if len(case) > 4 and case[4] is not None else _seed_ui(expect_names)
        n += 1
        per_lang[lang][1] += 1
        fake = FakeLLM([_empty_llm_plan(), _empty_llm_plan()])
        used = llm if live else fake
        try:
            plan = chat(ChatIn(messages=[{"role": "user", "content": text}], ui_state=ui, lang=lang), llm=used)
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
            per_lang[lang][0] += 1
        else:
            fails.append((lang, text, [a.name for a in plan.actions], [tr.get("name") for tr in (plan.tool_results or [])], plan.ask))
    rate = 100.0 * ok / n if n else 0
    print(f"{ok}/{n}  ({rate:.0f}%)   en {per_lang['en'][0]}/{per_lang['en'][1]}   ar {per_lang['ar'][0]}/{per_lang['ar'][1]}")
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
