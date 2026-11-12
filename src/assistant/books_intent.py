"""Reading two kinds of message the auction rules do not cover:

    page questions    "is this all in the auction dashboard?", "what's on this page", "وش في هذي الصفحة"
    books questions   "which category has the most titled plates", "grants by month", "transfers by year",
                      "how many plates moved more than once", "كم تنازل في 2025"

Both are read before the auction rules, and both are narrow on purpose: a books question has to name a book
(titled / grants / transfers) or be asked on the Ownership or Transfers dashboard with nothing about sales in it.
"""

from __future__ import annotations

import re
from typing import Any

from .normalize import _fold

# ------------------------------------------------------------------------------------------------ books

# "moved" alone is not a transfer ("how has the market moved"): only plate moves, said as such.
_TRANSFERS = re.compile(
    r"\btransfer(?:s|red|ring)?\b|\bplates? (?:that )?(?:moved|move|changed hands)\b|\bmoved (?:more than once|twice|again|hands)\b|"
    r"\b(?:number of|how many) moves\b|\bmoves (?:by|per|each|in)\b|\bmovers\b|\bwaivers?\b|\bchanged hands\b|"
    r"تنازل|التنازل|تنازلات|التنازلات|نقل الملكيه|نقل ملكيه|انتقلت|انتقال الملكيه"
)
_GRANTS = re.compile(r"\bgrant(?:s|ed)?\b|\bgrant records?\b|المنح|منح(?:ت)?\b|سجلات المنح|التمليكات|عمليات التمليك")
_STOCK = re.compile(
    r"\btitled\b|\btitle list\b|\btitled (?:list|stock|plates)\b|\bownership list\b|\bowned plates\b|\bplates? (?:that are )?owned\b|"
    r"(?<![ء-ي])(?:ال)?(?:مملكه|مملوكه)(?![ء-ي])|قائمه التمليك"
)
# Anything about sales, prices, the auction, the wizard or the ownership workflow belongs to the other rules.
_NOT_BOOKS = re.compile(
    r"\bsold\b|\bsales?\b|\bselling\b|\bsells?\b|\bprices?\b|\bpriced\b|\bauctions?\b|\baed\b|\bdirhams?\b|\bmoney\b|\bworth\b|"
    r"\bestimate\b|\bvalue\b|\bcost\b|\brequest\b|\bevaluat|\bcommittee\b|\bpacks?\b|\bmultiplier\b|\bformula\b|\bstrategy\b|\blots?\b|"
    r"بيع|مبيعات|المبيعات|انباع|سعر|اسعار|الاسعار|مزاد|المزاد|درهم|قيمه|تقدير|طلب|اللجنه|لجنه|المقيم|حزمه|مضاعف|معادله|استعداد"
)
_BY = (
    ("month", re.compile(r"\bby month\b|\bper month\b|\beach month\b|\bmonthly\b|\bmonth by month\b|\bbusiest month\b|\bwhich month\b|\bmonths\b|شهري|كل شهر|حسب الشهر|بالشهر|اي شهر|الاشهر|الشهور")),
    ("year", re.compile(r"\bby year\b|\bper year\b|\beach year\b|\byearly\b|\bevery year\b|\bover the years\b|\bannual(?:ly)?\b|\bwhich year\b|\byear by year\b|سنوي|كل سنه|حسب السنه|بالسنه|حسب السنوات|اي سنه|السنوات")),
    ("category", re.compile(r"\bcategor(?:y|ies)\b|\bcats?\b|فئه|الفئه|الفئات|فئات")),
    ("digits", re.compile(r"\bdigits?\b|\blength\b|\bhow long\b|خانه|خانات|الخانات")),
    ("pattern", re.compile(r"\bpatterns?\b|نمط|النمط|الانماط|انماط")),
    ("kind", re.compile(r"\bkinds?\b|\btypes?\b|نوع|النوع|الانواع|انواع")),
)
_REPEAT = re.compile(r"more than once|\btwice\b|multiple times|\brepeat(?:ed|s)?\b|again and again|\bmovers\b|اكثر من مره|مرتين|عده مرات|اكثر من مرة")
_QUESTION = re.compile(
    r"^\s*(how|what|which|who|when|is|are|did|does|do|was|were|has|have|can you|tell me|give me|show|draw|chart|plot|break|split|list)\b|"
    r"[?؟]|\bhow many\b|\bnumber of\b|\bcount\b|\btotal\b|\bmost\b|\bbusiest\b|\bby\b|"
    r"(?:^|\s)(كم|كيف|وش|ايش|شو|شنو|هل|متى|اي|أي|اعرض|ارسم|عدد|اكثر|حسب)(?:\s|$)"
)
_YEAR = re.compile(r"(?<!\d)(20[0-3]\d)(?!\d)")
_DASHBOARD_NAME = re.compile(
    r"ownership dashboard|transfers? dashboard|لوحه الملكيه|لوحه التنازل|لوحه التنازلات"
)
_NAV_ONLY = re.compile(
    r"^\s*(?:please\s+)?(?:take me to|go to|open|show me|bring up|pull up|switch to|navigate to|jump to|"
    r"ودني|وديني|خذني|افتح|روح)\b"
)


