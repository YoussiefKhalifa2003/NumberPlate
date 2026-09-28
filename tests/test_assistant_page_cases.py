"""Three regex-backed demo lines per screen. No LLM. EN and AR chips must match."""

from __future__ import annotations

from datetime import date

import pytest

from src.assistant.llm import FakeLLM
from src.assistant.schema import ChatIn
from src.assistant.service import chat

_EMPTY_STRAT = {
    "kind": None,
    "n_lots": 8,
    "lots_committed": False,
    "prefer": [],
    "target_aed": None,
    "auction_date": None,
}


def _next_october() -> str:
    today = date.today()
    year = today.year if today < date(today.year, 10, 1) else today.year + 1
    return f"{year}-10-01"


def _plan(text: str, tab: str, extra: dict | None = None, lang: str = "en"):
    ui = {"tab": tab, "strategy": dict(_EMPTY_STRAT)}
    if extra:
        ui.update(extra)
    return chat(ChatIn(messages=[{"role": "user", "content": text}], ui_state=ui, lang=lang), llm=FakeLLM([]))


def _has(plan, name: str, **want) -> bool:
    for a in plan.actions:
        if a.name != name:
            continue
        data = a.model_dump()
        if all(data.get(k) == v for k, v in want.items()):
            return True
    return False


def _ready_list() -> dict:
    return {
        "strategy": {
            "kind": "private",
            "n_lots": 40,
            "lots_committed": True,
            "prefer": ["palindrome"],
            "auction_date": "2026-10-15",
            "target_aed": 25000000,
            "built": True,
        }
    }


def _start(tab: str, text: str) -> tuple[str, dict | None]:
    extra = None
    if tab == "pattern" and ("sell" in text.lower() or "بيع" in text):
        tab = "market"
    if tab == "value":
        extra = {"estimate": {"last": {"plate": "500", "plate_type": "private", "category_id": 17}}}
    if text in ("Build the list", "كوّن القائمة"):
        extra = _ready_list()
    return tab, extra


OCT = _next_october()