# "show / open / take me to / where is": the page itself, which the navigation rules open. Questions are drawn here.
_SHOWISH = re.compile(
    r"^\s*(?:please\s+|can you\s+|could you\s+|pls\s+)?(?:show|open|take me|go to|bring up|pull up|display|list|navigate|jump to|switch to|let me see|lemme see)\b|"
    r"\bwhere\b|^\s*(?:اعرض|افتح|ودني|وديني|خذني|ورني|وريني|روح)|(?:^|\s)(?:وين|فين|اين)(?:\s|$)"
)


def books_query(text: str, tab: str = "") -> dict[str, Any] | None:
    """The ownership-books question in a message, or None. {"source", "by", "year", "repeat"}."""
    fold = _fold(text)
    if not fold or _SHOWISH.search(fold):
        return None
    src = None
    if _TRANSFERS.search(fold):
        src = "transfers"
    elif _GRANTS.search(fold):
        src = "grants"
    elif _STOCK.search(fold):
        src = "stock"
    named = src is not None
    if _NOT_BOOKS.search(fold) and not named:
        return None
    if not named:
        # Unnamed: only on the books' own pages, and only as a question with a split or a count in it.
        if tab not in ("odesk", "books"):
            return None
        src = "transfers" if tab == "books" else "stock"
    if _NOT_BOOKS.search(fold) and re.search(r"\bsold\b|\bsales?\b|\bprices?\b|\bauctions?\b|بيع|مبيعات|سعر|مزاد", fold):
        return None  # "how many transferred plates sold at auction": not a books count
    if _DASHBOARD_NAME.search(fold) and _NAV_ONLY.search(fold) and not any(rx.search(fold) for _, rx in _BY):
        return None  # "take me to the transfers dashboard": navigation
    if not _QUESTION.search(fold) and not named:
        return None
    by = "total"
    for key, rx in _BY:
        if rx.search(fold):
            by = key
            break
    repeat = src == "transfers" and bool(_REPEAT.search(fold))
    year_m = _YEAR.search(fold)
    year = int(year_m.group(1)) if year_m else None
    if by == "total" and not named and not re.search(r"\bhow many\b|\bnumber of\b|\bcount\b|\btotal\b|كم|عدد", fold):
        return None  # "what is this" on the books page is a page question, not a count
    return {"source": src, "by": by, "year": year, "repeat": repeat}


_FOLLOW_LEAD = re.compile(
    r"^\s*(and|what about|how about|now|only|just|then|also|same|instead|for)\b|instead\s*[?.!]?\s*$|"
    r"^\s*(و|طيب|بس|الحين|وش عن|شو عن|ماذا عن|نفس|بدال|بدل)"
)


def books_followup(last: dict[str, Any] | None, text: str, tab: str = "") -> dict[str, Any] | None:
    """'by digits instead', 'and grants?', 'for 2026' after a books chart."""
    if not isinstance(last, dict) or last.get("name") != "data.books":
        return None
    fold = _fold(text)
    words = len(fold.split())
    if words > 7 and not _FOLLOW_LEAD.search(fold):
        return None
    if _NOT_BOOKS.search(fold):
        return None
    args = dict(last.get("args") or {})
    changed = False
    if _TRANSFERS.search(fold):
        args["source"], changed = "transfers", True
    elif _GRANTS.search(fold):
        args["source"], changed = "grants", True
    elif _STOCK.search(fold):
        args["source"], changed = "stock", True
    for key, rx in _BY:
        if rx.search(fold):
            args["by"], changed = key, True
            break
    if re.search(r"\b(all years|every year|overall|in total|all of it)\b|كل السنوات|الكل|المجموع", fold):
        args.pop("year", None)
        changed = True
    year_m = _YEAR.search(fold)
    if year_m:
        args["year"], changed = int(year_m.group(1)), True
    if not changed:
        return None
    args.pop("repeat", None)
    return args


# ------------------------------------------------------------------------------------------------ pages

_PAGE_NAMES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("odesk", re.compile(r"ownership dashboard|ownership dash\b|لوحه الملكيه")),
    ("books", re.compile(r"transfers? dashboard|لوحه التنازل|لوحه التنازلات")),
    ("market", re.compile(r"auction dashboard|\bthe dashboard\b|\bmain dashboard\b|لوحه المزاد|لوحه المعلومات")),
    ("book", re.compile(r"past sales|sold book|sales page|المبيعات السابقه|سجل المبيعات")),
    ("available", re.compile(r"\bunsold\b(?: page| tab| list)?|غير المباعه")),
    ("compare", re.compile(r"compare page|compare tab|\bcompare screen\b|صفحه المقارنه|المقارنه")),
    ("pattern", re.compile(r"auction strategy|strategy page|list builder|استعداد المزاد")),
    ("value", re.compile(r"estimate page|estimate tab|the estimate screen|صفحه التقدير")),
    ("marketplace", re.compile(r"\bmarketplace\b|\bmarket place\b|عروض السوق")),
    ("own", re.compile(r"ownership workflow|ownership page|mulkiya|سير عمل الملكيه|صفحه الملكيه")),
)
_THIS_PAGE = re.compile(
    r"\bthis (?:page|dashboard|screen|tab|view|one)\b|\bthe page\b|\bhere\b|"
    r"هذي الصفحه|هذه الصفحه|هالصفحه|الصفحه هذي|الصفحه هذه|هذي اللوحه|هذه اللوحه|هنا"
)
_PAGE_ASK = re.compile(
    r"\bis (?:this|that|it) (?:all|everything|the whole|complete)\b|\bis that it\b|\ball (?:there is|of it)\b|"
    r"\bwhat(?:'s| is) (?:on|in|shown on|inside)\b|\bwhat (?:does|do) (?:it|this|that|the [a-z ]{3,30}|[a-z ]{3,30}) (?:show|have|cover|contain|include|tell)\b|"
    r"\bwhat can i (?:see|do|find|learn)\b|\bwhat am i (?:looking at|seeing)\b|\bwhat(?:'s| is) (?:this|that) (?:page|dashboard|screen)\b|"
    r"\bexplain (?:this|the) (?:page|dashboard|screen)\b|\btell me about (?:this|the)\b|\bwhat is (?:the )?(?:"
    r"ownership dashboard|transfers? dashboard|auction dashboard|past sales|unsold|auction strategy|estimate page|compare page|marketplace)\b|"
    r"\b(?:does|do) (?:it|this|that|the [a-z ]{3,30}) (?:include|cover|show|have)\b|\bwhere (?:are|is) the\b|"
    r"هل هذا كل|هذا كل شي|هذا كل شيء|هل هذي كل|وش في|ايش في|شو في|وش تعرض|ايش تعرض|شو تعرض|وش هذي|ايش هذي|شو هذي|"
    r"وش هي|ايش هي|شو هي|ما هي|"
    r"وش هذه|اشرح الصفحه|اشرح هذي|وش اقدر|ايش اقدر|شو اقدر|وش فيها|ايش فيها|شو فيها|هل تشمل|هل فيها|وش يعرض|ايش يعرض"
)


def page_question(text: str, tab: str = "") -> str | None:
    """The page a question is about ("is this all in the auction dashboard?"), or None.

    A page question asks what a page holds. It names the page (or says "this page") and has no figure or
    filter in it; "how many sales in 2025 on the auction dashboard" is a data question."""
    fold = _fold(text)
    if not fold or not _PAGE_ASK.search(fold):
        return None
    if _YEAR.search(fold) or re.search(r"\d{2,}", fold):
        return None
    for name, rx in _PAGE_NAMES:
        if rx.search(fold):
            return name
    if _THIS_PAGE.search(fold) or re.search(
        r"^\s*(is this all|is that all|is that everything|is that it|what am i looking at|(?:does|do) (?:it|this|that) (?:include|cover|show|have))\b",
        fold,
    ):
        return tab or "market"
    return None