CASES = [
    ("en", "market", "Show live palindromes in 2025", "market.filter", {"year": "2025", "channel": "live", "pattern": "palindrome"}),
    ("en", "market", "Group the chart by pattern", "market.filter", {"group_by": "pattern"}),
    ("en", "market", "Count of sales for 4-digit private plates", "market.filter", {"plate_type": "private", "digits": 4, "metric": "n"}),
    ("en", "book", "Show plate 7777 sorted by highest price", "sold.search", {"q": "7777", "sort": "price"}),
    ("en", "book", "Past sales in auction 71", "sold.search", {"auction": "71"}),
    ("en", "book", "Only electronic palindromes in 2025", "sold.search", {"year": "2025", "channel": "electronic", "pattern": "palindrome"}),
    ("en", "available", "Show unsold motorcycle 4 digit plates", "unsold.search", {"plate_type": "motorcycle", "digits": 4}),
    ("en", "available", "Find unsold plate 8888", "unsold.search", {"q": "8888"}),
    ("en", "available", "Show unsold classic 3 digit plates", "unsold.search", {"plate_type": "classic", "digits": 3}),
    ("en", "compare", "Compare 2025 vs 2024 palindromes", "compare.show", {"pattern": "palindrome"}),
    ("en", "compare", "Compare live vs electronic for 5-digit plates", "compare.show", {"digits": 5}),
    ("en", "compare", "Compare the latest two auctions", "compare.show", {}),
    ("en", "pattern", "I want to sell 30 private plates", "strategy.set_lots", {"n": 30}),
    (
        "en",
        "pattern",
        "Build a 40 plate private list with palindromes, 15 October 2026, target 25 million",
        "strategy.build_list",
        {},
    ),
    ("en", "pattern", "Build the list", "strategy.build_list", {}),
    ("en", "value", "Estimate 7117 private category 8", "estimate.value", {"number": "7117", "plate_type": "private", "category_id": 8}),
    ("en", "value", "What would classic 12 go for in October", "estimate.value", {"number": "12", "plate_type": "classic", "date": OCT}),
    ("en", "value", "Estimate plate 353 category 4 as of 1 October 2026", "estimate.value", {"number": "353", "category_id": 4, "date": "2026-10-01"}),
    ("en", "own", "How is the ownership price calculated?", "navigate", {"tab": "own"}),
    ("en", "own", "Explain the ownership multiplier", "navigate", {"tab": "own"}),
    ("en", "own", "What happens after the committee votes?", "navigate", {"tab": "own"}),
    ("en", "books", "Take me to Transfers Dashboard", "navigate", {"tab": "books"}),
    ("en", "books", "Show plates that moved more than once", "navigate", {"tab": "books"}),
    ("en", "books", "Open Transfers Dashboard", "navigate", {"tab": "books"}),
    ("en", "odesk", "Open Ownership Dashboard", "navigate", {"tab": "odesk"}),
    ("en", "odesk", "Take me to grants and titled stock", "navigate", {"tab": "odesk"}),
    ("en", "odesk", "Show me the ownership dashboard", "navigate", {"tab": "odesk"}),
    ("ar", "market", "اعرض المتناظر الحضوري في 2025", "market.filter", {"year": "2025", "channel": "live", "pattern": "palindrome"}),
    ("ar", "market", "جمّع الرسم حسب النمط", "market.filter", {"group_by": "pattern"}),
    ("ar", "market", "عدد المبيعات للوحات الخصوصي ذات أربع خانات", "market.filter", {"plate_type": "private", "digits": 4, "metric": "n"}),
    ("ar", "book", "اعرض اللوحة 7777 مرتبة من الأعلى سعراً", "sold.search", {"q": "7777", "sort": "price"}),
    ("ar", "book", "المبيعات السابقة في المزاد 71", "sold.search", {"auction": "71"}),
    ("ar", "book", "المتناظر الإلكتروني في 2025 فقط", "sold.search", {"year": "2025", "channel": "electronic", "pattern": "palindrome"}),
    ("ar", "available", "اعرض لوحات الدراجات النارية غير المباعة ذات أربع خانات", "unsold.search", {"plate_type": "motorcycle", "digits": 4}),
    ("ar", "available", "ابحث عن اللوحة غير المباعة 8888", "unsold.search", {"q": "8888"}),
    ("ar", "available", "اعرض لوحات الكلاسيك غير المباعة ذات ثلاث خانات", "unsold.search", {"plate_type": "classic", "digits": 3}),
    ("ar", "compare", "قارن 2025 مع 2024 للمتناظر", "compare.show", {"pattern": "palindrome"}),
    ("ar", "compare", "قارن الحضوري مع الإلكتروني للوحات ذات خمس خانات", "compare.show", {"digits": 5}),
    ("ar", "compare", "قارن آخر مزادين", "compare.show", {}),
    ("ar", "pattern", "أريد بيع 30 لوحة خصوصي", "strategy.set_lots", {"n": 30}),
    (
        "ar",
        "pattern",
        "كوّن قائمة من 40 لوحة خصوصي متناظر، بتاريخ 15 أكتوبر 2026، والمستهدف 25 مليوناً",
        "strategy.build_list",
        {},
    ),
    ("ar", "pattern", "كوّن القائمة", "strategy.build_list", {}),
    ("ar", "value", "قدّر 7117 خصوصي فئة 8", "estimate.value", {"number": "7117", "plate_type": "private", "category_id": 8}),
    ("ar", "value", "بكم تُقدَّر كلاسيك 12 في أكتوبر؟", "estimate.value", {"number": "12", "plate_type": "classic", "date": OCT}),
    ("ar", "value", "قدّر اللوحة 353 فئة 4 اعتباراً من 1 أكتوبر 2026", "estimate.value", {"number": "353", "category_id": 4, "date": "2026-10-01"}),
    ("ar", "own", "كيف يُحسب سعر التملك؟", "navigate", {"tab": "own"}),
    ("ar", "own", "اشرح مضاعف التملك", "navigate", {"tab": "own"}),
    ("ar", "own", "ماذا يحدث بعد تصويت اللجنة؟", "navigate", {"tab": "own"}),
    ("ar", "books", "خذني إلى لوحة التنازل", "navigate", {"tab": "books"}),
    ("ar", "books", "اعرض اللوحات التي انتقلت أكثر من مرة", "navigate", {"tab": "books"}),
    ("ar", "books", "افتح لوحة التنازل", "navigate", {"tab": "books"}),
    ("ar", "odesk", "افتح لوحة الملكية", "navigate", {"tab": "odesk"}),
    ("ar", "odesk", "خذني إلى التمليك والمخزون المملوك", "navigate", {"tab": "odesk"}),
    ("ar", "odesk", "اعرض لي لوحة الملكية", "navigate", {"tab": "odesk"}),
]


@pytest.mark.parametrize("lang,tab,text,name,want", CASES)
def test_page_demo_lines_are_regex(lang, tab, text, name, want):
    tab, extra = _start(tab, text)
    plan = _plan(text, tab, extra, lang=lang)
    assert _has(plan, name, **want), [a.model_dump(exclude_none=True) for a in plan.actions]


def test_committee_question_stays_on_ownership():
    plan = _plan("What happens after the committee votes?", "own")
    assert _has(plan, "navigate", tab="own")
    assert not any(a.name == "estimate.value" for a in plan.actions)
    assert not any(getattr(a, "tab", None) == "odesk" for a in plan.actions)
    low = (plan.reply or "").lower()
    assert "committee" in low or "director" in low or "chairman" in low


def test_committee_question_arabic():
    plan = _plan("ماذا يحدث بعد تصويت اللجنة؟", "own", lang="ar")
    assert _has(plan, "navigate", tab="own")
    assert not any(getattr(a, "tab", None) == "odesk" for a in plan.actions)
    reply = plan.reply or ""
    assert "اللجنة" in reply or "لجنة" in reply or "المدير" in reply


def test_ownership_formula_is_workflow_not_dashboard():
    plan = _plan("How is the ownership price calculated?", "own")
    assert _has(plan, "navigate", tab="own")
    assert not any(getattr(a, "tab", None) == "odesk" for a in plan.actions)
    low = (plan.reply or "").lower()
    assert "dashboard" in low
    assert "not ownership dashboard" in low or "mulkiya" in low
    ar = _plan("كيف يُحسب سعر التملك؟", "own", lang="ar")
    assert _has(ar, "navigate", tab="own")
    assert "لوحة الملكية" in (ar.reply or "")
    assert "ليست لوحة الملكية" in (ar.reply or "") or "سير التملك" in (ar.reply or "")


def test_ownership_dashboard_is_not_mulkiya_workflow():
    plan = _plan("Open Ownership Dashboard", "market")
    assert _has(plan, "navigate", tab="odesk")
    assert not any(getattr(a, "tab", None) == "own" for a in plan.actions)
    low = (plan.reply or "").lower()
    assert "ownership dashboard" in low
    assert "grants" in low or "titled" in low
    ar = _plan("افتح لوحة الملكية", "market", lang="ar")
    assert _has(ar, "navigate", tab="odesk")
    assert not any(getattr(a, "tab", None) == "own" for a in ar.actions)
    assert "لوحة الملكية" in (ar.reply or "")
    assert "شاشة الملكية" in (ar.reply or "")


def test_open_ownership_without_dashboard_is_workflow():
    plan = _plan("Open Ownership", "market")
    assert _has(plan, "navigate", tab="own")
    assert not any(getattr(a, "tab", None) == "odesk" for a in plan.actions)


def test_moved_more_than_once_does_not_open_unsold():
    plan = _plan("Show plates that moved more than once", "market")
    assert _has(plan, "navigate", tab="books")
    assert not any(a.name == "unsold.search" for a in plan.actions)
    ar = _plan("اعرض اللوحات التي انتقلت أكثر من مرة", "market", lang="ar")
    assert _has(ar, "navigate", tab="books")
    assert not any(a.name == "unsold.search" for a in ar.actions)


def test_auction_71_is_not_a_plate():
    plan = _plan("Past sales in auction 71", "book")
    assert _has(plan, "sold.search", auction="71")
    assert not any(getattr(a, "q", None) == "71" for a in plan.actions)
    ar = _plan("المبيعات السابقة في المزاد 71", "book", lang="ar")
    assert _has(ar, "sold.search", auction="71")
    assert not any(getattr(a, "q", None) == "71" for a in ar.actions)


def test_estimate_353_keeps_plate_not_day():
    plan = _plan("Estimate plate 353 category 4 as of 1 October 2026", "value", extra={"estimate": {"last": {}}})
    assert _has(plan, "estimate.value", number="353", category_id=4, date="2026-10-01")
    ar = _plan(
        "قدّر اللوحة 353 فئة 4 اعتباراً من 1 أكتوبر 2026",
        "value",
        extra={"estimate": {"last": {}}},
        lang="ar",
    )
    assert _has(ar, "estimate.value", number="353", category_id=4, date="2026-10-01")
