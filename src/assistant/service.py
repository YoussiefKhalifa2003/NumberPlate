"""Orchestrate NLU → validated actions → server data tools. Stateless per request."""

from __future__ import annotations

import calendar
import contextvars
import copy
import json
import os
import re
import time
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter, ValidationError

from . import fuzzy, knowledge
from .data_tools import run_data_tool
from .llm import FakeLLM, LLM, OllamaError
from .normalize import (
    _fold,
    parse_amount,
    parse_category,
    parse_kind,
    is_compare,
    is_definition_question,
    two_of_a_kind,
    wants_lowest,
    parse_chart_by,
    parse_chart_by_explicit,
    parse_chart_metric,
    parse_top_n,
    parse_trend_by,
    extract_entities,
    is_keep,
    is_shrug,
    looks_like_question,
    parse_mix_count,
    parse_own_topic,
    parse_tab,
    split_turns,
    wants_export,
    wants_start_strategy,
)
from .prompt import ack_text, ask_text, ask_key_of, compact_prompt, hint_text, system_prompt, wizard_asks
from .registry import CLIENT_NAMES, CONFIRM_NAMES, SERVER_NAMES
from .schema import (
    MAX_LOTS,
    MIN_LOTS,
    SOLD_PATTERNS,
    Action,
    ChatIn,
    PlanOut,
    action_from_dict,
    plan_json_schema,
)

_ACTION_ADAPTER = TypeAdapter(list[Action])
_NUMBER_RE = re.compile(r"\d[\d,]{2,}")
LOOKUP_INTENTS = {
    "count_unsold",
    "count_sold",
    "search_unsold",
    "search_sold",
    "estimate",
    "market_filter",
    "compare",
    "prefs_save",
    "prefs_apply",
    "prefs_clear",
    "ask_typical",
    "ask_total",
    "ask_biggest_auction",
    "ask_latest_auction",
    "ask_auction_count",
    "prefs_show",
    "ask_meta",
    "ask_pulse",
    "ask_trend",
    "ask_breakdown",
    "ask_top",
    "chart_followup",
}
PREFS_INTENTS = {"prefs_save", "prefs_apply", "prefs_clear", "prefs_show"}
DATA_QUESTION_INTENTS = {"ask_typical", "ask_total", "ask_biggest_auction", "ask_latest_auction", "ask_auction_count", "prefs_show", "ask_meta", "ask_pulse", "ask_trend", "ask_breakdown", "ask_top"}
# Actions whose reply the client writes from the real result (count, view, both sides, price).
_CLIENT_REPORTS = {"unsold.search", "sold.search", "market.filter", "compare.show", "estimate.value"}
STRATEGY_KEYS = ("kind", "n_lots", "kind_mix", "patterns", "amount_aed", "date", "proceed", "yes")
_STRAT_RANK = {
    "strategy.set_kind": 0,
    "strategy.set_kind_mix": 1,
    "strategy.set_lots": 2,
    "strategy.set_patterns": 3,
    "strategy.set_date": 4,
    "strategy.set_target": 5,
    "strategy.go_step": 6,
    "strategy.build_list": 7,
    "strategy.export_list": 8,
}


def filling_strategy(entities: dict[str, Any], ui_state: dict[str, Any]) -> bool:
    """True only when this turn is actually filling Auction strategy."""
    if entities.get("smalltalk"):
        return False
    if (entities.get("set_lang") or entities.get("set_theme")) and not any(entities.get(k) for k in STRATEGY_KEYS):
        return False  # "ابي اغير اللغة للانجليزي": "change" here is the language, not the auction list
    if entities.get("change") or entities.get("section") or entities.get("revise") or entities.get("revise_followup"):
        return True
    if entities.get("tab") == "value" or entities.get("intent") == "estimate":
        return False
    if entities.get("intent") in LOOKUP_INTENTS:
        return False
    tab = entities.get("tab")
    if tab and tab != "pattern" and not any(entities.get(k) for k in STRATEGY_KEYS):
        return False
    if any(entities.get(k) for k in STRATEGY_KEYS) or tab == "pattern":
        return True
    return (ui_state.get("tab") or "") == "pattern"


def rules_cover_turn(
    entities: dict[str, Any],
    rule_actions: list[dict[str, Any]],
    strategy_flow: bool,
) -> bool:
    """Skip the GPU when extractors already produced the actions."""
    if entities.get("smalltalk"):
        return False
    if any(a.get("name") == "estimate.value" for a in rule_actions):
        return True
    if entities.get("intent") in LOOKUP_INTENTS and rule_actions:
        return True
    if entities.get("change") or entities.get("section") or entities.get("revise") or entities.get("revise_followup"):
        return True
    if entities.get("last_ask"):
        return True
    if entities.get("tab") in {"market", "pattern", "value", "book", "available", "compare", "own", "books", "odesk", "marketplace"}:
        return True
    if not rule_actions:
        return False
    if entities.get("intent") in LOOKUP_INTENTS:
        return True
    if entities.get("set_lang") in ("en", "ar") or entities.get("set_theme") in ("paper", "night"):
        return True
    if strategy_flow and any(entities.get(k) for k in ("kind", "n_lots", "kind_mix", "patterns", "amount_aed", "date", "proceed")):
        return True
    return False


_KIND_NAMES = {
    "en": {"private": "private", "classic": "classic", "motorcycle": "motorcycle", "all": "all kinds"},
    "ar": {"private": "خصوصي", "classic": "كلاسيك", "motorcycle": "دراجة نارية", "all": "كل الأنواع"},
}
_PATTERN_NAMES = {
    "en": {
        "repdigit": "all same digits (XXX)",
        "palindrome": "palindrome (XYYX)",
        "round": "round (X000)",
        "paired": "paired (XXYY)",
        "alternating": "alternating (XYXY)",
        "sequence": "sequence (1234)",
        "year": "looks like a year",
        "run": "run of identical digits (XXXY)",
        "combination": "meaningful numbers",
        "any": "any distinctive",
    },
    "ar": {
        "repdigit": "كل الأرقام واحدة (XXX)",
        "palindrome": "يُقرأ من الجهتين (XYYX)",
        "round": "رقم مستدير (X000)",
        "paired": "أزواج (XXYY)",
        "alternating": "تبادل (XYXY)",
        "sequence": "تسلسل (1234)",
        "year": "يشبه سنة",
        "run": "تكرار متتالٍ (XXXY)",
        "combination": "أرقام ذات معنى",
        "any": "أي مميّز",
    },
}
_CHANNEL_NAMES = {
    "en": {"live": "live", "electronic": "electronic"},
    "ar": {"live": "حضوري", "electronic": "إلكتروني"},
}
_GLOSS_AR = (
    ("استراتيجية المزاد", "استعداد المزاد"),
    ("استراتيجيه المزاد", "استعداد المزاد"),
    ("خطوات المزاد", "استعداد المزاد"),
    ("البيوع السابقة", "المبيعات السابقة"),
    ("البيوع السابقه", "المبيعات السابقة"),
    ("البيع الوسط", "متوسط المبيعات"),
    ("البيع المعتاد", "متوسط المبيعات"),
    ("السعر المعتاد", "متوسط المبيعات"),
    ("السعر الوسط", "متوسط المبيعات"),
    ("وسط المبيعات", "متوسط المبيعات"),
    ("بيوعاً", "عملية بيع"),
    ("بيعاً", "عملية بيع"),
)
_MONTH_AR = ["", "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
_MONTH_EN = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _money_text(lang: str, n: Any, short: bool = False) -> str:
    try:
        v = int(round(float(n or 0)))
    except (TypeError, ValueError):
        v = 0
    if short and abs(v) >= 1_000_000_000:
        b = v / 1_000_000_000
        num = f"{b:,.2f}".rstrip("0").rstrip(".")
        return f"{num} مليار درهم" if lang == "ar" else f"AED {num} billion"
    if short and abs(v) >= 1_000_000:
        m = v / 1_000_000
        num = f"{m:,.1f}".rstrip("0").rstrip(".")
        return f"{num} مليون درهم" if lang == "ar" else f"AED {num} million"
    s = f"{v:,}"
    return f"{s} درهم" if lang == "ar" else f"AED {s}"


def _sale_count(lang: str, n: Any) -> str:
    try:
        v = int(n or 0)
    except (TypeError, ValueError):
        v = 0
    num = f"{v:,}"
    if lang != "ar":
        return "1 sale" if v == 1 else f"{num} sales"
    if v == 0:
        return "لا مبيعات"
    if v == 1:
        return "عملية بيع واحدة"
    if v == 2:
        return "عمليتا بيع"
    if 3 <= v <= 10:
        return f"{num} عمليات بيع"
    return f"{num} عملية بيع"


def _typical_word(lang: str) -> str:
    return _mean_word(lang)


def _mean_word(lang: str) -> str:
    return "متوسط المبيعات" if lang == "ar" else "average"


def _localize_side_label(lang: str, label: Any) -> str:
    s = str(label or "")
    if lang != "ar" or not s:
        return s
    s = re.sub(r"Auction (\d+) \((\d+)\)", r"المزاد \1 (\2)", s)
    s = s.replace("Electronic", "إلكتروني").replace("Live", "حضوري")
    return s.replace("All sales", "كل المبيعات")


def _side_title(lang: str, res: dict[str, Any]) -> str:
    side = res.get("side") if isinstance(res.get("side"), dict) else None
    if side:
        bits: list[str] = []
        if side.get("auction") is not None:
            year = side.get("year")
            n = int(side["auction"])
            bits.append(f"المزاد {n} ({year})" if lang == "ar" else f"Auction {n} ({year})")
        elif side.get("year") not in (None, "", "all"):
            bits.append(str(int(side["year"])))
        ch = side.get("channel")
        if ch in _CHANNEL_NAMES["en"]:
            bits.append(_CHANNEL_NAMES[lang][ch] if lang == "ar" else _cap(_CHANNEL_NAMES["en"][ch]))
        if bits:
            return " · ".join(bits)
    return _localize_side_label(lang, res.get("label") or "")


def _gloss_reply(lang: str, text: str) -> str:
    """Rewrite leftover site wording so the model cannot leak old Arabic terms."""
    s = str(text or "")
    if not s or lang != "ar":
        return s
    for old, new in _GLOSS_AR:
        s = re.sub(rf"(?<![\u0621-\u064a]){re.escape(old)}", new, s)
    s = s.replace("البيوع", "المبيعات")
    s = re.sub(r"Auction strategy", "استعداد المزاد", s, flags=re.IGNORECASE)
    s = re.sub(r"\bPast sales\b", "المبيعات السابقة", s, flags=re.IGNORECASE)
    s = re.sub(r"AED\s*([\d,.]+)", r"\1 درهم", s)
    s = re.sub(r"\bAED\b", "درهم", s)
    return s


def _date_text(lang: str, iso: Any) -> str:
    s = str(iso or "")
    if len(s) < 10:
        return s
    y, m, d = s[:4], int(s[5:7]), int(s[8:10])
    if lang == "ar":
        return f"{d} {_MONTH_AR[m]} {y}"
    return f"{d} {_MONTH_EN[m]} {y}"


def _slice_label(lang: str, res: dict[str, Any]) -> str:
    """'private 4-digit palindromes, 2025, live' in the reply language."""
    bits: list[str] = []
    kind = res.get("plate_type") or "all"
    digits = res.get("digits")
    pattern = res.get("pattern")
    year = res.get("year")
    channel = res.get("channel")
    auction = res.get("auction")
    if lang == "ar":
        bits.append(_KIND_NAMES["ar"].get(kind, kind))
        if digits:
            bits.append(f"{int(digits)} خانات" if int(digits) > 2 else ("خانتين" if int(digits) == 2 else "خانة واحدة"))
        if pattern:
            bits.append(_PATTERN_NAMES["ar"].get(pattern, pattern))
        if auction is not None:
            bits.append(f"المزاد {int(auction)} ({year})" if year else f"المزاد {int(auction)}")
        elif year:
            bits.append(f"سنة {year}")
        if channel:
            bits.append(_CHANNEL_NAMES["ar"].get(channel, channel))
        return "، ".join(bits)
    head = _KIND_NAMES["en"].get(kind, kind)
    if digits:
        head += f" {int(digits)}-digit"
    if pattern:
        head += f" {_PATTERN_NAMES['en'].get(pattern, pattern)}"
    bits.append(head)
    if auction is not None:
        bits.append(f"auction {int(auction)} ({year})" if year else f"auction {int(auction)}")
    elif year:
        bits.append(str(year))
    if channel:
        bits.append(_CHANNEL_NAMES["en"].get(channel, channel))
    return ", ".join(bits)


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s and s[0].isascii() else s


def _reply_from_tools(lang: str, tool_results: list[dict[str, Any]], intent: str | None = None) -> str:
    for tr in tool_results:
        name = tr.get("name")
        res = tr.get("result") if isinstance(tr.get("result"), dict) else {}
        if not tr.get("ok") and name in ("data.market_summary", "data.auction_catalog", "data.compare_summary", "data.estimate"):
            return ("ما قدرت أحسبها من الملف." if lang == "ar" else "I couldn't work that out from the file.")
        total = res.get("total")
        if name == "data.market_summary":
            label = _slice_label(lang, res)
            n = int(res.get("n_sales") or 0)
            if n == 0:
                return f"لا توجد مبيعات مسجلة لـ {label}." if lang == "ar" else f"No sales on file for {label}."
            mean = _money_text(lang, res.get("mean") if res.get("mean") is not None else res.get("median"))
            tot = _money_text(lang, res.get("total"), short=True)
            sales = _sale_count(lang, n)
            avg = _mean_word(lang)
            span = ""
            if res.get("date_first") and res.get("date_last") and str(res["date_first"])[:4] != str(res["date_last"])[:4]:
                span = f" ({str(res['date_first'])[:4]}-{str(res['date_last'])[:4]})"
            if intent == "ask_total":
                if lang == "ar":
                    return f"{label}: {sales} بمجموع {tot}، {avg} {mean}{span}."
                return f"{_cap(label)}: {sales} totalling {tot}, {avg} {mean}{span}."
            if lang == "ar":
                return f"{label}: {sales}، {avg} {mean}{span}."
            return f"{_cap(label)}: {sales}, {avg} {mean}{span}."
        if name == "data.auction_catalog":
            lots = res.get("biggest_by_lots") or {}
            money = res.get("biggest_by_total") or {}
            if not lots:
                return "لا توجد مزادات في الملف." if lang == "ar" else "No auctions on file."
            same = lots.get("auction_number") == money.get("auction_number") and lots.get("year") == money.get("year")
            tied = int(res.get("lots_tied") or 1)
            ranked = res.get("top_by_total") or []
            ask = (tr.get("args") or {}).get("ask")
            year = (tr.get("args") or {}).get("year")
            if ask == "latest" and res.get("latest"):
                r = res["latest"]
                if lang == "ar":
                    return f"آخر مزاد: المزاد {r.get('auction_number')} في {_date_text('ar', r.get('date'))}، {int(r.get('n') or 0):,} لوحة بمجموع {_money_text('ar', r.get('total'), short=True)}."
                return f"The latest auction was #{r.get('auction_number')} on {_date_text('en', r.get('date'))}: {int(r.get('n') or 0):,} lots, {_money_text('en', r.get('total'), short=True)}."
            if ask == "count":
                n_a = int(res.get("n_auctions") or 0)
                if lang == "ar":
                    head = f"عدد المزادات في {year}: {n_a}." if year else f"عدد المزادات في الملف: {n_a}."
                    return head + (f" أكبرها بالمبلغ المزاد {money.get('auction_number')} ({_money_text('ar', money.get('total'), short=True)})." if money else "")
                head = f"{year} had {n_a} auctions." if year else f"{n_a} auctions on file."
                return head + (f" The biggest by money was #{money.get('auction_number')} ({_money_text('en', money.get('total'), short=True)})." if money else "")
            if int((tr.get("args") or {}).get("limit") or 0) >= 2 and len(ranked) >= 2:
                if lang == "ar":
                    items = "، ".join(f"المزاد {r.get('auction_number')} ({_date_text('ar', r.get('date'))}) {_money_text('ar', r.get('total'), short=True)}" for r in ranked)
                    return f"أكبر {len(ranked)} مزادات بالمبلغ: {items}."
                items = "; ".join(f"#{r.get('auction_number')} ({_date_text('en', r.get('date'))}) {_money_text('en', r.get('total'), short=True)}" for r in ranked)
                return f"Top {len(ranked)} auctions by money: {items}."
            if tied > 1 and money:
                if lang == "ar":
                    return (
                        f"أكبر مزاد بالمبلغ: المزاد {money.get('auction_number')} في {_date_text('ar', money.get('date'))}، "
                        f"{_money_text('ar', money.get('total'), short=True)} من {int(money.get('n') or 0):,} لوحة. "
                        f"بعدد اللوحات يتساوى {tied} مزاداً عند {int(lots.get('n') or 0):,} لوحة، آخرها المزاد {lots.get('auction_number')}."
                    )
                return (
                    f"Biggest by money: #{money.get('auction_number')} on {_date_text('en', money.get('date'))}, "
                    f"{_money_text('en', money.get('total'), short=True)} from {int(money.get('n') or 0):,} lots. "
                    f"By lots it is a tie: {tied} auctions had {int(lots.get('n') or 0):,}, the latest #{lots.get('auction_number')}."
                )
            if lang == "ar":
                first = (
                    f"أكبر مزاد بعدد اللوحات: المزاد {lots.get('auction_number')} في {_date_text('ar', lots.get('date'))}، "
                    f"{int(lots.get('n') or 0):,} لوحة بمجموع {_money_text('ar', lots.get('total'), short=True)}."
                )
                if same or not money:
                    return first
                return first + (
                    f" وأكبر مزاد بالمبلغ: المزاد {money.get('auction_number')} في {_date_text('ar', money.get('date'))}، "
                    f"{_money_text('ar', money.get('total'), short=True)} من {int(money.get('n') or 0):,} لوحة."
                )
            first = (
                f"Biggest auction by lots: #{lots.get('auction_number')} on {_date_text('en', lots.get('date'))}, "
                f"{int(lots.get('n') or 0):,} lots totalling {_money_text('en', lots.get('total'), short=True)}."
            )
            if same or not money:
                return first
            return first + (
                f" Biggest by money: #{money.get('auction_number')} on {_date_text('en', money.get('date'))}, "
                f"{_money_text('en', money.get('total'), short=True)} from {int(money.get('n') or 0):,} lots."
            )
        if name == "data.compare_summary":
            return _compare_reply(lang, res)
        if name == "data.estimate" and res.get("mid") is not None:
            num = res.get("number")
            mid = _money_text(lang, res.get("mid"))
            as_of = res.get("as_of") or {}
            if as_of.get("mid") is not None:
                when = _date_text(lang, as_of.get("date"))
                if lang == "ar":
                    return f"{num}: حوالي {mid} اليوم، وحوالي {_money_text('ar', as_of.get('mid'))} بحلول {when}."
                return f"{num}: about {mid} today, around {_money_text('en', as_of.get('mid'))} by {when}."
            joined = _your_price_line(lang, num, res.get("your"))
            if joined:
                return joined
            return f"{num}: حوالي {mid}." if lang == "ar" else f"{num}: about {mid}."
        if name == "data.market_pulse":
            return _pulse_reply(lang, res)
        if name == "data.trend" and tr.get("ok"):
            return _trend_reply(lang, res)
        if name == "data.breakdown" and tr.get("ok"):
            return _breakdown_reply(lang, res)
        if name == "data.top_sales" and tr.get("ok"):
            return _top_reply(lang, res)
        if name == "data.books" and tr.get("ok"):
            return _books_reply(lang, res)
        if name == "data.prefs_echo":
            p = res.get("prefs") or {}
            if not p:
                return ask_text(lang, "prefs_empty")
            bits = []
            if p.get("kind"):
                bits.append(_KIND_NAMES[lang].get(p["kind"], p["kind"]))
            if p.get("digits"):
                bits.append(f"{p['digits']} خانات" if lang == "ar" else f"{p['digits']}-digit")
            if p.get("patterns"):
                bits.append(", ".join(_PATTERN_NAMES[lang].get(x, x) for x in p["patterns"]))
            if p.get("category_id"):
                bits.append(f"الفئة {p['category_id']}" if lang == "ar" else f"category {p['category_id']}")
            if p.get("budget_aed"):
                bits.append(("الميزانية " if lang == "ar" else "budget ") + _money_text(lang, p["budget_aed"]))
            if p.get("target_date"):
                bits.append(("تاريخ الشراء " if lang == "ar" else "buy by ") + _date_text(lang, p["target_date"]))
            joined = "، ".join(bits) if lang == "ar" else ", ".join(bits)
            return f"تفضيلاتك المحفوظة: {joined}." if lang == "ar" else f"Your saved preferences: {joined}."
        plate_q = str((tr.get("args") or {}).get("q") or "")
        if name in ("data.count_sold", "data.count_unsold") and total is not None and re.fullmatch(r"\d{1,5}", plate_q):
            return _plate_reply(lang, name, plate_q, tr.get("args") or {}, res)
        if name == "data.count_unsold" and total is not None:
            what = _chart_label(lang, tr.get("args") or {}, unsold=True)
            cats = res.get("categories_on_file") or []
            if not total and cats:
                ranges = _ranges(cats, "، " if lang == "ar" else ", ")
                if lang == "ar":
                    return f"لا توجد لوحات غير مباعة في الفئة {(tr.get('args') or {}).get('category_id')}. المخزون غير المباع في الفئات: {ranges}."
                return f"No unsold plates in category {(tr.get('args') or {}).get('category_id')}. Unsold stock is in categories {ranges}."
            if lang == "ar":
                return f"{what}: {_plates_ar(int(total))} غير مباعة."
            return f"{_cap(what)}: {int(total):,} unsold."
        if name == "data.count_sold" and total is not None:
            what = _chart_label(lang, tr.get("args") or {})
            if lang == "ar":
                return f"{what}: {_sale_count('ar', total)}."
            return f"{_cap(what)}: {int(total):,} sold."
        if name == "data.meta":
            n_sales = res.get("n_sales")
            n_unsold = res.get("n_unsold")
            if lang == "ar":
                return f"الملف: {_sale_count('ar', n_sales)}، {n_unsold} غير مباعة."
            return f"On file: {_sale_count('en', n_sales)}, {n_unsold} unsold."
    return ""


def _plates_ar(n: int) -> str:
    """Arabic number agreement: لوحة واحدة، لوحتان، 3 لوحات … 10 لوحات، 11 لوحة."""
    n = int(n)
    if n == 1:
        return "لوحة واحدة"
    if n == 2:
        return "لوحتان"
    if 3 <= n <= 10:
        return f"{n} لوحات"
    return f"{n:,} لوحة"


def _plate_reply(lang: str, name: str, q: str, args: dict[str, Any], res: dict[str, Any]) -> str:
    """One plate number's own record: its auction sales (newest first), or whether it is in unsold stock."""
    ar = lang == "ar"
    total = int(res.get("total") or 0)
    rows = res.get("sample") or []
    cat = args.get("category_id")
    kind = args.get("plate_type") if args.get("plate_type") not in (None, "", "all") else None
    if cat:
        who = f"{q} في الفئة {cat}" if ar else f"{q} in category {cat}"
    elif kind:
        who = f"{q} ({_KIND_NAMES['ar' if ar else 'en'].get(kind, kind)})"
    else:
        who = q

    def where(r: dict[str, Any]) -> str:
        if r.get("plate_type") == "private":
            return f"الفئة {r.get('category_id')}" if ar else f"category {r.get('category_id')}"
        return _KIND_NAMES["ar" if ar else "en"].get(str(r.get("plate_type")), str(r.get("plate_type")))

    if name == "data.count_unsold":
        if not total:
            return f"اللوحة {who} ليست في المخزون غير المباع." if ar else f"{who} is not in unsold stock."
        cats = sorted({int(r["category_id"]) for r in rows if r.get("plate_type") == "private" and r.get("category_id") is not None})
        some = "منها" if ar else "including"
        where_txt = ""
        if cats:
            ranges = _ranges(cats, "، " if ar else ", ")
            where_txt = (f"، {some} الفئات {ranges}" if total > len(rows) else f" في الفئات {ranges}") if ar else (
                f", {some} categories {ranges}" if total > len(rows) else f", in categories {ranges}"
            )
        if ar:
            return f"اللوحة {who} موجودة في المخزون غير المباع: {_plates_ar(total)}{where_txt}."
        return f"{who} is in unsold stock: {total:,} plate{'s' if total != 1 else ''}{where_txt}."
    if not total:
        return f"لا يوجد بيع في المزاد للوحة {who} في الملف." if ar else f"{who} has no auction sale on file."
    # The search deals kinds in turn for the page, so the newest sale is found by date, not by position.
    last = max(rows, key=lambda r: str(r.get("sale_date") or "")) if rows else None
    if ar:
        times = {1: "مرة واحدة", 2: "مرتين"}.get(total, f"{total} مرات" if total <= 10 else f"{total:,} مرة")
        out = f"اللوحة {who} انباعت {times} في المزاد."
        if last:
            out += f" آخر مرة: {where(last)} في {_date_text('ar', last.get('sale_date'))} بـ {_money_text('ar', last.get('sale_value'))}."
    else:
        times = "once" if total == 1 else f"{total:,} times"
        out = f"{who} sold {times} at auction."
        if last:
            out += f" Most recently: {where(last)} on {_date_text('en', last.get('sale_date'))} for {_money_text('en', last.get('sale_value'))}."
    if len(rows) > 1:
        hi = max(rows, key=lambda r: int(r.get("sale_value") or 0))
        if hi is not last:
            if ar:
                out += f" الأعلى: {_money_text('ar', hi.get('sale_value'))} ({where(hi)}، {_date_text('ar', hi.get('sale_date'))})."
            else:
                out += f" Highest: {_money_text('en', hi.get('sale_value'))} ({where(hi)}, {_date_text('en', hi.get('sale_date'))})."
    return out


_PULSE_NAMES = {
    "en": {
        "repdigit": "all-same-digit",
        "palindrome": "palindrome",
        "round": "round-number",
        "paired": "paired (XXYY)",
        "alternating": "alternating (XYXY)",
        "sequence": "sequence",
        "year": "year-like",
        "run": "run (XXXY)",
        "combination": "meaningful-number",
    },
    "ar": {
        "repdigit": "الأرقام المتماثلة",
        "palindrome": "الطردي العكسي",
        "round": "الأرقام الدائرية",
        "paired": "الأزواج (XXYY)",
        "alternating": "التبادل (XYXY)",
        "sequence": "التسلسل",
        "year": "أرقام السنوات",
        "run": "التكرار المتتالي (XXXY)",
        "combination": "الأرقام ذات المعنى",
    },
}


def _li(name: str) -> str:
    """Arabic لـ + الـ joins as لل (للأرقام), not لـالأرقام."""
    return "لل" + name[2:] if name.startswith("ال") else "لـ" + name


_CHART_TOOLS = {"data.trend", "data.breakdown", "data.top_sales", "data.compare_summary"}
_COUNT_TOOLS = {"data.count_sold", "data.count_unsold"}
_SUITS = re.compile(
    r"\b(?:suits?|suited|suitable|fits?|best for|good for|works? best|go for|pick for|choose for)\b|"
    r"مناسب|المناسب|يناسب|تناسب|انسب|أنسب|يصلح|تصلح"
)
_SHOW_VERB = re.compile(
    r"\b(show|open|take me|go to|pull up|bring up|display|filter|list|find|switch|navigate|jump to|lemme see|let me see|"
    r"put|set|sort)\b|(اعرض|افتح|ودني|وديني|خذني|ورني|وريني|فلتر|رتب|حط|ابي اشوف|ابغى اشوف|خلني اشوف|نشوف)"
)
_QUESTIONISH = re.compile(
    r"^\s*(how|what|which|who|when|is|are|did|does|do|was|were|has|have|can you tell|tell me)\b|[?؟]|"
    r"(?:^|\s)(كم|كيف|وش|ايش|شو|شنو|هل|متى|ماذا|اي|أي|قارن|قارني)(?:\s|$)"
)
_FOLLOW_LEAD = re.compile(
    r"^\s*(and|what about|how about|same|now|only|just|then|also|but|for|in)\b|"
    r"^\s*(و|طيب|نفس|بس|الحين|وش عن|شو عن|ماذا عن|طيب و|وبالنسبة|بالنسبة)"
)


def _slice_args(entities: dict[str, Any]) -> dict[str, Any]:
    """The slice of the sold book a question names: kind, digits, pattern, channel, category, year."""
    out: dict[str, Any] = {}
    kind = entities.get("kind")
    if kind in ("private", "classic", "motorcycle"):
        out["plate_type"] = kind
    d = entities.get("digits")
    if d in (1, 2, 3, 4, 5):
        out["digits"] = int(d)
    pat = entities.get("sold_pattern")
    if pat in SOLD_PATTERNS:
        out["pattern"] = pat
    if entities.get("channel") in ("live", "electronic"):
        out["channel"] = entities["channel"]
    cat = entities.get("category")
    if isinstance(cat, int) and 1 <= cat <= 50:
        out["category_id"] = cat
    y = entities.get("year")
    if y and str(y).isdigit():
        out["year"] = int(y)
    for k_ent, k_arg in (("price_min", "min_price"), ("price_max", "max_price")):
        if isinstance(entities.get(k_ent), int) and entities[k_ent] > 0:
            out[k_arg] = entities[k_ent]  # "palindromes that sold for over 1 million, by year"
    return out


def _latest_year_with(month: int) -> int:
    """The latest year whose `month` has sales on file: "show december" while this year's December is to come."""
    try:
        from .charts_data import data_end_month

        end_y, end_m = data_end_month()
    except Exception:
        end_y, end_m = date.today().year, date.today().month
    return end_y if int(month) <= end_m else end_y - 1


def _market_from(a: dict[str, Any], **extra: Any) -> dict[str, Any]:
    m: dict[str, Any] = {"name": "market.filter", "plate_type": a.get("plate_type") or "all"}
    for k in ("digits", "channel", "pattern", "category_id"):
        if a.get(k) is not None:
            m[k] = a[k]
    m["year"] = str(a["year"]) if a.get("year") else "all"
    if a.get("metric") == "n":
        m["metric"] = "n"
    m.update({k: v for k, v in extra.items() if v is not None})
    return m


def _sold_from(a: dict[str, Any], **extra: Any) -> dict[str, Any]:
    m: dict[str, Any] = {"name": "sold.search", "plate_type": a.get("plate_type") or "all"}
    for k in ("digits", "channel", "pattern", "category_id"):
        if a.get(k) is not None:
            m[k] = a[k]
    if a.get("year"):
        m["year"] = str(a["year"])
    m.update({k: v for k, v in extra.items() if v is not None})
    return m


def _show_for(a: dict[str, Any], result: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """What "Show on page" runs for an answer drawn in the chat."""
    name = a.get("name")
    if a.get("min_price") or a.get("max_price"):
        return []  # no page filters the sold book by price from here: a page without the band would mislead
    if a.get("month") and (name in ("data.count_sold", "data.top_sales") or not a.get("year")):
        return []  # Past sales has no month filter, and the dashboard filters a month only inside one year
    if name == "data.trend":
        return [{"name": "navigate", "tab": "market"}, _market_from(a, month=a.get("month"))]
    if name == "data.breakdown":
        by = a.get("by") or "pattern"
        if a.get("month") and not a.get("year"):
            return []  # one calendar month across the years: the dashboard filters a month only inside a year
        return [{"name": "navigate", "tab": "market"}, _market_from(a, group_by=by, month=a.get("month"))]
    if name == "data.top_sales":
        return [{"name": "navigate", "tab": "book"}, _sold_from(a, sort="price")]
    if name == "data.compare_summary":
        c = {"name": "compare.show", "a": a.get("a") or {}, "b": a.get("b") or {}, "plate_type": a.get("plate_type") or "all"}
        for k in ("digits", "pattern"):
            if a.get(k) is not None:
                c[k] = a[k]
        return [{"name": "navigate", "tab": "compare"}, c]
    if name == "data.market_summary":
        return [{"name": "navigate", "tab": "market"}, _market_from(a)]
    if name == "data.market_pulse":
        return [{"name": "navigate", "tab": "market"}, _market_from(a, group_by="pattern")]
    if name == "data.count_unsold":
        u = {"name": "unsold.search", "plate_type": a.get("plate_type") or "all"}
        for k in ("digits", "q", "pattern", "category_id"):
            if a.get(k):
                u[k] = a[k]
        return [{"name": "navigate", "tab": "available"}, u]
    if name == "data.count_sold":
        return [{"name": "navigate", "tab": "book"}, _sold_from(a, auction=a.get("auction"), q=a.get("q"))]
    if name == "data.auction_catalog" and result:
        top = (result.get("latest") if a.get("ask") == "latest" else None) or result.get("biggest_by_total") or result.get("biggest_by_lots") or {}
        if top.get("auction_number") is not None:
            return [{"name": "navigate", "tab": "book"}, {"name": "sold.search", "plate_type": a.get("plate_type") or "all", "auction": str(top["auction_number"]), "year": str(top.get("year") or "") or None, "sort": "price"}]
    if name == "data.estimate" and a.get("number"):
        e = {"name": "estimate.value", "number": str(a["number"]), "plate_type": a.get("plate_type") or "private"}
        if a.get("category_id") is not None:
            e["category_id"] = a["category_id"]
        if a.get("date"):
            e["date"] = a["date"]
        return [e]
    return []


def _typed(actions: list[dict[str, Any]]) -> list[Action]:
    out: list[Action] = []
    for a in actions:
        try:
            out.append(action_from_dict({k: v for k, v in a.items() if v is not None}))
        except (ValidationError, ValueError):
            continue
    return out


_NAMES_DATA = re.compile(r"(?<!\d)(?:19[5-9]\d|20[0-3]\d)(?!\d)|\bauction\s*#?\s*\d|مزاد\s*#?\s*\d")


def _draw_policy(actions: list[dict[str, Any]], text: str, tab_now: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Show or draw, by the wording.

    "show / open / take me / filter / sort" -> the page changes (a drawing tool turns into its page view).
    "how / which / how much / compare / trend" -> the answer is drawn in the chat, and the page view
    becomes the Show-on-page target. Anything else keeps the rules' choice.
    """
    fold = _fold(text)
    show_verb = bool(_SHOW_VERB.search(fold))
    if show_verb:
        out: list[dict[str, Any]] = []
        for a in actions:
            if a.get("name") in ("data.trend", "data.breakdown", "data.top_sales", "data.compare_summary"):
                out.extend(_show_for(a))
            elif a.get("name") == "data.auction_catalog":
                # "show past sales in the latest auction": Past sales, filtered to that auction night.
                ran = run_data_tool("data.auction_catalog", {k: v for k, v in a.items() if k != "name"})
                view = _show_for(a, ran.get("result") if ran.get("ok") else None)
                out.extend(view or [a])
            else:
                out.append(a)
        # One navigate per page, in the order it first appears.
        seen, dedup = set(), []
        for a in out:
            key = (a.get("name"), a.get("tab")) if a.get("name") == "navigate" else None
            if key and key in seen:
                continue
            if key:
                seen.add(key)
            dedup.append(a)
        return dedup, []
    drawn_tools = {
        "data.trend", "data.breakdown", "data.top_sales", "data.compare_summary", "data.market_summary",
        "data.market_pulse", "data.count_unsold", "data.count_sold", "data.auction_catalog",
    }
    # The rules already chose a data answer ("plates sold in 2025 broken down by pattern", "could you tell me how
    # many sold in 2023"): that is a question too, worded or not.
    asking = bool(_QUESTIONISH.search(fold)) or is_compare(text) or any(a.get("name") in drawn_tools for a in actions)
    two_sides = any(a.get("name") == "compare.show" and a.get("a") and a.get("b") for a in actions)
    if not asking or (is_definition_question(text) and not two_sides):
        # "what does XYXY mean" is for the guide, not a chart. "how does 2025 compare to 2024" names
        # data, so it is a question about numbers.
        return actions, []
    if any(a.get("name") in drawn_tools for a in actions):
        # A question answered with a drawing: the page stays where it is; Show on page opens it.
        kept = [a for a in actions if a.get("name") != "navigate"]
        return kept, [{"name": "__drawn__"}]
    out, show = [], []
    for a in actions:
        name = a.get("name")
        if name == "compare.show" and tab_now != "compare":
            d = {"name": "data.compare_summary", "a": a.get("a") or {}, "b": a.get("b") or {}, "plate_type": a.get("plate_type") or "all"}
            for k in ("digits", "pattern"):
                if a.get(k) is not None:
                    d[k] = a[k]
            out.append(d)
            show = [{"name": "navigate", "tab": "compare"}, a]
        elif name == "market.filter" and not a.get("reset") and re.search(r"\b(how|which|what)\b|كم|كيف|وش|ايش|شو", fold):
            d = {"name": "data.trend"}
            for k in ("plate_type", "digits", "channel", "pattern"):
                if a.get(k) not in (None, "all"):
                    d[k] = a[k]
            if a.get("year") and str(a["year"]).isdigit():
                d["year"] = int(a["year"])
            d["metric"] = a.get("metric") if a.get("metric") in ("n", "aed") else (parse_chart_metric(text) or "aed")
            if a.get("group_by") and a.get("group_by") != "digits":
                d = {**d, "name": "data.breakdown", "by": a["group_by"]}
            else:
                d["by"] = "month"
            if a.get("month"):
                d["month"] = int(a["month"])  # the month asked about stays in the answer drawn
            out.append(d)
            show = [{"name": "navigate", "tab": "market"}, a]
        elif name in ("sold.search", "unsold.search") and re.fullmatch(r"\d{1,5}", str(a.get("q") or "")):
            # "has 7777 been sold before?", "how much did 7777 sell for?", "is 8888 still unsold?": that plate's own
            # sales (or stock), in the chat. The search is the Show-on-page target.
            tool = "data.count_sold" if name == "sold.search" else "data.count_unsold"
            keep = ("plate_type", "category_id", "digits") + (("year", "auction", "channel") if name == "sold.search" else ())
            out.append({"name": tool, "q": str(a["q"]), **{k: a[k] for k in keep if a.get(k) not in (None, "", "all")}})
            show = [{"name": "navigate", "tab": "book" if name == "sold.search" else "available"}, a]
        elif name == "navigate" and a.get("tab") in ("book", "available") and any(
            x.get("name") in ("sold.search", "unsold.search") and re.fullmatch(r"\d{1,5}", str(x.get("q") or "")) for x in actions
        ):
            continue  # the plate is answered in the chat; Show on page opens its search
        elif name == "navigate" and a.get("tab") in ("market", "compare") and any(
            x.get("name") in ("compare.show", "market.filter") for x in actions
        ):
            continue  # the page is not changing now; Show on page will open it
        else:
            out.append(a)
    if not show:
        return actions, []
    return out, show


_TREND_MONTHLY = re.compile(r"by month|monthly|per month|each month|month by month|كل شهر|شهري|شهريا|حسب الشهر|حسب الشهور")
_ALL_PLATES = re.compile(r"\ball plates\b|\bevery plate\b|\bany plate\b|كل اللوحات|جميع اللوحات|لكل اللوحات")
_ALL_KINDS = re.compile(r"\ball kinds\b|كل الانواع")
_ALL_YEARS = re.compile(r"\ball years\b|كل السنوات|كل السنين")
_SLICE_KEYS = ("plate_type", "digits", "pattern", "channel", "category_id", "year", "min_price", "max_price")


def _valid_action(out: dict[str, Any]) -> dict[str, Any] | None:
    clean = {k: v for k, v in out.items() if v is not None}
    try:
        action_from_dict(clean)
    except (ValidationError, ValueError):
        return None
    return clean


def _compare_followup(args: dict[str, Any], sl: dict[str, Any], all_plates: bool, all_kinds: bool) -> None:
    """Year against year, Live against Electronic... changed by a follow-up, side by side."""
    for side in ("a", "b"):
        if not isinstance(args.get(side), dict):
            args.pop(side, None)
    if all_plates or all_kinds:
        for k in ("plate_type", "pattern", "digits") if all_plates else ("plate_type",):
            args.pop(k, None)
    for k in ("plate_type", "digits", "pattern"):
        if k in sl:
            args[k] = sl[k]
    a, b = dict(args.get("a") or {}), dict(args.get("b") or {})
    if sl.get("channel"):
        # "just electronic": both sides electronic
        a["channel"] = b["channel"] = sl["channel"]
    elif all_plates:
        a.pop("channel", None)
        b.pop("channel", None)
    plain = all(set(k for k, v in side.items() if v is not None) <= {"year", "channel"} and side.get("year") for side in (a, b))
    y = sl.get("year")
    if y and plain and int(y) not in (int(a["year"]), int(b["year"])):
        b["year"] = int(y)  # "and 2023?" after "2025 vs 2024": keep the first side, the second becomes 2023
    if a:
        args["a"] = a
    if b:
        args["b"] = b


def _chart_followup(lq: Any, text: str, entities: dict[str, Any]) -> dict[str, Any] | None:
    """'and 2024?', 'now classics', 'by year', 'show the average instead', 'top 5 instead' after a chart.

    Only what the follow-up names changes, and the rest of the last chart is kept, also when the chart
    type changes ("by month instead" after a top-10 list keeps its filters). A follow-up that names what
    is already drawn redraws the same chart instead of falling through to a page action.
    """
    if not isinstance(lq, dict) or lq.get("name") not in _CHART_TOOLS | _COUNT_TOOLS | {"data.market_summary", "data.market_pulse"}:
        return None
    fold = _fold(text)
    q = str(entities.get("q") or "")
    named_plate = re.search(r"plate|لوحة|لوحه|رقم", fold)
    if re.fullmatch(r"(19|20)\d\d", q) and not named_plate:
        # "and 2025?" right after a chart: a year, even on a screen where a lone number is a plate.
        entities = {**entities, "q": None, "year": q}
    if not entities.get("year"):
        m_year = re.search(r"(?<!\d)(19[5-9]\d|20[0-3]\d)(?!\d)", fold)
        if m_year and not re.search(r"(?:plate|لوحة|لوحه|رقم)\s*#?\s*" + m_year.group(1), fold):
            entities = {**entities, "year": m_year.group(1), "q": None if entities.get("q") == m_year.group(1) else entities.get("q")}
    words = fold.split()
    metric = parse_chart_metric(text)
    trend_by = "year" if parse_trend_by(text) == "year" else ("month" if _TREND_MONTHLY.search(fold) else None)
    by_dim = parse_chart_by_explicit(text)
    top_n = parse_top_n(text)
    switch = bool(metric or trend_by or by_dim or top_n)
    if _SHOW_VERB.search(fold) and not (switch and len(words) <= 6):
        return None  # "show me palindromes" changes the page; "show the average instead" changes the chart
    if entities.get("tab") or entities.get("compare") or entities.get("q"):
        return None
    if any(entities.get(k) for k in ("n_lots", "amount_aed", "date", "kind_mix", "proceed", "yes", "smalltalk")):
        return None
    q_intent = entities.get("intent")
    if q_intent not in (None, "market_filter", "search_sold", "search_unsold", "ask_trend", "ask_breakdown", "ask_total", "ask_typical", "ask_top"):
        return None
    name = lq["name"]
    pair = two_of_a_kind(text)
    if pair and (name != "data.breakdown" or (lq.get("args") or {}).get("by") != pair["by"]):
        return None  # "what about classics vs privates" after a pattern split: a new pair, a new chart
    # A follow-up reads like one: "and 2024?", "now classics", "count instead", or a few words. A whole
    # question ("which kind brings in the most money") is a new question, even right after a chart.
    lead = bool(_FOLLOW_LEAD.search(fold)) or bool(re.search(r"\binstead\b|\brather\b|بدل|بدال", fold))
    if not lead:
        if len(words) > 5:
            return None
        own = {"data.trend": "ask_trend", "data.breakdown": "ask_breakdown", "data.top_sales": "ask_top"}.get(name)
        if q_intent in ("ask_trend", "ask_breakdown", "ask_top") and q_intent != own and not (by_dim or trend_by or top_n):
            return None  # "how did classics do" after a split: a new chart, not this one changed
    args = {k: v for k, v in (lq.get("args") or {}).items() if k != "name"}
    sl = {k: v for k, v in _slice_args(entities).items() if not (k == "plate_type" and v == "all")}
    all_plates = bool(_ALL_PLATES.search(fold))
    all_kinds = entities.get("kind") == "all" or bool(_ALL_KINDS.search(fold))
    all_years = bool(_ALL_YEARS.search(fold))
    if not (sl or switch or all_plates or all_kinds or all_years):
        return None
    if name in _COUNT_TOOLS:
        return _count_followup(
            name, args, sl, trend_by=trend_by, by_dim=by_dim, top_n=top_n, metric=metric,
            all_plates=all_plates, all_kinds=all_kinds, all_years=all_years,
        )
    keep_metric = args.get("metric") if args.get("metric") in ("aed", "n", "avg") else "aed"

    # A different kind of chart, same filters.
    target = name
    if trend_by and name not in ("data.trend", "data.compare_summary"):
        target = "data.trend"
    elif by_dim and name != "data.breakdown":
        target = "data.breakdown"
    elif top_n and name != "data.top_sales":
        target = "data.top_sales"
    if target != name:
        base = {k: args[k] for k in _SLICE_KEYS if args.get(k) not in (None, "", "all")}
        if all_plates:
            for k in ("plate_type", "pattern", "digits", "category_id", "channel"):
                base.pop(k, None)
        if all_kinds:
            base.pop("plate_type", None)
        if all_years:
            base.pop("year", None)
        base.update(sl)
        out: dict[str, Any] = {"name": target, **base}
        if target == "data.trend":
            out.update(by=trend_by, metric=metric or keep_metric)
            if trend_by == "year":
                out.pop("year", None)
        elif target == "data.breakdown":
            out.update(by=by_dim, metric=metric or keep_metric)
            if by_dim == "kind":
                out.pop("plate_type", None)
        else:
            out["n"] = top_n
            if out.get("plate_type") not in (None, "private"):
                out.pop("category_id", None)  # categories are private plates only
        return _valid_action(out)

    if name == "data.compare_summary":
        _compare_followup(args, sl, all_plates, all_kinds)
        return _valid_action({"name": name, **args})
    if all_kinds:
        args.pop("plate_type", None)
    if all_plates:
        for k in ("plate_type", "pattern", "digits", "category_id", "channel"):
            args.pop(k, None)
    if all_years:
        args.pop("year", None)
    for k, v in sl.items():
        args[k] = v
    if metric and name in ("data.trend", "data.breakdown"):
        args["metric"] = metric
    if name == "data.trend" and trend_by:
        args["by"] = trend_by
        if trend_by == "year":
            args.pop("year", None)
    if name == "data.breakdown":
        if by_dim:
            args["by"] = by_dim
        if args.get("by") == "kind" and sl.get("plate_type"):
            args["by"] = "pattern"  # a split by kind inside one kind is one bar; split that kind by pattern
        if args.get("by") == "kind":
            args.pop("plate_type", None)
    if name == "data.top_sales" and top_n:
        args["n"] = top_n
    return _valid_action({"name": name, **args})


def _count_followup(
    name: str,
    args: dict[str, Any],
    sl: dict[str, Any],
    *,
    trend_by: str | None,
    by_dim: str | None,
    top_n: int | None,
    metric: str | None,
    all_plates: bool,
    all_kinds: bool,
    all_years: bool,
) -> dict[str, Any] | None:
    """'and 2024?', 'now classics', 'split by month', 'top 5 of these' right after a count: the same plates,
    with only what the follow-up names changed. A count of sold plates can become a chart of them; the
    unsold list has no dates or channels, so it only takes a new slice."""
    base = {k: args[k] for k in _SLICE_KEYS if args.get(k) not in (None, "", "all")}
    if all_plates:
        for k in ("plate_type", "pattern", "digits", "category_id", "channel"):
            base.pop(k, None)
    if all_kinds:
        base.pop("plate_type", None)
    if all_years:
        base.pop("year", None)
    base.update(sl)
    if base.get("plate_type") not in (None, "private"):
        base.pop("category_id", None)  # categories are private plates only
    if name == "data.count_unsold":
        if trend_by or by_dim or top_n or metric or sl.get("year") or sl.get("channel"):
            return None
        out = {k: v for k, v in base.items() if k in ("plate_type", "digits", "pattern", "category_id")}
        if args.get("q"):
            out["q"] = args["q"]
        return _valid_action({"name": name, **out})
    if base.get("year") is not None:
        base["year"] = int(base["year"])
    month_now = args.get("month")  # "how many sold in December": the month stays through the follow-ups
    if trend_by:
        out = {"name": "data.trend", **base, "by": trend_by, "metric": metric or "n"}
        if month_now:
            out["month"] = month_now
            out["by"] = "month" if (trend_by == "month" and base.get("year")) else "year"
        if out["by"] == "year":
            out.pop("year", None)
        return _valid_action(out)
    if by_dim:
        out = {"name": "data.breakdown", **base, "by": by_dim, "metric": metric or "n"}
        if month_now and by_dim != "month":
            out["month"] = month_now
        if by_dim == "kind":
            out.pop("plate_type", None)
        return _valid_action(out)
    if top_n:
        return _valid_action({"name": "data.top_sales", **base, "n": top_n})
    if metric:
        return None  # "the money instead" after a count is a new question, not this count changed
    out = {"name": name, **base}
    if month_now:
        out["month"] = month_now
    if out.get("year") is not None:
        out["year"] = str(out["year"])
    for k in ("q", "auction"):
        if args.get(k):
            out[k] = args[k]
    return _valid_action(out)


def _chart_label(lang: str, sl: dict[str, Any], *, unsold: bool = False) -> str:
    """'palindrome plates in 2025', 'private 4-digit plates, live' / 'لوحات الطردي العكسي في 2025'."""
    kind = sl.get("plate_type") if sl.get("plate_type") not in (None, "all") else None
    digits = sl.get("digits")
    pattern = sl.get("pattern")
    channel = sl.get("channel")
    cat = sl.get("category_id")
    year = sl.get("year")
    if lang == "ar":
        kind_ar = {"private": "الخصوصي", "classic": "الكلاسيك", "motorcycle": "الدراجات النارية"}
        if kind:
            bits = [f"لوحات {kind_ar.get(kind, kind)}"]
        elif pattern:
            bits = [f"لوحات {_PULSE_NAMES['ar'].get(pattern, pattern)}"]
            pattern = None
        else:
            bits = ["اللوحات"]
        if digits:
            n = int(digits)
            bits.append("ذات خانة واحدة" if n == 1 else ("ذات خانتين" if n == 2 else f"ذات {n} خانات"))
        if pattern:
            bits.append(f"من نمط {_PULSE_NAMES['ar'].get(pattern, pattern)}")
        if cat:
            bits.append(f"الفئة {cat}")
        if channel:
            bits.append(_CHANNEL_NAMES["ar"].get(channel, channel))
        lo_p, hi_p = sl.get("min_price"), sl.get("max_price")
        if lo_p and hi_p:
            bits.append(f"بين {_money_text('ar', lo_p, short=True)} و{_money_text('ar', hi_p, short=True)}")
        elif lo_p:
            bits.append(f"بأكثر من {_money_text('ar', lo_p, short=True)}")
        elif hi_p:
            bits.append(f"بأقل من {_money_text('ar', hi_p, short=True)}")
        month = sl.get("month")
        if month:
            bits.append(f"في {_MONTH_AR[int(month)]} {year}" if year else f"في {_MONTH_AR[int(month)]} (كل السنوات)")
        elif year:
            bits.append(f"في {year}")
        return " ".join(bits)
    words = []
    if digits:
        words.append(f"{int(digits)}-digit")
    if kind:
        words.append(_KIND_NAMES["en"].get(kind, kind))
    if pattern:
        words.append(_PULSE_NAMES["en"].get(pattern, pattern))
    head = (" ".join(words) + " plates") if words else "all plates"
    if cat:
        head += f" in category {cat}"
    if channel:
        head += f", {_CHANNEL_NAMES['en'].get(channel, channel)}"
    lo_p, hi_p = sl.get("min_price"), sl.get("max_price")
    if lo_p and hi_p:
        head += f" between {_money_text('en', lo_p, short=True)} and {_money_text('en', hi_p, short=True)}"
    elif lo_p:
        head += f" over {_money_text('en', lo_p, short=True)}"
    elif hi_p:
        head += f" under {_money_text('en', hi_p, short=True)}"
    month = sl.get("month")
    if month:
        head += f" in {_MONTH_EN[int(month)]} {year}" if year else f" in {calendar.month_name[int(month)]} (all years)"
    elif year:
        head += f" in {year}"
    return head


def _trend_reply(lang: str, res: dict[str, Any]) -> str:
    label = _chart_label(lang, res.get("slice") or {})
    n = int(res.get("n") or 0)
    if not n:
        return f"لا توجد مبيعات لـ{label}." if lang == "ar" else f"No sales on file for {label}."
    best = res.get("best") or {}
    metric = res.get("metric") or "aed"
    if best.get("month"):
        when = f"{_MONTH_AR[best['month']]} {best['year']}" if lang == "ar" else f"{_MONTH_EN[best['month']]} {best['year']}"
    else:
        when = str(best.get("x") or "")

    def fmt(v: Any) -> str:
        if metric == "n":
            return _sale_count(lang, v)
        return _money_text(lang, v, short=True)

    unit = ("شهر" if res.get("by") == "month" else "سنة") if lang == "ar" else ("month" if res.get("by") == "month" else "year")
    several = len(res.get("points") or []) > 1  # one month of one year has no "best" of anything
    if lang == "ar":
        head = f"{label}: {_sale_count('ar', n)} بمجموع {_money_text('ar', res.get('total'), short=True)}"
        tail = f". أفضل {unit}: {when} ({fmt(best.get('value'))})." if best and several else "."
        return head + tail
    head = f"{_cap(label)}: {_sale_count('en', n)}, {_money_text('en', res.get('total'), short=True)} in total"
    tail = f". Best {unit}: {when} ({fmt(best.get('value'))})." if best and several else "."
    return head + tail


_DIM_EN = {"pattern": "pattern", "digits": "digit length", "kind": "kind", "category": "category", "channel": "live or electronic", "month": "calendar month"}
_DIM_AR = {"pattern": "النمط", "digits": "عدد الخانات", "kind": "النوع", "category": "الفئة", "channel": "طريقة البيع", "month": "الشهر"}


def _row_name(lang: str, by: str, row: dict[str, Any]) -> str:
    key = str(row.get("key"))
    if key == "other_tail":
        return "أخرى" if lang == "ar" else "other"
    if by == "pattern":
        if key == "other":
            return "بلا نمط مميز" if lang == "ar" else "no special pattern"
        if key == "786":
            return "رقم 786" if lang == "ar" else "the number 786"
        return _PULSE_NAMES["ar" if lang == "ar" else "en"].get(key, key)
    if by == "kind":
        return _KIND_NAMES["ar" if lang == "ar" else "en"].get(key, key)
    if by == "channel":
        return _CHANNEL_NAMES["ar" if lang == "ar" else "en"].get(key, key)
    if by == "digits":
        return (f"{key} خانات" if lang == "ar" else f"{key}-digit")
    if by == "month" and key.isdigit():
        return _MONTH_AR[int(key)] if lang == "ar" else calendar.month_name[int(key)]
    if by == "category":
        if key == "na":
            return "غير الخصوصي" if lang == "ar" else "non-private"
        return (f"الفئة {key}" if lang == "ar" else f"category {key}")
    return key


def _pair_reply(lang: str, res: dict[str, Any]) -> str | None:
    """"repdigits vs palindromes": answer the pair first, the rest of the split is on the card."""
    focus = res.get("focus") or []
    rows = {str(r.get("key")): r for r in (res.get("rows") or [])}
    if len(focus) != 2 or not all(k in rows for k in focus):
        return None
    by = res.get("by") or "pattern"
    metric = res.get("metric") or "aed"
    hi, lo = sorted((rows[k] for k in focus), key=lambda r: -(r.get("value") or 0))
    n_hi, n_lo = _row_name(lang, by, hi), _row_name(lang, by, lo)
    if lang != "ar" and by in ("pattern", "kind"):
        n_hi, n_lo = f"{n_hi} plates", f"{n_lo} plates"
    if metric == "n":
        v_hi, v_lo = _sale_count(lang, hi.get("value")), _sale_count(lang, lo.get("value"))
    else:
        v_hi, v_lo = _money_text(lang, hi.get("value"), short=True), _money_text(lang, lo.get("value"), short=True)
    if lang == "ar":
        what = {"avg": "بمتوسط", "n": "بعدد مبيعات", "aed": "بمجموع"}[metric]
        return f"{n_hi} أعلى {what} {v_hi}، مقابل {v_lo} لـ{n_lo}."
    lead = {"avg": "sell for more on average", "n": "sell more often", "aed": "bring in more money"}[metric]
    return f"{_cap(n_hi)} {lead}: {v_hi} against {v_lo} for {n_lo}."


def _breakdown_reply(lang: str, res: dict[str, Any]) -> str:
    pair = _pair_reply(lang, res)
    if pair:
        return pair
    rows = [r for r in (res.get("rows") or []) if r.get("key") not in ("other", "other_tail")] or (res.get("rows") or [])
    if not rows:
        return "لا توجد مبيعات لهذا التقسيم." if lang == "ar" else "No sales on file for that split."
    by = res.get("by") or "pattern"
    metric = res.get("metric") or "aed"
    top = rows[0]
    second = rows[1] if len(rows) > 1 else None
    sl = res.get("slice") or {}
    year = sl.get("year")
    if metric == "n":
        fig = lambda r: _sale_count(lang, r.get("value"))  # noqa: E731
    elif metric == "avg":
        fig = lambda r: (("متوسط " if lang == "ar" else "average ") + _money_text(lang, r.get("value")))  # noqa: E731
    else:
        fig = lambda r: f"{_money_text(lang, r.get('value'), short=True)} ({r.get('share', 0):.0f}%)"  # noqa: E731
    # A split of some plates says which: "Palindrome plates in 2025 by category: ...", not "By category in 2025".
    named = {k: v for k, v in sl.items() if k != "year" and v not in (None, "", "all") and not (k == "plate_type" and by == "kind")}
    if lang == "ar":
        when = f" في {year}" if year else ""
        head = f"{_chart_label('ar', {**named, 'year': year})} حسب {_DIM_AR.get(by, by)}" if named else f"حسب {_DIM_AR.get(by, by)}{when}"
        line = f"{head}: يتصدر {_row_name('ar', by, top)} بـ{fig(top)}"
        if second:
            line += f"، ثم {_row_name('ar', by, second)} بـ{fig(second)}"
        return line + "."
    when = f" in {year}" if year else ""
    joint = ", by" if named.get("channel") else " by"  # "Private plates, live, by digit length"
    head = f"{_cap(_chart_label('en', {**named, 'year': year}))}{joint} {_DIM_EN.get(by, by)}" if named else f"By {_DIM_EN.get(by, by)}{when}"
    line = f"{head}: {_row_name('en', by, top)} leads with {fig(top)}"
    if second:
        line += f", then {_row_name('en', by, second)} with {fig(second)}"
    return line + "."


def _ranges(nums: list[int], sep: str = ", ") -> str:
    """[1, 11, 12, 13, 20] -> '1, 11–13, 20'."""
    out: list[str] = []
    run: list[int] = []
    for n in sorted(set(nums)):
        if run and n == run[-1] + 1:
            run.append(n)
            continue
        if run:
            out.append(str(run[0]) if len(run) == 1 else f"{run[0]}–{run[-1]}")
        run = [n]
    if run:
        out.append(str(run[0]) if len(run) == 1 else f"{run[0]}–{run[-1]}")
    return sep.join(out)


def _pct_change(old: Any, new: Any) -> float | None:
    try:
        old, new = float(old), float(new)
    except (TypeError, ValueError):
        return None
    if not old:
        return None
    return (new - old) / old * 100


def _compare_reply(lang: str, res: dict[str, Any]) -> str:
    """Both sides in one line each, then the change in plain words. Years always read oldest to newest."""
    a, b = res.get("a") or {}, res.get("b") or {}
    months = res.get("months") or {}

    def side(s: dict[str, Any]) -> str:
        avg = s.get("mean") if s.get("mean") is not None else s.get("median")
        if lang == "ar":
            return f"{_side_title('ar', s)}: {_money_text('ar', s.get('total'), short=True)} من {_sale_count('ar', s.get('n_sales'))} (المتوسط {_money_text('ar', avg)})"
        return f"{_cap(_side_title('en', s))}: {_money_text('en', s.get('total'), short=True)} from {_sale_count('en', s.get('n_sales'))} (average {_money_text('en', avg)})"

    line = (". " if lang != "ar" else ". ").join([side(a), side(b)]) + "."
    if not (months.get("a_year") and months.get("b_year")):
        return line
    old, new = (a, b) if int(months["a_year"]) <= int(months["b_year"]) else (b, a)
    y_old, y_new = sorted((int(months["a_year"]), int(months["b_year"])))
    money_pct = _pct_change(old.get("total"), new.get("total"))
    sales_pct = _pct_change(old.get("n_sales"), new.get("n_sales"))
    if money_pct is None or sales_pct is None:
        return line

    def moved(pct: float, what_en: str, what_ar: str) -> str:
        n = abs(round(pct))
        if lang == "ar":
            if n == 0:
                return f"{what_ar} بقيت تقريباً كما هي"
            return f"{'ارتفعت' if pct > 0 else 'انخفضت'} {what_ar} {n}%"
        if n == 0:
            return f"{what_en} held steady"
        return f"{what_en} {'rose' if pct > 0 else 'fell'} {n}%"

    new_months = months.get("a") if int(months["a_year"]) == y_new else months.get("b")
    open_month = None
    if new_months and any(v is None for v in new_months):
        filled = [i for i, v in enumerate(new_months) if v is not None]
        open_month = (filled[-1] + 1) if filled else None
    if lang == "ar":
        joiner = " بينما " if (money_pct > 0) != (sales_pct > 0) else " و"
        tail = f" ملاحظة: {y_new} حتى {_MONTH_AR[open_month]} فقط، وليست سنة كاملة." if open_month else ""
        return line + f" من {y_old} إلى {y_new} {moved(money_pct, 'money', 'المبالغ')}{joiner}{moved(sales_pct, 'sales', 'المبيعات')}." + tail
    joiner = " while " if (money_pct > 0) != (sales_pct > 0) else " and "
    tail = f" Note that {y_new} only runs through {calendar.month_name[open_month]} so far." if open_month else ""
    return line + f" From {y_old} to {y_new}, {moved(money_pct, 'money', 'المبالغ')}{joiner}{moved(sales_pct, 'sales', 'المبيعات')}." + tail


def _top_reply(lang: str, res: dict[str, Any]) -> str:
    rows = res.get("rows") or []
    if not rows:
        return "لا توجد مبيعات لهذا الطلب." if lang == "ar" else "No sales on file for that."
    r = rows[0]
    when = _date_text(lang, r.get("date"))
    sl = {k: v for k, v in (res.get("slice") or {}).items() if v not in (None, "", "all")}
    cat = r.get("category_id")
    plate = f"{r['plate']} ({'فئة' if lang == 'ar' else 'category'} {cat})" if r.get("plate_type") == "private" and cat else str(r["plate"])
    if not sl:
        scope = ""
    elif set(sl) == {"year"}:
        scope = f" في {sl['year']}" if lang == "ar" else f" in {sl['year']}"
    else:
        scope = f" — {_chart_label(lang, sl)}" if lang == "ar" else f" for {_chart_label(lang, sl)}"
    low = res.get("order") == "asc"
    if lang == "ar":
        head = f"{'أقل' if low else 'أعلى'} {len(rows)} مبيعات{scope}"
        return f"{head}. الأولى: اللوحة {plate} بـ{_money_text('ar', r['value'], short=True)} في {when}."
    head = f"{'Lowest' if low else 'Top'} {len(rows)} sales{scope}"
    return f"{head}. Number one: plate {plate} for {_money_text('en', r['value'], short=True)} on {when}."


def _pulse_reply(lang: str, res: dict[str, Any]) -> str:
    """Two short sentences: what earns the most, what sells the most, what is rising. Tool numbers only."""
    names = _PULSE_NAMES["ar" if lang == "ar" else "en"]
    named = [r for r in (res.get("patterns") or []) if r.get("pattern") != "other"]
    solid = [r for r in named if int(r.get("n") or 0) >= 5] or named
    if not res.get("n_now") or not solid:
        return "لا توجد مبيعات كافية في آخر 12 شهراً." if lang == "ar" else "Not enough sales in the last 12 months to say."
    top = max(solid, key=lambda r: r.get("mean") or 0)
    most = max(named, key=lambda r: r.get("n") or 0)
    risers = [r for r in (res.get("risers") or []) if (r.get("change_pct") or 0) > 0]
    n_top, n_most = names.get(top["pattern"], top["pattern"]), names.get(most["pattern"], most["pattern"])
    if lang == "ar":
        line = (
            f"في آخر 12 شهراً: أعلى متوسط سعر {_li(n_top)} ({_money_text('ar', top['mean'])}، {_sale_count('ar', top['n'])})، "
            f"وأكثر عدد مبيعات {_li(n_most)} ({_sale_count('ar', most['n'])})."
        )
        if risers:
            r = risers[0]
            line += f" والأسرع صعوداً {names.get(r['pattern'], r['pattern'])}: متوسطها أعلى بـ{r['change_pct']:.0f}% من الأشهر الاثني عشر السابقة."
        return line
    line = (
        f"Last 12 months: {n_top} plates fetch the highest average ({_money_text('en', top['mean'])} across {_sale_count('en', top['n'])}), "
        f"and {n_most} plates sell most often ({_sale_count('en', most['n'])})."
    )
    if risers:
        r = risers[0]
        line += f" Rising fastest: {names.get(r['pattern'], r['pattern'])}, average up {r['change_pct']:.0f}% on the 12 months before."
    return line


_MIX_KINDS = ("private", "classic", "motorcycle")
_MIX_ASK = {
    "private": "mix_private",
    "classic": "mix_classic",
    "motorcycle": "mix_motorcycle",
}


def _mix_ints(mix: Any) -> dict[str, int]:
    if not isinstance(mix, dict):
        return {}
    out: dict[str, int] = {}
    for key in _MIX_KINDS:
        v = mix.get(key)
        if isinstance(v, int) and v >= 0:
            out[key] = v
    return out


def _mix_ok(kind: str | None, mix: Any, n_lots: Any) -> bool:
    if kind != "all":
        return True
    vals = _mix_ints(mix)
    if len(vals) != 3:
        return False
    total = vals["private"] + vals["classic"] + vals["motorcycle"]
    if total < MIN_LOTS or total > MAX_LOTS:
        return False
    if isinstance(n_lots, int) and total != n_lots:
        return False
    return True


def _next_mix_field(mix: Any) -> str | None:
    """Next all-kinds split prompt. Total is the sum, never a separate list-size ask."""
    vals = mix if isinstance(mix, dict) else {}
    for key, field in _MIX_ASK.items():
        v = vals.get(key)
        if v is None or v == "":
            return field
        if not isinstance(v, int) or v < 0:
            return field
    total = int(vals["private"]) + int(vals["classic"]) + int(vals["motorcycle"])
    if total < MIN_LOTS or total > MAX_LOTS:
        return "lot_range"
    return None


def missing_fields(strategy: dict[str, Any] | None) -> list[str]:
    """Same order as the planner: kind → lots or all-kinds split → patterns (optional) → date → target."""
    s = strategy or {}
    missing: list[str] = []
    kind = s.get("kind")
    if kind not in ("all", "private", "classic", "motorcycle"):
        missing.append("kind")
        return missing

    if kind == "all":
        slot = _next_mix_field(s.get("kind_mix"))
        if slot:
            missing.append(slot)
            return missing
    else:
        n = s.get("n_lots")
        committed = bool(s.get("lots_committed"))
        n_ok = committed and isinstance(n, int) and MIN_LOTS <= n <= MAX_LOTS
        if not n_ok:
            missing.append("n_lots")
            return missing

    if not s.get("prefer") and not s.get("auction_date") and not s.get("target_aed"):
        missing.append("prefer")
    if not s.get("auction_date"):
        missing.append("auction_date")
    if not s.get("target_aed"):
        missing.append("target_aed")
    return missing


def simulate(ui_state: dict[str, Any], actions: list[dict[str, Any]]) -> dict[str, Any]:
    state = copy.deepcopy(ui_state)
    strat = dict(state.get("strategy") or {})
    for raw in actions:
        name = raw.get("name")
        if name == "navigate":
            state["tab"] = raw.get("tab")
        elif name == "set_language":
            state["lang"] = raw.get("lang")
        elif name == "set_theme":
            state["theme"] = raw.get("theme")
        elif name == "strategy.set_kind":
            strat["kind"] = raw.get("kind")
            strat["lots_committed"] = False
            if raw.get("kind") != "all":
                strat["kind_mix"] = None
        elif name == "strategy.go_step":
            sec = raw.get("section")
            if sec in ("kind", "n_lots", "kind_mix", "mix_private", "mix_classic", "mix_motorcycle"):
                strat["lots_committed"] = False
            if sec in ("kind", "kind_mix", "mix_private", "mix_classic", "mix_motorcycle"):
                strat["kind_mix"] = None
        elif name == "strategy.set_kind_mix":
            strat["kind"] = "all"
            prev = dict(strat.get("kind_mix") or {})
            for key in _MIX_KINDS:
                if raw.get(key) is not None:
                    prev[key] = raw.get(key)
            strat["kind_mix"] = prev
            if _mix_ok("all", prev, None):
                total = int(prev["private"]) + int(prev["classic"]) + int(prev["motorcycle"])
                strat["n_lots"] = total
                strat["lots_committed"] = True
        elif name == "strategy.set_lots":
            strat["n_lots"] = raw.get("n")
            strat["lots_committed"] = True
        elif name == "strategy.set_patterns":
            strat["prefer"] = list(raw.get("patterns") or [])
        elif name == "strategy.set_target":
            strat["target_aed"] = raw.get("amount_aed")
        elif name == "strategy.set_date":
            strat["auction_date"] = raw.get("date")
        elif name == "unsold.search":
            state["tab"] = "available"
        elif name == "sold.search":
            state["tab"] = "book"
        elif name == "estimate.value":
            state["tab"] = "value"
        elif name == "compare.show":
            state["tab"] = "compare"
        elif name == "prefs.apply" and raw.get("tab"):
            state["tab"] = raw.get("tab")
    state["strategy"] = strat
    return state


def _dump_action(a: Action) -> dict[str, Any]:
    return a.model_dump()


def validate_actions(raw_list: Any) -> tuple[list[dict[str, Any]], list[str]]:
    if not raw_list:
        return [], []
    if not isinstance(raw_list, list):
        return [], ["actions must be a list"]
    out: list[dict[str, Any]] = []
    errors: list[str] = []
    for item in raw_list:
        if not isinstance(item, dict):
            errors.append("action must be an object")
            continue
        try:
            act = action_from_dict(item)
        except (ValidationError, ValueError) as exc:
            errors.append(str(exc))
            continue
        out.append(_dump_action(act))
    return out, errors


def _numbers_in(text: str) -> set[str]:
    found = set()
    for m in _NUMBER_RE.findall(text or ""):
        found.add(re.sub(r"[^\d]", "", m))
    return {n for n in found if n}


def allowed_numbers(user_text: str, ui_state: dict[str, Any], entities: dict[str, Any], tool_results: list[dict]) -> set[str]:
    pool = _numbers_in(user_text)
    pool |= _numbers_in(entities.get("normalized_text") or "")
    for v in (
        entities.get("q"),
        entities.get("date"),
        entities.get("buy_date"),
        entities.get("amount_aed"),
        entities.get("n_lots"),
        entities.get("compare"),
        entities.get("compare_years"),
    ):
        if v is not None:
            pool |= _numbers_in(str(v).replace("-", ""))
    pool |= _numbers_in(str(ui_state.get("prefs")))
    pool |= _numbers_in(str(ui_state.get("compare")))
    strat = ui_state.get("strategy") or {}
    for v in (strat.get("n_lots"), strat.get("target_aed"), strat.get("auction_date"), strat.get("kind")):
        if v is not None:
            pool |= _numbers_in(str(v).replace("-", ""))
    for tr in tool_results:
        pool |= _numbers_in(str(tr))
    pool |= _numbers_in(str(ui_state.get("unsold")))
    pool |= _numbers_in(str(ui_state.get("book")))
    return pool


def grounding_ok(reply: str, allowed: set[str]) -> bool:
    for n in _numbers_in(reply):
        if n not in allowed and n.lstrip("0") not in allowed:
            return False
    return True


def _user_text(messages: list[dict[str, Any]]) -> str:
    for m in reversed(messages or []):
        if m.get("role") == "user":
            return str(m.get("content") or "")
    return ""


def _last_assistant_text(messages: list[dict[str, Any]]) -> str:
    for m in reversed(messages or []):
        if m.get("role") == "assistant":
            return str(m.get("content") or "").strip()
    return ""


def _prev_user_text(messages: list[dict[str, Any]]) -> str:
    seen = 0
    for m in reversed(messages or []):
        if m.get("role") != "user":
            continue
        seen += 1
        if seen == 2:
            return str(m.get("content") or "")
    return ""


DATA_TABS = ("book", "available", "market")


_BUILD_WORDS = ("build", "rebuild", "regenerate", "كون", "كوّن", "ابني", "ابن", "اعد", "أعد", "جدد")
_EXPORT_WORDS = ("export", "download", "excel", "xlsx", "تصدير", "صدر", "اكسل", "إكسل")


def _says_build(text: str) -> bool:
    """An explicit build request, as opposed to a bare 'yes' or 'ok'."""
    fold = _fold(text)
    return any(_fold(w) in fold for w in _BUILD_WORDS)


def _says_export(text: str) -> bool:
    return wants_export(text)


def _awaiting_yes(ui_state: dict[str, Any], strategy: dict[str, Any], last_assistant: str, lang: str) -> bool:
    """A bare 'yes' only touches the wizard when the wizard actually asked something."""
    if (ui_state.get("tab") or "") == "pattern":
        return True
    if strategy and not missing_fields(strategy) and not strategy.get("built"):
        return True
    return last_assistant in wizard_asks("en") | wizard_asks("ar")


def _ambiguous_asks(lang: str) -> set[str]:
    keys = [f"ambiguous_{tab}" for tab in DATA_TABS]
    return {ask_text(pack, k) for pack in ("en", "ar") for k in keys}


def _picked_strategy(text: str) -> bool:
    fold = _fold(text)
    if wants_start_strategy(text):
        return True
    return any(p in fold for p in ("strateg", "wizard", "استراتيج", "خطوات", "استعداد", "المزاد القادم"))


def _picked_filter(text: str) -> bool:
    fold = _fold(text)
    return any(
        p in fold
        for p in (
            "filter",
            "past sales",
            "unsold",
            "market",
            "analysis",
            "auction dashboard",
            "this tab",
            "this page",
            "current",
            "فلتر",
            "تصفيه",
            "البيوع",
            "غير المباع",
            "السوق",
            "التحليل",
            "لوحة المزاد",
            "هذه الصفحه",
            "هذا التبويب",
        )
    )


_WIZARD_ASK_KEYS = (
    "kind",
    "n_lots",
    "change_lots",
    "prefer",
    "auction_date",
    "target_aed",
    "kind_mix",
    "mix_private",
    "mix_classic",
    "mix_motorcycle",
    "change_date",
    "change_price",
    "change_what",
)
_DEAD_ACK = frozenset({"ماشي.", "ماشي", "تم.", "تم", "Done.", "Done", "Got it."})


def _asked_prefer(last_assistant: str) -> bool:
    """True if the last bot line was the pattern question, even with a mix recap in front."""
    last = (last_assistant or "").strip()
    if not last:
        return False
    for pack in ("en", "ar"):
        q = ask_text(pack, "prefer")
        if last == q or q in last:
            return True
    fold = _fold(last)
    if "?" not in last and "؟" not in last:
        return False
    return any(p in fold for p in ("pattern", "نمط", "انماط", "favour", "favor", "نتخطى", "نتخطي", "نتخطاها"))


def _last_ask_key(last_assistant: str) -> str | None:
    """Which wizard question we just asked. Longest matching ask wins."""
    last = (last_assistant or "").strip()
    if not last:
        return None
    hits: list[tuple[int, str]] = []
    for key in _WIZARD_ASK_KEYS:
        for pack in ("en", "ar"):
            q = ask_text(pack, key)
            if not q:
                continue
            if last == q:
                return key
            if q in last:
                hits.append((len(q), key))
    if hits:
        hits.sort(reverse=True)
        return hits[0][1]
    if _asked_prefer(last_assistant):
        return "prefer"
    return None


def _turn_leaves_ask(entities: dict[str, Any], user_text: str) -> bool:
    """They are not answering the last wizard question — they named a page, a search, or a question."""
    if looks_like_question(user_text):
        return True
    if entities.get("smalltalk") or entities.get("tab") or entities.get("reset"):
        return True
    if entities.get("intent") in LOOKUP_INTENTS:
        return True
    if entities.get("change") or entities.get("revise") or entities.get("section"):
        return True
    if entities.get("wizard_step") is not None:
        return True
    return False


def _apply_last_ask(
    entities: dict[str, Any],
    user_text: str,
    last_assistant: str,
    strategy: dict[str, Any],
) -> None:
    """The last question owns this reply: fill it, skip if optional, otherwise leave it to re-ask."""
    if _turn_leaves_ask(entities, user_text):
        return
    key = _last_ask_key(last_assistant)
    if not key:
        return
    entities["last_ask"] = key
    if key != "prefer" and entities.get("patterns") == ["any"] and is_shrug(user_text):
        entities.pop("patterns", None)
    if key == "prefer":
        if entities.get("patterns") or is_keep(user_text):
            return
        if any(
            entities.get(k)
            for k in ("kind", "n_lots", "kind_mix", "amount_aed", "date", "q", "digits", "year", "auction")
        ):
            return
        entities["patterns"] = ["any"]
        entities["proceed"] = True
        if entities.get("yes"):
            entities["yes"] = False
        return
    if key in ("n_lots", "change_lots") and entities.get("n_lots") is None:
        n = parse_mix_count(user_text)
        if isinstance(n, int) and MIN_LOTS <= n <= MAX_LOTS:
            entities["n_lots"] = n
        elif is_keep(user_text) or entities.get("yes"):
            cur = strategy.get("n_lots")
            if isinstance(cur, int) and MIN_LOTS <= cur <= MAX_LOTS:
                entities["n_lots"] = cur
        return
    if key in ("auction_date", "change_date") and not entities.get("date"):
        if is_keep(user_text) or entities.get("yes"):
            prev = strategy.get("auction_date")
            if prev:
                entities["date"] = str(prev)
        return
    if key in ("target_aed", "change_price") and not entities.get("amount_aed"):
        if key == "target_aed" and (is_keep(user_text) or entities.get("yes")):
            prev = strategy.get("target_aed")
            if isinstance(prev, int) and prev >= 50_000:
                entities["amount_aed"] = prev
        return


def _log_uncovered(user_text: str, last_assistant: str, tab: str, lang: str) -> None:
    """Local breadcrumb for wording we did not cover. Never raises."""
    if (os.environ.get("PLATE_AI_LOG") or "").strip().lower() in ("0", "off", "false", "no"):
        return
    try:
        path = Path(__file__).resolve().parents[2] / "data" / "uncovered_turns.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        row = {"text": user_text, "last": last_assistant, "tab": tab, "lang": lang}
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        return


def _connect_skip_prefer(lang: str, nxt: str) -> str:
    lead = ask_text(lang, "prefer_skip")
    nxt = (nxt or "").strip()
    if not nxt:
        return lead
    if nxt.startswith(lead) or lead in nxt:
        return nxt
    return f"{lead} {nxt}"


_TAB_LABEL = {
    "en": {
        "market": "Auction Dashboard",
        "book": "Past sales",
        "available": "Unsold",
        "pattern": "Auction strategy",
        "value": "Estimate",
        "compare": "Compare",
        "books": "Transfers Dashboard",
        "odesk": "Ownership Dashboard",
        "own": "Ownership",
        "marketplace": "Marketplace",
    },
    "ar": {
        "market": "لوحة المزاد",
        "book": "المبيعات السابقة",
        "available": "غير المباعة",
        "pattern": "استعداد المزاد",
        "value": "التقدير",
        "compare": "المقارنة",
        "books": "لوحة التنازل",
        "odesk": "لوحة الملكية",
        "own": "الملكية",
        "marketplace": "عروض السوق",
    },
}


_OWN_HELP = {
    "en": {
        "formula": (
            "Ownership price = the average auction sale of plates with the same category, pattern and digit length "
            "over the years the evaluator picks, times the multiplier, the percentage the evaluator picks (now 3 or 5 years, 25% or 30%). "
            "If that category has no sales, the line has no price unless the evaluator turns on Across categories, "
            "which uses other categories and then the auction model. This is on Ownership, not Ownership Dashboard."
        ),
        "multiplier": (
            "The multiplier is the share applied to the evaluation price. "
            "ITC admin sets the allowed percentages. Ownership price = evaluation × that percent. "
            "This is on Ownership, not Ownership Dashboard."
        ),
        "committee": (
            "The committee votes once on the pack. Every pack still goes to the Director General, even if they decline. "
            "The chairman's accept is what approves it. A decline does not return it to the evaluator. "
            "This is Ownership (mulkiya), not Ownership Dashboard."
        ),
    },
    "ar": {
        "formula": (
            "سعر التمليك = متوسط بيع المزاد للوحات بنفس الفئة والنمط وعدد الخانات خلال السنوات التي يختارها المقيّم، "
            "مضروباً في المضاعف، وهو النسبة التي يختارها (حالياً 3 أو 5 سنوات و25% أو 30%). "
            "إن لم توجد مبيعات في تلك الفئة يبقى السطر بلا سعر إلا إذا فعّل المقيّم خيار عبر الفئات، فيُستخدم بيع الفئات الأخرى ثم نموذج المزاد. "
            "هذا في سير التملك (شاشة الملكية)، وليس في لوحة الملكية."
        ),
        "multiplier": (
            "مضاعف التملك هو الحصة التي تُضرب في سعر التقييم. "
            "مشرف المركز يحدد النسب المسموحة. سعر التملك = التقييم × هذه النسبة. "
            "هذا في شاشة الملكية، وليس لوحة الملكية."
        ),
        "committee": (
            "تصوّت اللجنة مرة واحدة على الحزمة. كل حزمة تذهب بعد ذلك إلى المدير العام حتى لو رفضوا. "
            "موافقة الرئيس هي التي تعتمدها. الرفض لا يُرجعها إلى المقيّم. "
            "هذه شاشة الملكية (التملك)، وليست لوحة الملكية."
        ),
    },
}


def _own_help_reply(lang: str, text: str) -> str:
    pack = _OWN_HELP["ar" if lang == "ar" else "en"]
    topic = parse_own_topic(text)
    if topic and topic in pack:
        return pack[topic]
    return ack_text(lang, "own")


def _nav_reply(lang: str, dest: str, text: str = "") -> str:
    if dest == "own":
        return _own_help_reply(lang, text)
    name = _TAB_LABEL["ar" if lang == "ar" else "en"].get(dest, dest)
    if dest == "odesk":
        if lang == "ar":
            return f"تفضل، هذه {name}: التمليك والمخزون المملوك حسب الشهر، بلا أسعار. سير المقيّم واللجنة في شاشة الملكية."
        return f"Here you go — {name}: grants and titled stock by month, no prices. The evaluator and committee sit on Ownership."
    if dest == "books":
        if lang == "ar":
            return f"تفضل، هذه {name}: المخزون المملوك والتمليك والتنازل — بلا أسعار."
        return f"Here you go — {name}: titled stock, grants, and transfers — no prices."
    if lang == "ar":
        this = "هذا" if dest in ("value", "pattern") else "هذه"
        return f"تفضل، {this} {name}."
    return f"Here you go — {name}."


# ------------------------------------------------------------------------------------------------ ownership books

_BOOK_UNIT = {
    "en": {"stock": "titled plates", "grants": "grants", "transfers": "transfers"},
    "ar": {"stock": "لوحة مملّكة", "grants": "عملية منح", "transfers": "عملية تنازل"},
}
_BOOK_UNIT_CAP = {
    "en": {"stock": "Titled plates", "grants": "Grants", "transfers": "Transfers"},
    "ar": {"stock": "اللوحات المملّكة", "grants": "المنح", "transfers": "التنازلات"},
}


def _book_row_name(lang: str, by: str, key: str) -> str:
    if by == "category":
        if key == "0":
            return "Red (classic)" if lang == "en" else "الأحمر (كلاسيك)"
        return f"category {key}" if lang == "en" else f"الفئة {key}"
    if by == "digits":
        return f"{key}-digit plates" if lang == "en" else f"لوحات {key} خانات"
    if by == "kind":
        return _KIND_NAMES[lang].get(key, key)
    if by == "pattern":
        if key in ("other", "other_tail"):
            return "no special pattern" if lang == "en" else "بلا نمط خاص"
        return _PULSE_NAMES[lang].get(key, key)
    return key


def _month_label(lang: str, year: int, month: int) -> str:
    return f"{_MONTH_AR[month]} {year}" if lang == "ar" else f"{_MONTH_EN[month]} {year}"


def _books_reply(lang: str, res: dict[str, Any]) -> str:
    """One or two sentences from the books answer; every number in it is in the result."""
    ar = lang == "ar"
    src = res.get("source") or "stock"
    by = res.get("by") or "total"
    notes = res.get("notes") or []
    unit = _BOOK_UNIT[lang][src]
    cap = _BOOK_UNIT_CAP[lang][src]
    total = int(res.get("total") or 0)
    year = res.get("year")
    d_from, d_to = _date_text(lang, res.get("date_from")), _date_text(lang, res.get("date_to"))
    pre = ""
    if "stock_no_dates" in notes and src == "grants":
        if ar:
            pre = "قائمة اللوحات المملّكة بلا تواريخ، فهذه سجلات المنح بدلاً منها. "
        else:
            pre = "The titled list has no dates, so here are the grant records instead. "
    if "year_not_on_file" in notes:
        pre += "هذه السنة ليست في الملف، فهذا كل الملف. " if ar else "That year is not in the file, so this is the whole file. "
    if "repeat_no_split" in notes:
        rep = int(res.get("repeat_n") or 0)
        if ar:
            pre += f"اللوحات التي انتقلت أكثر من مرة ({rep:,}) غير مقسّمة في الملف، فهذا تقسيم كل التنازلات. "
        else:
            pre += f"Plates that moved more than once ({rep:,}) are one count on file, not split, so this is all transfers. "
    if res.get("repeat"):
        rep, moved = int(res.get("repeat_n") or 0), int(res.get("plates_moved") or 0)
        if ar:
            return f"{rep:,} لوحة (رقم وفئة) انتقلت أكثر من مرة، من أصل {moved:,} لوحة انتقلت مرة على الأقل، من {d_from} إلى {d_to}."
        return f"{rep:,} plates (number and category) moved more than once, out of {moved:,} that moved at least once, from {d_from} to {d_to}."
    if by == "total":
        if src == "stock":
            if ar:
                return pre + f"قائمة اللوحات المملّكة فيها {total:,} لوحة في الفئات 4 إلى 10، بلا تواريخ وبلا أسعار."
            return pre + f"The titled list has {total:,} plates in categories 4 to 10. It has no dates and no prices."
        if year:
            so_far = (f" حتى الآن (إلى {d_to})" if ar else f" so far (to {d_to})") if res.get("partial") else ""
            return pre + (f"{year}: {total:,} {unit}{so_far}." if ar else f"{year}: {total:,} {unit}{so_far}.")
        return pre + (f"{total:,} {unit} من {d_from} إلى {d_to}." if ar else f"{total:,} {unit} from {d_from} to {d_to}.")
    if by in ("category", "digits", "pattern", "kind"):
        rows = res.get("rows") or []
        if not rows:
            if "transfers_no_pattern" in notes:
                if ar:
                    return "ملف التنازلات غير مقسّم حسب النمط هنا. جرّب حسب الفئة أو الخانات أو النوع."
                return "The transfer file is not split by pattern on this desk. Try by category, digits, or kind."
            return pre + ("لا توجد أرقام لهذا التقسيم." if ar else "There are no counts for that split.")
        split_total = int(res.get("split_total") or total)
        when = (f" في {year}" if ar else f" in {year}") if year and "split_all_years" not in notes else ""
        tail = ""
        if "split_all_years" in notes:
            tail = " هذا التقسيم لكل السنوات في الملف." if ar else " This split covers every year on file."
        top = rows[0]
        if by == "pattern" and top["key"] in ("other", "other_tail") and len(rows) > 1:
            named = rows[1]
            if ar:
                return pre + (
                    f"معظم {cap}{when} بلا نمط خاص ({top['n']:,} من {split_total:,}). "
                    f"ومن الأنماط المسماة يتصدر {_book_row_name(lang, by, named['key'])} بـ {named['n']:,}." + tail
                )
            return pre + (
                f"Most {unit}{when} have no special pattern ({top['n']:,} of {split_total:,}). "
                f"Of the named patterns, {_book_row_name(lang, by, named['key'])} leads with {named['n']:,}." + tail
            )
        name = _book_row_name(lang, by, str(top["key"]))
        of = f"{top['n']:,} من {split_total:,} ({top['share']:g}%)" if ar else f"{top['n']:,} of {split_total:,} ({top['share']:g}%)"
        if by == "digits":
            if ar:
                return pre + f"أغلب {cap}{when} من {top['key']} خانات: {of}." + tail
            return pre + f"Most {unit}{when} are {top['key']}-digit: {of}." + tail
        if by == "kind":
            if ar:
                return pre + f"أغلب {cap}{when} {name}: {of}." + tail
            return pre + f"Most {unit}{when} are {name} plates: {of}." + tail
        if ar:
            return pre + f"{name} فيها أكثر {cap}{when}: {of}." + tail
        return pre + f"{_cap(name)} has the most {unit}{when}: {of}." + tail
    pts = res.get("points") or []
    if not pts:
        return pre + ("لا توجد أرقام لهذه الفترة." if ar else "There are no counts for that period.")
    if by == "year":
        full = [p for p in pts if not p.get("partial")] or pts
        best = max(full, key=lambda p: p["n"])
        last = pts[-1]
        part = ""
        if last.get("partial"):
            part = f" سنة {last['year']} جزئية، حتى {d_to}." if ar else f" {last['year']} is a part year, to {d_to}."
        if ar:
            return pre + f"{cap} حسب السنة: كانت {best['year']} الأعلى بـ {best['n']:,}." + part
        return pre + f"{cap} by year: {best['year']} was the busiest with {best['n']:,}." + part
    full = pts[:-1] if res.get("partial_last") and len(pts) > 1 else pts
    best = max(full, key=lambda p: p["n"])
    part = ""
    if res.get("partial_last"):
        last = pts[-1]
        lab = _month_label(lang, int(last["year"]), int(last["month"]))
        part = f" {lab} شهر جزئي، حتى {d_to}." if ar else f" {lab} is only part of a month, to {d_to}."
    lab = _month_label(lang, int(best["year"]), int(best["month"]))
    if ar:
        return pre + f"بلغت {cap} ذروتها في {lab} بـ {best['n']:,}." + part
    return pre + f"{cap} peaked in {lab} with {best['n']:,}." + part


def _page_card(tab: str) -> dict[str, Any] | None:
    try:
        from .books_data import page_card

        return page_card(tab)
    except Exception:
        return None


# "is that a good price?", "is 500k fair for it?", "is 600k fair for 8888?", "هل 500 ألف سعر مناسب؟": a price held
# against an estimate. Not "how much is it worth" (that is an estimate), not a lot-list target (Auction strategy),
# and not the ownership pack price (Ownership).
_FAIR_Q = re.compile(
    r"\b(?:good|fair|reasonable|ok|okay|decent|right|bad|great) (?:price|deal|offer|buy)\b|\bgood deal\b|\bworth (?:paying|it|buying)\b|"
    r"\bover ?priced\b|\bunder ?priced\b|\btoo (?:much|high|expensive|cheap|low)\b|\bshould i (?:buy|pay|take|accept|go for)\b|"
    r"\b(?:is|was|would) (?:it|that|this) (?:be )?(?:too )?(?:fair|expensive|cheap|pricey|reasonable)\b|\bbargain\b|\brip ?off\b|"
    r"سعر (?:جيد|زين|مناسب|معقول|حلو|كويس|عادل)|صفقه|مبالغ فيه|يستاهل السعر|اشتريها|اشتريه"
)
# Looser words count only in a yes/no question that names an amount: "is 2 million ok?", "هل مليونين معقول؟"
_FAIR_WITH_AMOUNT = re.compile(
    r"\b(?:ok|okay|fine|alright|fair|reasonable|expensive|cheap|pricey|too much|a lot|good|bad|worth it|worth)\b|"
    r"تمام|اوكي|زين|مناسب|معقول|غالي|رخيص|كثير|واجد|يستاهل"
)
_YES_NO = re.compile(r"^\s*(?:so |and |but |hmm,? )?(?:is|would|was|will|does|do you think|should|isn'?t|wouldn'?t|هل|يعني)\b")
_WH = re.compile(r"\b(?:what|which|how|where|who|when)\b|(?:^|\s)(?:وش|ايش|شو|اي|أي|كم|وين|متى|كيف)(?:\s|$)")
_SPLIT_Q = re.compile(r"\b(?:which|what) (?:pattern|kind|type|category|digit|plates?|year|month)\b|(?:اي|أي) (?:نمط|نوع|فئه|سنه|شهر)")
_AMOUNT_TAIL = r"\s*(?:k|m|mn|million|thousand|aed|dhs|dirhams?|درهم|الف|ألف|مليون)\b"


def _joined(your: Any) -> dict[str, Any] | None:
    """Your price when two sources made it (our model and the marketplace), else None."""
    if not isinstance(your, dict) or int(your.get("used") or 0) < 2:
        return None
    if your.get("mid") is None or your.get("low") is None or your.get("high") is None:
        return None
    return your


def _your_price_line(lang: str, num: Any, your: Any) -> str | None:
    """"777: your price is about AED 3 million (AED 2.05 million to AED 4.50 million). Our model says AED 3.20
    million, the marketplace AED 1.25 million; social media is pending." Only when two sources made it."""
    your = _joined(your)
    if not your:
        return None
    src = {s.get("key"): s for s in your.get("sources") or [] if isinstance(s, dict)}
    model, market = src.get("model") or {}, src.get("market") or {}
    if model.get("mid") is None or market.get("mid") is None:
        return None
    m = lambda v: _money_text(lang, v)  # noqa: E731
    if lang == "ar":
        return (
            f"{num}: سعرك حوالي {m(your['mid'])} (من {m(your['low'])} إلى {m(your['high'])}). "
            f"نموذجنا {m(model['mid'])}، والسوق {m(market['mid'])}؛ ووسائل التواصل قيد الانتظار."
        )
    return (
        f"{num}: your price is about {m(your['mid'])} ({m(your['low'])} to {m(your['high'])}). "
        f"Our model says {m(model['mid'])}, the marketplace {m(market['mid'])}; social media is pending."
    )


def _price_check(user_text: str, ui_state: dict[str, Any], lang: str) -> PlanOut | None:
    """A price weighed against an estimate: below, inside, or above its range, drawn on the range.

    The estimate is the plate named in the question (priced here), else the one on Estimate. With no plate in
    sight it asks which plate."""
    tab = str(ui_state.get("tab") or "")
    if tab in ("pattern", "own") or parse_own_topic(user_text):
        return None
    fold = _fold(user_text)
    if _SPLIT_Q.search(fold) or _TARGET_WORD.search(fold):
        return None  # "is 50 million a reasonable target?" is about a lot list, below
    amount = parse_amount(user_text)
    yes_no = bool(_YES_NO.search(fold)) or (fold.rstrip().endswith(("?", "؟")) and not _WH.search(fold))
    if not (_FAIR_Q.search(fold) or (amount and yes_no and _FAIR_WITH_AMOUNT.search(fold))):
        return None
    loose = re.sub(r"\d[\d,.]*" + _AMOUNT_TAIL, " ", fold)
    loose = re.sub(r"\d{1,3}(?:,\d{3})+", " ", loose)
    loose = re.sub(r"(?:\bcategory|\bcat\.?|فئه)\s*\d{1,2}\b|\b\d\s*-?\s*digits?\b|(?<!\d)20[0-3]\d(?!\d)", " ", loose)  # not plates
    named = list(dict.fromkeys(n for n in re.findall(r"(?<![\d.,])\d{1,5}(?![\d.,])", loose) if not (amount and int(n) == amount)))
    if len(named) > 1:
        return None
    form = ui_state.get("estimate") if isinstance(ui_state.get("estimate"), dict) else {}
    # The page sends its form, and the estimate on screen under "last"; a flat estimate is read too.
    est = form["last"] if isinstance(form.get("last"), dict) else (form if form.get("mid") is not None else {})
    shown = str(est.get("plate") or "").strip()
    refers = tab == "value" or bool(re.search(r"\b(?:it|that|this|the plate|that plate|this plate)\b|هذي|هذا|هذه|اللوحه", fold))
    ar = lang == "ar"
    show: list[dict[str, Any]] = []
    your: dict[str, Any] | None = None
    if named and named[0] != shown:
        # Another plate: price it here, with the kind and category the question gives (or the ones on Estimate).
        kind = parse_kind(user_text)
        pt = kind if kind in ("private", "classic", "motorcycle") else (str(est.get("plate_type") or "private") if shown else "private")
        cat = parse_category(user_text)
        if cat is None and pt == "private" and est.get("plate_type") == "private":
            cat = est.get("category_id")
        if pt != "private":
            cat = None
        elif cat is None:
            cat = 17  # Estimate's own default category, named in the answer
        tr = run_data_tool("data.estimate", {"number": named[0], "plate_type": pt, "category_id": cat})
        res = tr.get("result") or {}
        if not tr.get("ok") or res.get("mid") is None or res.get("low") is None or res.get("high") is None:
            return None
        plate, mid, low, high = named[0], float(res["mid"]), float(res["low"]), float(res["high"])
        your = _joined(res.get("your"))
        if your:
            mid, low, high = float(your["mid"]), float(your["low"]), float(your["high"])
        show = [{"name": "navigate", "tab": "value"}, {"name": "estimate.value", "number": plate, "plate_type": pt, "category_id": cat}]
    elif shown and refers:
        your = _joined(est.get("your"))
        try:
            base = your or est
            mid, low, high = float(base["mid"]), float(base["low"]), float(base["high"])
        except (KeyError, TypeError, ValueError):
            return None
        plate, pt, cat = shown, str(est.get("plate_type") or "private"), est.get("category_id")
    elif amount:
        reply = (
            "لأي لوحة هذا السعر؟ اذكر الرقم، والفئة إن كانت خصوصي، مثل: هل 500 ألف مناسب للوحة 7777 خصوصي فئة 8؟"
            if ar
            else 'Which plate is that price for? Say the number, and the category if it\'s private, like "is 500k fair for 7777 private category 8?"'
        )
        return PlanOut(lang=lang, reply=reply)  # type: ignore[arg-type]
    else:
        return None
    if pt != "private":
        cat = None
    kind_name = _KIND_NAMES["ar" if ar else "en"].get(pt, pt)
    if ar:
        label = f"{plate} ({kind_name}، الفئة {cat})" if pt == "private" and cat else f"{plate} ({kind_name})"
    else:
        label = f"{plate} ({kind_name}, category {cat})" if pt == "private" and cat else f"{plate} ({kind_name})"
    m = lambda v: _money_text(lang, v)  # noqa: E731
    span = f"{m(low)} إلى {m(high)}، والوسط {m(mid)}" if ar else f"{m(low)} to {m(high)} (mid {m(mid)})"
    verdict = None
    if amount and your:
        verdict = "below" if amount < low else ("above" if amount > high else "inside")
        if ar:
            reply = {
                "below": f"{m(amount)} للوحة {label} أقل من نطاق سعرك ({span})، الذي يجمع نموذجنا والسوق.",
                "inside": f"{m(amount)} للوحة {label} داخل نطاق سعرك ({span})، أي متوافق مع نموذجنا والسوق.",
                "above": f"{m(amount)} للوحة {label} أعلى من نطاق سعرك ({span})، الذي يجمع نموذجنا والسوق.",
            }[verdict]
        else:
            reply = {
                "below": f"{m(amount)} for {label} is below your price's range of {span}, which joins our model and the marketplace.",
                "inside": f"{m(amount)} for {label} is inside your price's range of {span}, in line with our model and the marketplace.",
                "above": f"{m(amount)} for {label} is above your price's range of {span}, which joins our model and the marketplace.",
            }[verdict]
    elif amount:
        verdict = "below" if amount < low else ("above" if amount > high else "inside")
        if ar:
            reply = {
                "below": f"{m(amount)} للوحة {label} أقل من نطاق التقدير ({span}). بيعت لوحات مشابهة بأكثر من ذلك.",
                "inside": f"{m(amount)} للوحة {label} داخل نطاق التقدير ({span})، أي متوافق مع ما بيعت به لوحات مشابهة.",
                "above": f"{m(amount)} للوحة {label} أعلى من نطاق التقدير ({span}). بيعت لوحات مشابهة بأقل من ذلك.",
            }[verdict]
        else:
            reply = {
                "below": f"{m(amount)} for {label} is below the estimate's range of {span}. Similar plates sold for more.",
                "inside": f"{m(amount)} for {label} is inside the estimate's range of {span}, in line with what similar plates sold for.",
                "above": f"{m(amount)} for {label} is above the estimate's range of {span}. Similar plates sold for less.",
            }[verdict]
    elif your and ar:
        reply = (
            f"سعرك للوحة {label} هو {m(mid)}، بنطاق من {m(low)} إلى {m(high)}، يجمع نموذجنا والسوق. السعر داخل هذا النطاق "
            "متوافق مع المصدرين، وما فوقه أعلى مما يشيران إليه."
        )
    elif your:
        reply = (
            f"Your price for {label} is {m(mid)}, with a range of {m(low)} to {m(high)}, joining our model and the "
            "marketplace. A price inside that range is in line with both; above it is more than either points to."
        )
    elif ar:
        reply = (
            f"تقدير اللوحة {label} هو {m(mid)}، بنطاق من {m(low)} إلى {m(high)}. السعر داخل هذا النطاق متوافق مع ما بيعت به "
            "لوحات مشابهة، وما فوقه أكثر مما بيعت به اللوحات القريبة."
        )
    else:
        reply = (
            f"The estimate for {label} is {m(mid)}, with a range of {m(low)} to {m(high)}. A price inside that range is in line "
            "with what similar plates sold for; above it is more than close plates fetched."
        )
    card = {"type": "estimate", "plate": plate, "plate_type": pt, "category_id": cat, "mid": mid, "low": low, "high": high, "ask": amount, "verdict": verdict}
    if your:
        card["your"] = {k: your.get(k) for k in ("used", "total", "sources")}
    plan = PlanOut(lang=lang, reply=reply)  # type: ignore[arg-type]
    plan.cards = [card]
    if show:
        plan.show = _typed(show)
    plan.suggest = [
        {"label": t.title["ar" if ar else "en"], "topic": t.id}
        for t in (knowledge.BY_ID.get("estimate_range"), knowledge.BY_ID.get("estimate_how"))
        if t
    ] or None
    return plan


# "is 50 million a reasonable target?", "can we reach 100m?", "هل 50 مليون هدف واقعي؟": a lot-list target held
# against the last auction nights, the way Auction strategy's money chart does.
_TARGET_WORD = re.compile(r"\btargets?\b|\bgoal\b|المستهدف|مستهدف|الهدف|هدف")
_TARGET_Q = re.compile(
    r"\b(?:reasonable|realistic|achievable|doable|possible|feasible|attainable|ambitious|ok|okay|fine|too (?:high|low|much|little)|"
    r"(?:can|could|will|would|do|did) (?:we|i|it|you) (?:hit|reach|make|get to|do|achieve)|(?:hit|reach|make) (?:it|that)|reachable)\b|"
    r"معقول|واقعي|ممكن|نقدر نوصل|نوصل|نحقق|يتحقق|كثير|عالي|قليل|مبالغ"
)


def _target_check(user_text: str, ui_state: dict[str, Any], lang: str) -> PlanOut | None:
    """A target against the last auction nights of that kind: how many reached it, drawn as their bars."""
    tab = str(ui_state.get("tab") or "")
    fold = _fold(user_text)
    if tab == "own" or parse_own_topic(user_text) or not _TARGET_Q.search(fold):
        return None
    if not (_TARGET_WORD.search(fold) or (tab == "pattern" and (_YES_NO.search(fold) or fold.rstrip().endswith(("?", "؟"))))):
        return None
    strat = ui_state.get("strategy") if isinstance(ui_state.get("strategy"), dict) else {}
    amount = parse_amount(user_text)
    if not amount and re.search(r"\b(?:my|our|the|this|that) (?:target|goal)\b|المستهدف|الهدف|هدفي|هدفنا", fold):
        amount = strat.get("target_aed") if isinstance(strat.get("target_aed"), (int, float)) else None
    if not amount or amount <= 0:
        return None
    kind = parse_kind(user_text)
    if kind not in ("private", "classic", "motorcycle"):
        kind = strat.get("kind") if strat.get("kind") in ("private", "classic", "motorcycle") else "all"
    try:
        from ..strategy import strategy_context

        nights = list(((strategy_context(kind) or {}).get("by_kind") or {}).get(kind, {}).get("auctions") or [])
    except Exception:
        return None
    if not nights:
        return None
    ar = lang == "ar"
    n, k = len(nights), sum(1 for r in nights if float(r.get("total") or 0) >= amount)
    m = lambda v: _money_text(lang, v, short=True)  # noqa: E731
    top = max(nights, key=lambda r: float(r.get("total") or 0))
    low = min(nights, key=lambda r: float(r.get("total") or 0))
    whose = "" if kind == "all" else (f" ({_KIND_NAMES['ar'][kind]} فقط)" if ar else f" ({_KIND_NAMES['en'][kind]} plates only)")
    if ar:
        if k == 0:
            reply = f"لم يبلغ أي من آخر {n} مزادات{whose} مبلغ {m(amount)}. أكبرها جلب {m(top.get('total'))} (مزاد {top.get('auction_number')})."
        elif k == n:
            reply = f"كل آخر {n} مزادات{whose} بلغت {m(amount)}؛ أصغرها جلب {m(low.get('total'))}."
        else:
            reply = f"{k} من آخر {n} مزادات{whose} بلغت {m(amount)}."
    elif k == 0:
        reply = f"None of the last {n} auctions{whose} reached {m(amount)}. The biggest brought in {m(top.get('total'))} (auction {top.get('auction_number')})."
    elif k == n:
        reply = f"All of the last {n} auctions{whose} reached {m(amount)}; the smallest brought in {m(low.get('total'))}."
    else:
        reply = f"{k} of the last {n} auctions{whose} reached {m(amount)}."
    lots = strat.get("n_lots") if isinstance(strat.get("n_lots"), int) and strat.get("n_lots", 0) > 0 else None
    if lots and strat.get("lots_committed"):
        per = amount / lots
        avgs = [float(r.get("avg") or 0) for r in nights if r.get("avg")]
        if avgs:
            lo_a, hi_a = min(avgs), max(avgs)
            if ar:
                reply += f" لقائمة من {lots} لوحة هذا {m(per)} للوحة؛ متوسط اللوحة في تلك المزادات بين {m(lo_a)} و{m(hi_a)}."
            else:
                reply += f" For a list of {lots} plates that is {m(per)} a plate; those auctions averaged {m(lo_a)} to {m(hi_a)} a plate."
    rows = [{"auction_number": r.get("auction_number"), "date": r.get("date"), "total": r.get("total"), "n": r.get("n")} for r in nights]
    plan = PlanOut(lang=lang, reply=reply)  # type: ignore[arg-type]
    plan.cards = [{"type": "nights", "kind": kind, "target": amount, "reached": k, "rows": rows}]
    return plan


def _books_or_page(user_text: str, ui_state: dict[str, Any], lang: str, trace: dict[str, Any]) -> PlanOut | None:
    """Questions about a page itself, and about the ownership books, before the auction rules see them."""
    from .books_intent import books_followup, books_query, page_question

    tab = str(ui_state.get("tab") or "")
    check = _price_check(user_text, ui_state, lang) or _target_check(user_text, ui_state, lang)
    if check is not None:
        trace["route"] = "direct"
        trace["direct"] = "price_check" if (check.cards or [{}])[0].get("type") == "estimate" else "target_check"
        return check
    page = page_question(user_text, tab)
    if page:
        topic = knowledge.BY_ID.get(f"page_{page}")
        plan = PlanOut(lang=lang, reply=topic.answer["ar" if lang == "ar" else "en"] if topic else "")  # type: ignore[arg-type]
        card = _page_card(page)
        plan.cards = [{**card, "asked": True}] if card else None
        trace["route"] = "direct"
        trace["direct"] = "page"
        return plan
    args = books_followup(ui_state.get("last_query"), user_text, tab) or books_query(user_text, tab)
    if not args:
        return None
    clean = {k: v for k, v in args.items() if v not in (None, False)}
    tr = run_data_tool("data.books", clean)
    if not tr.get("ok"):
        return None
    res = tr.get("result") or {}
    dest = "books" if res.get("source") == "transfers" else "odesk"
    plan = PlanOut(lang=lang, reply=_books_reply(lang, res), tool_results=[tr])  # type: ignore[arg-type]
    if dest != tab:
        plan.show = _typed([{"name": "navigate", "tab": dest}])
    trace["route"] = "direct"
    trace["direct"] = "books"
    return plan


def _force_named_tab(
    actions: list[dict[str, Any]],
    entities: dict[str, Any],
    user_text: str,
) -> list[dict[str, Any]]:
    """If they named a screen, the page must change. Never leave that to the model."""
    dest = entities.get("tab") or parse_tab(user_text)
    if dest not in _TAB_LABEL["en"]:
        return actions
    out = [a for a in actions if not (a.get("name") == "navigate" and a.get("tab") != dest)]
    if not any(a.get("name") == "navigate" and a.get("tab") == dest for a in out):
        out.insert(0, {"name": "navigate", "tab": dest})
    wizard_vals = any(entities.get(k) for k in ("kind", "n_lots", "kind_mix", "patterns", "amount_aed", "date"))
    if dest != "pattern" and not wizard_vals:
        out = [a for a in out if not str(a.get("name") or "").startswith("strategy.")]
    return out


def _asked_mix_slot(last_assistant: str, missing: list[str] | None = None) -> str | None:
    last = (last_assistant or "").strip()
    for key in ("mix_private", "mix_classic", "mix_motorcycle"):
        if last in {ask_text("en", key), ask_text("ar", key)}:
            return key
    if last in {ask_text("en", "kind_mix"), ask_text("ar", "kind_mix")}:
        return "mix_private"
    if missing and missing[0] in ("mix_private", "mix_classic", "mix_motorcycle"):
        return missing[0]
    return None


def _apply_mix_answer(entities: dict[str, Any], user_text: str, last_assistant: str, missing: list[str]) -> None:
    """A bare 0–MAX_LOTS after a split prompt fills that kind, not the list size."""
    slot = _asked_mix_slot(last_assistant, missing)
    if not slot:
        return
    if entities.get("kind_mix") and len(_mix_ints(entities.get("kind_mix"))) == 3:
        return
    n = parse_mix_count(user_text)
    if n is None:
        return
    key = slot.replace("mix_", "")
    if key not in _MIX_KINDS:
        return
    entities["kind_mix"] = {key: n}
    entities["kind"] = "all"
    entities["n_lots"] = None
    entities["q"] = None


def _tab_intent(tab: str | None) -> str | None:
    return {"book": "search_sold", "available": "search_unsold", "market": "market_filter"}.get(tab or "")


_REFINE_CUES = (
    "make it",
    "change",
    "filter",
    "only",
    "just ",
    "instead",
    "put ",
    "putting",
    "try ",
    "trying",
    "switch",
    "set ",
    "narrow",
    "اجعل",
    "غير ",
    "فلتر",
    "صفي",
    "فقط",
    "بدل",
    "خلي",
    "حط",
    "جرب",
    "النوع",
)
_SELL_CUES = ("sell", "selling", "auction list", "بيع", "نبيع", "ابيع")


def _kind_only_on_data_tab(entities: dict[str, Any], tab_now: str, text: str) -> bool:
    """'now make it classic' while browsing data: a filter change, not a new strategy."""
    if tab_now not in DATA_TABS:
        return False
    if entities.get("tab"):
        return False
    if not entities.get("kind"):
        return False
    extra = (
        "n_lots",
        "kind_mix",
        "patterns",
        "amount_aed",
        "date",
        "proceed",
        "yes",
        "q",
        "digits",
        "year",
        "month",
        "channel",
        "sold_pattern",
        "group_by",
        "metric",
        "auction",
        "category",
    )
    if any(entities.get(k) for k in extra):
        return False
    fold = _fold(text)
    if any(p in fold for p in _SELL_CUES):
        return False
    if any(_fold(p) in fold for p in ("unsold", "غير مباع", "غير المباع", "available", "المخزون")):
        return False
    intent = entities.get("intent")
    if intent and intent not in ("search_unsold", "search_sold", "market_filter"):
        return False
    return any(p in fold for p in _REFINE_CUES)


def _support_suffix(lang: str) -> str:
    try:
        from src.mulkiya.settings import load_settings

        contact = str(load_settings().get("support_contact") or "").strip()
    except Exception:
        contact = ""
    if not contact:
        return ""
    if lang == "ar":
        return f" إذا احتجت شخصاً: {contact}"
    return f" If you need a person: {contact}"


def _fallback_plan(
    lang: str,
    missing: list[str],
    entities: dict[str, Any],
    *,
    tab: str = "",
    strategy_flow: bool = False,
) -> PlanOut:
    if entities.get("contains"):
        return _stamp_ask_key(
            PlanOut(reply=ask_text(lang, "exact_only"), ask=ask_text(lang, "exact_only"), confirm=False, lang=lang),
            lang,
        )
    if entities.get("smalltalk"):
        hi = "أهلا. شو نعمل؟" if lang == "ar" else "Hi. What should we do?"
        return _stamp_ask_key(PlanOut(reply=hi, ask=None, confirm=False, lang=lang), lang)
    if not strategy_flow:
        q = hint_text(lang, tab) if tab else ask_text(lang, "offline_ask")
        q = q + _support_suffix(lang)
        return _stamp_ask_key(PlanOut(reply=q, ask=None, confirm=False, lang=lang), lang)
    key = missing[0] if missing else "offline_ask"
    q = ask_text(lang, key)
    return _stamp_ask_key(PlanOut(reply=q, ask=q, confirm=False, lang=lang), lang)


def _auction_years(auction: int, plate_type: str) -> list[int]:
    try:
        from ..dashboard import resolve_auction_year

        return resolve_auction_year(int(auction), plate_type)
    except Exception:
        return []


def _pick_side(side: Any) -> dict[str, Any]:
    if not isinstance(side, dict):
        return {}
    out: dict[str, Any] = {}
    if side.get("year") not in (None, "", "all"):
        try:
            out["year"] = int(side["year"])
        except (TypeError, ValueError):
            pass
    if side.get("auction") not in (None, ""):
        try:
            out["auction"] = int(side["auction"])
        except (TypeError, ValueError):
            pass
    if side.get("channel") in ("live", "electronic"):
        out["channel"] = side["channel"]
    return out


def _compare_action(entities: dict[str, Any], ui_state: dict[str, Any]) -> dict[str, Any] | None:
    """compare.show from a sentence, or a one-side follow-up on the Compare screen.

    Sets entities["compare_ask"] when a question is needed instead of an action.
    """
    cmp = entities.get("compare") if isinstance(entities.get("compare"), dict) else {}
    shown = ui_state.get("compare") if isinstance(ui_state.get("compare"), dict) else {}
    kind = entities.get("kind")
    plate_type = kind if kind in ("private", "classic", "motorcycle", "all") else (shown.get("plate_type") or "all")
    if plate_type not in ("private", "classic", "motorcycle", "all"):
        plate_type = "all"
    digits = entities.get("digits") if entities.get("digits") in (1, 2, 3, 4, 5) else shown.get("digits")
    if cmp.get("same_length") and entities.get("digits") not in (1, 2, 3, 4, 5):
        est = ui_state.get("estimate") if isinstance(ui_state.get("estimate"), dict) else {}
        last = est.get("last") if isinstance(est.get("last"), dict) else {}
        plate = str(last.get("plate") or est.get("plate") or "").strip()
        if plate.isdigit() and 1 <= len(plate) <= 5:
            digits = len(plate)
            if last.get("plate_type") in ("private", "classic", "motorcycle") and not kind:
                plate_type = last["plate_type"]
    pattern = entities.get("sold_pattern") or shown.get("pattern")
    if pattern not in SOLD_PATTERNS:
        pattern = None

    a: dict[str, Any] = {}
    b: dict[str, Any] = {}
    if cmp.get("swap"):
        prev_a, prev_b = _pick_side(shown.get("a")), _pick_side(shown.get("b"))
        if not (prev_a and prev_b):
            entities["compare_ask"] = ("compare_need_two", {})
            return None
        a, b = prev_b, prev_a
    elif cmp.get("latest_two"):
        try:
            from ..dashboard import auction_catalog

            cat = auction_catalog(plate_type)[:2]
        except Exception:
            cat = []
        if len(cat) < 2:
            entities["compare_ask"] = ("compare_need_two", {})
            return None
        # Newest on the right, so the delta reads "older -> newer".
        a = {"year": int(cat[1]["year"]), "auction": int(cat[1]["auction_number"])}
        b = {"year": int(cat[0]["year"]), "auction": int(cat[0]["auction_number"])}
        entities["compare_years"] = [a["year"], b["year"], a["auction"], b["auction"]]
    elif cmp.get("years"):
        a, b = {"year": int(cmp["years"][0])}, {"year": int(cmp["years"][1])}
    elif cmp.get("auctions"):
        n1, n2 = int(cmp["auctions"][0]), int(cmp["auctions"][1])
        hint_year = cmp.get("year")
        sides = []
        for n in (n1, n2):
            years = _auction_years(n, plate_type)
            if not years:
                entities["compare_ask"] = ("compare_unknown_auction", {"n": str(n), "years": ""})
                return None
            if hint_year and int(hint_year) in years:
                sides.append({"year": int(hint_year), "auction": n})
            elif len(years) == 1:
                sides.append({"year": years[0], "auction": n})
            else:
                entities["compare_years"] = years
                entities["compare_ask"] = (
                    "compare_which_year",
                    {"n": str(n), "years": " / ".join(str(y) for y in years)},
                )
                return None
        a, b = sides[0], sides[1]
    elif cmp.get("channels"):
        a, b = {"channel": cmp["channels"][0]}, {"channel": cmp["channels"][1]}
        if cmp.get("year"):
            a["year"] = b["year"] = int(cmp["year"])  # "electronic vs live for 2026": both sides in 2026
    else:
        # One value only. On the Compare screen it replaces a side; elsewhere we need two.
        single: dict[str, Any] = {}
        if cmp.get("auction") is not None:
            years = _auction_years(int(cmp["auction"]), plate_type)
            hint_year = cmp.get("year")
            if hint_year and int(hint_year) in years:
                single = {"year": int(hint_year), "auction": int(cmp["auction"])}
            elif len(years) == 1:
                single = {"year": years[0], "auction": int(cmp["auction"])}
            elif len(years) > 1:
                entities["compare_years"] = years
                entities["compare_ask"] = (
                    "compare_which_year",
                    {"n": str(cmp["auction"]), "years": " / ".join(str(y) for y in years)},
                )
                return None
            else:
                entities["compare_ask"] = ("compare_unknown_auction", {"n": str(cmp["auction"]), "years": ""})
                return None
        elif cmp.get("year") is not None:
            single = {"year": int(cmp["year"])}
        elif entities.get("channel") in ("live", "electronic"):
            single = {"channel": entities["channel"]}
        prev_a, prev_b = _pick_side(shown.get("a")), _pick_side(shown.get("b"))
        if single and (prev_a or prev_b):
            which = entities.get("compare_side") or "b"
            if which == "a":
                a, b = single, prev_b or prev_a
            else:
                a, b = prev_a or prev_b, single
        elif not single and prev_a and prev_b and (kind or digits or pattern):
            a, b = prev_a, prev_b
        elif not single and not cmp and entities.get("tab") == "compare":
            # "open compare": just go there.
            return None
        else:
            entities["compare_ask"] = ("compare_need_two", {})
            return None

    if not a or not b:
        entities["compare_ask"] = ("compare_need_two", {})
        return None
    act: dict[str, Any] = {"name": "compare.show", "a": a, "b": b, "plate_type": plate_type}
    if digits in (1, 2, 3, 4, 5):
        act["digits"] = int(digits)
    if pattern:
        act["pattern"] = pattern
    return act


def _prefs_action(entities: dict[str, Any], ui_state: dict[str, Any]) -> dict[str, Any] | None:
    intent = entities.get("intent")
    if intent == "prefs_clear":
        return {"name": "prefs.clear"}
    if intent == "prefs_apply":
        prefs = ui_state.get("prefs") if isinstance(ui_state.get("prefs"), dict) else {}
        if not any(v not in (None, "", []) for v in prefs.values()):
            entities["prefs_ask"] = "prefs_empty"
            return None
        act: dict[str, Any] = {"name": "prefs.apply"}
        tab = entities.get("tab")
        if tab in ("market", "pattern", "value", "book", "available", "compare"):
            act["tab"] = tab
        return act
    # prefs_save
    act = {"name": "prefs.save"}
    kind = entities.get("kind")
    if kind in ("all", "private", "classic", "motorcycle"):
        act["kind"] = kind
    if entities.get("digits") in (1, 2, 3, 4, 5):
        act["digits"] = int(entities["digits"])
    pats = entities.get("patterns")
    if pats and pats != ["any"]:
        act["patterns"] = [p for p in pats if p != "any"]
    cat = entities.get("category")
    if isinstance(cat, int) and 1 <= cat <= 50:
        act["category_id"] = cat
    amount = entities.get("amount_aed")
    if isinstance(amount, int) and amount >= 1000:
        act["budget_aed"] = amount
    bd = entities.get("buy_date") or entities.get("date")
    if bd:
        act["target_date"] = str(bd)
    if len(act) == 1:
        # "save this as my preference": lift the filters from the screen they are on.
        here = str(ui_state.get("tab") or "")
        shown = ui_state.get(
            {"available": "unsold", "book": "book", "market": "market", "value": "estimate"}.get(here, "")
        )
        shown = shown if isinstance(shown, dict) else {}
        if shown.get("plate_type") in ("all", "private", "classic", "motorcycle"):
            act["kind"] = shown["plate_type"]
        if shown.get("digits") in (1, 2, 3, 4, 5):
            act["digits"] = int(shown["digits"])
        if shown.get("pattern") in SOLD_PATTERNS:
            act["patterns"] = [shown["pattern"]]
        if isinstance(shown.get("category_id"), int) and 1 <= shown["category_id"] <= 50 and here == "value":
            act["category_id"] = shown["category_id"]
        if here == "value" and shown.get("target_date"):
            act["target_date"] = str(shown["target_date"])
        if here == "pattern":
            strat = ui_state.get("strategy") if isinstance(ui_state.get("strategy"), dict) else {}
            if strat.get("kind") in ("all", "private", "classic", "motorcycle"):
                act["kind"] = strat["kind"]
            prefer = [p for p in (strat.get("prefer") or []) if p != "any"]
            if prefer:
                act["patterns"] = prefer
            if isinstance(strat.get("target_aed"), int) and strat["target_aed"] >= 1000:
                act["budget_aed"] = strat["target_aed"]
            if strat.get("auction_date"):
                act["target_date"] = str(strat["auction_date"])
    if len(act) == 1:
        entities["prefs_ask"] = "prefs_what"
        return None
    return act


def _entities_to_actions(entities: dict[str, Any], ui_state: dict[str, Any]) -> list[dict[str, Any]]:
    """Safe rule-based actions from extractors. LLM may add more; these are never guesses."""
    if entities.get("smalltalk"):
        return []
    actions: list[dict[str, Any]] = []
    intent = entities.get("intent")
    lookup = intent in ("count_unsold", "count_sold", "search_unsold", "search_sold", "estimate")
    if entities.get("set_lang") in ("en", "ar"):
        actions.append({"name": "set_language", "lang": entities["set_lang"]})
    if entities.get("set_theme") in ("paper", "night"):
        actions.append({"name": "set_theme", "theme": entities["set_theme"]})
    if intent == "export":
        actions.append({"name": "strategy.export_list"})
        return actions
    if intent == "wizard_step" or entities.get("wizard_step"):
        n = entities.get("wizard_step")
        if n in (1, 2, 3, 4):
            if str(ui_state.get("tab") or "") != "pattern":
                actions.append({"name": "navigate", "tab": "pattern"})
            actions.append({"name": "strategy.go_step", "n": int(n)})
            return actions
    kind = entities.get("kind")
    q = entities.get("q")
    tab = entities.get("tab")
    if tab in ("own", "books", "odesk"):
        actions.append({"name": "navigate", "tab": tab})
        return actions
    digits = entities.get("digits")
    auction = entities.get("auction")
    mix = entities.get("kind_mix") if isinstance(entities.get("kind_mix"), dict) else None
    plate_kind = kind if kind in ("private", "classic", "motorcycle", "all") else "all"

    # New filters stack on what the user already has on screen, unless they ask to clear.
    keep = not entities.get("reset")
    shown_unsold = ui_state.get("unsold") if isinstance(ui_state.get("unsold"), dict) else {}
    shown_book = ui_state.get("book") if isinstance(ui_state.get("book"), dict) else {}
    # Except when the message names its own slice: a plate number ("find unsold plate 8888" is not "8888 among the
    # classic 3-digit plates still on screen"), or a count that names what to count ("how many unsold palindromes").
    names_slice = any(entities.get(k) not in (None, "", []) for k in ("kind", "digits", "sold_pattern", "category"))
    said = _fold(str(entities.get("normalized_text") or ""))
    lookup = bool(re.search(r"\b(find|search|look for|look up|lookup|is there|do we have|have we got|check if)\b|ابحث|دور على|دور لي|عندنا|موجود", said))
    # "try putting 555" edits the search on screen and keeps its kind; "find unsold plate 8888" is a new lookup.
    fresh = (bool(q) and lookup) or (intent in ("count_unsold", "count_sold") and names_slice)

    def _no_clash(d_prev: Any) -> Any:
        """A digit filter on screen that the typed number cannot match ("8888" under "3 digits") goes."""
        if q and str(q).isdigit() and d_prev in (1, 2, 3, 4, 5) and int(d_prev) != len(str(q)):
            return None
        return d_prev

    def _search_args() -> dict[str, Any]:
        prev = shown_unsold if keep and not fresh else {}
        a: dict[str, Any] = {"plate_type": plate_kind}
        if kind not in ("private", "classic", "motorcycle", "all") and prev.get("plate_type") in ("private", "classic", "motorcycle", "all"):
            a["plate_type"] = prev["plate_type"]
        d = digits if digits in (1, 2, 3, 4, 5) else _no_clash(prev.get("digits"))
        if d in (1, 2, 3, 4, 5):
            a["digits"] = int(d)
        text_q = q or (prev.get("q") or None)
        if text_q:
            a["q"] = str(text_q)
        _pattern_and_category(a, prev)
        return a

    def _pattern_and_category(a: dict[str, Any], prev: dict[str, Any]) -> None:
        """'unsold palindromes', 'sold plates in category 8': the page has both filters, so use them."""
        pattern = entities.get("sold_pattern") or prev.get("pattern")
        if pattern in SOLD_PATTERNS:
            a["pattern"] = pattern
        cat = entities.get("category")
        if not isinstance(cat, int):
            cat = prev.get("category_id")
            cat = int(cat) if str(cat or "").isdigit() else None
        if isinstance(cat, int) and 1 <= cat <= 50 and a.get("plate_type") in ("private", "all"):
            a["category_id"] = cat

    def _sold_args() -> dict[str, Any]:
        prev = shown_book if keep and not fresh else {}
        a: dict[str, Any] = {"plate_type": plate_kind}
        if kind not in ("private", "classic", "motorcycle", "all") and prev.get("plate_type") in ("private", "classic", "motorcycle", "all"):
            a["plate_type"] = prev["plate_type"]
        d = digits if digits in (1, 2, 3, 4, 5) else _no_clash(prev.get("digits"))
        if d in (1, 2, 3, 4, 5):
            a["digits"] = int(d)
        text_q = q or (prev.get("q") or None)
        if text_q:
            a["q"] = str(text_q)
        pick = auction or prev.get("auction")
        if pick:
            a["auction"] = str(pick)
        year = entities.get("year") or prev.get("year")
        if year:
            a["year"] = str(year)
        channel = entities.get("channel") or prev.get("channel")
        if channel in ("live", "electronic"):
            a["channel"] = channel
        _pattern_and_category(a, prev)
        sort = entities.get("sort") or prev.get("sort")
        if not keep:
            sort = entities.get("sort") or "date"
        if sort in ("date", "price"):
            a["sort"] = sort
        return a

    if intent in DATA_QUESTION_INTENTS:
        if intent == "prefs_show":
            prefs = ui_state.get("prefs") if isinstance(ui_state.get("prefs"), dict) else {}
            actions.append({"name": "data.prefs_echo", "prefs": dict(prefs)})
            return actions
        if intent == "ask_meta":
            actions.append({"name": "data.meta"})
            return actions
        if intent == "ask_pulse":
            a = {"name": "data.market_pulse", "plate_type": kind if kind in ("private", "classic", "motorcycle", "all") else "all"}
            if digits in (1, 2, 3, 4, 5):
                a["digits"] = int(digits)
            actions.append(a)
            return actions
        if intent in ("ask_trend", "ask_breakdown", "ask_top"):
            text_now = str(entities.get("normalized_text") or "")
            sl = _slice_args(entities)
            if intent == "ask_top":
                a = {"name": "data.top_sales", **sl, "n": parse_top_n(text_now) or 10}
                if wants_lowest(text_now):
                    a["order"] = "asc"
            elif intent == "ask_breakdown":
                pair = two_of_a_kind(text_now) or {}
                a = {
                    "name": "data.breakdown",
                    **sl,
                    "by": pair.get("by") or parse_chart_by(text_now) or "pattern",
                    "metric": pair.get("metric") or parse_chart_metric(text_now) or "aed",
                }
                own = {"kind": "plate_type", "channel": "channel", "pattern": "pattern", "digits": "digits", "category": "category_id"}
                a.pop(own.get(a["by"], ""), None)  # splitting by a dimension keeps every value of it
                if pair.get("keys") and len(pair["keys"]) == 2:
                    a["focus"] = pair["keys"]
                month_no = entities.get("month")
                if isinstance(month_no, int) and 1 <= month_no <= 12 and a["by"] != "month":
                    a["month"] = month_no  # "which pattern sells in December": that calendar month, every year
                if not pair.get("metric") and not parse_chart_metric(text_now) and _SUITS.search(_fold(text_now)):
                    a["metric"] = "n"  # "which pattern suits a December auction": what sells, not one big sale
            else:
                by = "month" if sl.get("year") else parse_trend_by(text_now)
                a = {"name": "data.trend", **sl, "by": by, "metric": parse_chart_metric(text_now) or "aed"}
                month_no = entities.get("month")
                if isinstance(month_no, int) and 1 <= month_no <= 12 and not _TREND_MONTHLY.search(_fold(text_now)):
                    # "how did palindromes do in December": that month in each year (or in the year named)
                    a["month"] = month_no
                    a["by"] = "month" if sl.get("year") else "year"
            actions.append(a)
            return actions
        if intent in ("ask_biggest_auction", "ask_latest_auction", "ask_auction_count"):
            a = {"name": "data.auction_catalog", "plate_type": kind if kind in ("private", "classic", "motorcycle", "all") else "all"}
            if entities.get("year"):
                a["year"] = int(entities["year"])
            if intent != "ask_biggest_auction":
                a["ask"] = "latest" if intent == "ask_latest_auction" else "count"
            n_top = parse_top_n(str(entities.get("normalized_text") or ""))
            if n_top:
                a["limit"] = n_top
            actions.append(a)
            return actions
        a = {"name": "data.market_summary", "plate_type": kind if kind in ("private", "classic", "motorcycle", "all") else "all"}
        if digits in (1, 2, 3, 4, 5):
            a["digits"] = int(digits)
        if entities.get("sold_pattern") in SOLD_PATTERNS:
            a["pattern"] = entities["sold_pattern"]
        if entities.get("year"):
            a["year"] = int(entities["year"])
        if entities.get("channel") in ("live", "electronic"):
            a["channel"] = entities["channel"]
        if auction and str(auction).isdigit() and a.get("year"):
            a["auction"] = int(auction)
        actions.append(a)
        return actions

    if intent == "market_filter":
        if entities.get("reset"):
            actions.append(
                {
                    "name": "market.filter",
                    "plate_type": kind if kind in ("private", "classic", "motorcycle", "all") else "all",
                    "year": "all",
                    "group_by": "digits",
                    "metric": "aed",
                    "reset": True,
                }
            )
            actions.insert(0, {"name": "navigate", "tab": "market"})
            return actions
        a: dict[str, Any] = {"name": "market.filter"}
        if kind in ("private", "classic", "motorcycle", "all"):
            a["plate_type"] = kind
        if digits in (1, 2, 3, 4, 5):
            a["digits"] = digits
        if entities.get("year"):
            a["year"] = str(entities["year"])
        if entities.get("month"):
            shown_m = ui_state.get("market") if isinstance(ui_state.get("market"), dict) else {}
            year_ok = entities.get("year") or (shown_m.get("year") not in (None, "", "all"))
            if not year_ok:
                a["year"] = str(entities.get("year") or _latest_year_with(int(entities["month"])))
                year_ok = True
            if year_ok:
                a["month"] = int(entities["month"])
        if entities.get("group_by"):
            a["group_by"] = entities["group_by"]
        if entities.get("metric") in ("aed", "n"):
            a["metric"] = entities["metric"]
        channel = entities.get("channel")
        if channel in ("live", "electronic"):
            a["channel"] = channel
        pattern = entities.get("sold_pattern")
        if pattern in SOLD_PATTERNS:
            a["pattern"] = pattern
        cat = entities.get("category")
        if isinstance(cat, int) and 1 <= cat <= 50 and a.get("plate_type") in (None, "private", "all"):
            a["category_id"] = cat
        if len(a) > 1:
            actions.append(a)
        # Always click the tab they named. A no-op click is better than leaving them stuck.
        actions.insert(0, {"name": "navigate", "tab": "market"})
        return actions

    if intent == "count_unsold":
        a = {"name": "data.count_unsold", **_search_args()}
        actions.append(a)
        return actions
    if intent == "count_sold":
        c = {"name": "data.count_sold", **_sold_args()}
        for k_ent, k_arg in (("price_min", "min_price"), ("price_max", "max_price")):
            if isinstance(entities.get(k_ent), int) and entities[k_ent] > 0:
                c[k_arg] = entities[k_ent]  # "how many sold for over 1 million"
        month_no = entities.get("month")
        if isinstance(month_no, int) and 1 <= month_no <= 12:
            c["month"] = month_no  # "how many sold in December": the latest December on file unless a year is named
            if not c.get("year"):
                c["year"] = str(_latest_year_with(month_no))
        if c.get("min_price") or c.get("max_price") or c.get("month"):
            c.pop("sort", None)
        actions.append(c)
        return actions
    if intent == "search_unsold":
        actions.append({"name": "unsold.search", **_search_args()})
        return actions
    if intent == "search_sold":
        actions.append({"name": "sold.search", **_sold_args()})
        return actions
    if intent == "estimate" or tab == "value":
        shown_est = ui_state.get("estimate") if isinstance(ui_state.get("estimate"), dict) else {}
        already_there = str(ui_state.get("tab") or "") == "value"
        a: dict[str, Any] = {"name": "estimate.value"}
        use_kind = kind if kind in ("private", "classic", "motorcycle") else (shown_est.get("plate_type") if already_there else None)
        if use_kind in ("private", "classic", "motorcycle"):
            a["plate_type"] = use_kind
        cat = entities.get("category")
        if not (isinstance(cat, int) and 1 <= cat <= 50) and already_there:
            prev_cat = shown_est.get("category_id")
            if isinstance(prev_cat, int) and 1 <= prev_cat <= 50:
                cat = prev_cat
        if isinstance(cat, int) and 1 <= cat <= 50 and a.get("plate_type", "private") == "private":
            a["category_id"] = cat  # categories are private plates only: "and as a classic?" drops it
        text_q = q or ((shown_est.get("plate") or None) if already_there else None)
        if text_q:
            a["number"] = str(text_q)
        bd = entities.get("buy_date")
        if bd:
            a["date"] = str(bd)
        elif already_there and shown_est.get("target_date"):
            a["date"] = str(shown_est["target_date"])
        actions.append(a)
        return actions

    if intent == "compare":
        act = _compare_action(entities, ui_state)
        if act:
            actions.append(act)
        elif not entities.get("compare_ask") and (tab == "compare" or str(ui_state.get("tab") or "") != "compare"):
            actions.append({"name": "navigate", "tab": "compare"})
        return actions

    if intent in PREFS_INTENTS:
        act = _prefs_action(entities, ui_state)
        if act:
            actions.append(act)
        return actions

    ui_strat = ui_state.get("strategy") if isinstance(ui_state.get("strategy"), dict) else {}
    mix_new = _mix_ints(mix)
    merged_mix = dict(_mix_ints(ui_strat.get("kind_mix")))
    merged_mix.update(mix_new)
    if mix_new:
        kind = "all"

    if tab and not lookup:
        actions.append({"name": "navigate", "tab": tab})
    if kind:
        actions.append({"name": "strategy.set_kind", "kind": kind})
        if tab is None:
            actions.append({"name": "navigate", "tab": "pattern"})
    lots = entities.get("n_lots")
    if mix_new and _mix_ok("all", merged_mix, None):
        total = merged_mix["private"] + merged_mix["classic"] + merged_mix["motorcycle"]
        if isinstance(lots, int) and lots != total:
            pass
        else:
            actions.append(
                {
                    "name": "strategy.set_kind_mix",
                    "private": merged_mix["private"],
                    "classic": merged_mix["classic"],
                    "motorcycle": merged_mix["motorcycle"],
                }
            )
    elif mix_new:
        actions.append({"name": "strategy.set_kind_mix", **mix_new})
    all_mode = kind == "all" or ui_strat.get("kind") == "all" or bool(mix_new)
    if isinstance(lots, int) and MIN_LOTS <= lots <= MAX_LOTS:
        if all_mode:
            pass
        else:
            actions.append({"name": "strategy.set_lots", "n": lots})
            if tab is None and not kind and not any(x.get("name") == "navigate" for x in actions):
                actions.append({"name": "navigate", "tab": "pattern"})
    pats = entities.get("patterns")
    if pats:
        actions.append({"name": "strategy.set_patterns", "patterns": pats})
    if entities.get("proceed") and not pats:
        strat = ui_state.get("strategy") or {}
        if not (strat.get("prefer") or []):
            actions.append({"name": "strategy.set_patterns", "patterns": ["any"]})
    amount = entities.get("amount_aed")
    if isinstance(amount, int) and amount >= 50_000:
        actions.append({"name": "strategy.set_target", "amount_aed": amount})
    dt = entities.get("date")
    if dt:
        actions.append({"name": "strategy.set_date", "date": dt})
    section = entities.get("revise") or entities.get("section")
    step = {
        "kind": 1,
        "n_lots": 1,
        "kind_mix": 1,
        "mix_private": 1,
        "mix_classic": 1,
        "mix_motorcycle": 1,
        "prefer": 2,
        "target_aed": 3,
        "auction_date": 3,
    }.get(section or "")
    if step and (entities.get("revise") or entities.get("change")):
        if not any(a.get("name") == "strategy.go_step" for a in actions):
            row = {"name": "strategy.go_step", "n": step}
            if section:
                row["section"] = section
            actions.append(row)
    return actions


def merge_actions(base: list[dict[str, Any]], extra: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Later extra wins per name (except navigate which we keep first)."""
    by_name: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for a in base + extra:
        n = a.get("name")
        if not n:
            continue
        if n not in by_name:
            order.append(n)
        by_name[n] = a
    return [by_name[n] for n in order]


def arrange_actions(actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    nav = [a for a in actions if a.get("name") == "navigate"]
    strat = [a for a in actions if str(a.get("name") or "").startswith("strategy.")]
    rest = [a for a in actions if a.get("name") != "navigate" and not str(a.get("name") or "").startswith("strategy.")]
    strat.sort(key=lambda a: _STRAT_RANK.get(str(a.get("name")), 50))
    return nav + strat + rest


def prune_strategy_actions(actions: list[dict[str, Any]], ui_state: dict[str, Any]) -> list[dict[str, Any]]:
    """Drop strategy actions that skip an unresolved prerequisite."""
    kept: list[dict[str, Any]] = []
    for a in arrange_actions(actions):
        name = a.get("name")
        sim = simulate(ui_state, kept)
        miss = missing_fields(sim.get("strategy") if isinstance(sim.get("strategy"), dict) else {})
        kind_now = (sim.get("strategy") or {}).get("kind")
        size_miss = ("kind", "n_lots", "kind_mix", "mix_private", "mix_classic", "mix_motorcycle", "lot_range")
        if name == "strategy.set_kind_mix" and kind_now != "all":
            continue
        if name == "strategy.set_patterns" and any(k in miss for k in size_miss):
            continue
        if name == "strategy.set_date" and any(k in miss for k in size_miss):
            continue
        if name == "strategy.set_target" and any(k in miss for k in size_miss):
            continue
        kept.append(a)
    return kept


def _is_compare_year_ask(last_assistant: str) -> bool:
    last = (last_assistant or "").strip()
    if not last:
        return False
    for pack in ("en", "ar"):
        tmpl = ask_text(pack, "compare_which_year")
        pat = re.escape(tmpl).replace(re.escape("{n}"), r"\d+").replace(re.escape("{years}"), r".+?")
        if re.fullmatch(pat, last):
            return True
    return False


def _ask_fmt(lang: str, key: str, vars_: dict[str, Any]) -> str:
    tmpl = ask_text(lang, key)
    try:
        return tmpl.format(**{k: str(v) for k, v in (vars_ or {}).items()})
    except (KeyError, IndexError):
        return tmpl


def _ask_set(*keys: str) -> set[str]:
    out: set[str] = set()
    for key in keys:
        out.add(ask_text("en", key))
        out.add(ask_text("ar", key))
    return out


def _multi_step(user_text: str, ui_state: dict[str, Any], lang: str) -> PlanOut | None:
    """'private 4-digit in market, then compare 2025 vs 2024': one turn, ordered actions.

    Every step must be fully rule-covered; the wizard and clarifying questions fall back to the normal path.
    """
    segments = split_turns(user_text)
    if len(segments) < 2:
        return None
    state: dict[str, Any] = dict(ui_state or {})
    client_actions: list[dict[str, Any]] = []
    tool_results: list[dict[str, Any]] = []
    replies: list[str] = []
    for seg in segments:
        ents = extract_entities(seg, state)
        if ents.get("set_lang") in ("en", "ar"):
            lang = ents["set_lang"]
        if ents.get("smalltalk") or ents.get("contains"):
            return None
        acts = _entities_to_actions(ents, state)
        if ents.get("compare_ask") or ents.get("prefs_ask") or not acts:
            return None
        if any(str(a.get("name") or "").startswith("strategy.") for a in acts):
            return None
        if not rules_cover_turn(ents, acts, filling_strategy(ents, state)):
            return None
        step_tools: list[dict[str, Any]] = []
        step_client: list[dict[str, Any]] = []
        for a in acts:
            if a.get("name") in SERVER_NAMES:
                _emit("data", str(a["name"]))
                step_tools.append(run_data_tool(str(a["name"]), a))
            elif a.get("name") in CLIENT_NAMES:
                step_client.append(a)
        if step_tools:
            tool_results.extend(step_tools)
            line = _reply_from_tools(lang, step_tools, ents.get("intent"))
            if line:
                replies.append(line)
        client_actions.extend(step_client)
        state = simulate(state, step_client)
    typed: list[Action] = []
    for a in client_actions:
        try:
            typed.append(action_from_dict(a))
        except (ValidationError, ValueError):
            continue
    if not typed and not tool_results:
        return None
    plan = PlanOut(
        reply=" ".join(replies),
        actions=typed,
        ask=None,
        confirm=False,
        lang=lang,  # type: ignore[arg-type]
        tool_results=tool_results or None,
    )
    ents_final: dict[str, Any] = {"intent": "multi", "normalized_text": user_text, "trusted_reply": bool(replies)}
    return _finalize(plan, lang, state, ents_final, user_text, tool_results, [], False)


def _chat_core(req: ChatIn, llm: LLM, trace: dict[str, Any]) -> PlanOut:
    lang = "ar" if req.lang == "ar" else "en"
    ui_state = req.ui_state or {}
    user_text = _user_text(req.messages)
    trace.update(covered=True, tab=str(ui_state.get("tab") or ""), lang=lang)
    multi = _multi_step(user_text, ui_state, lang)
    if multi is not None:
        trace["route"] = "multi"
        return multi
    mid_wizard = (ui_state.get("tab") or "") == "pattern" and bool(
        (ui_state.get("strategy") or {}).get("kind") if isinstance(ui_state.get("strategy"), dict) else False
    )
    direct = None if mid_wizard and not _QUESTIONISH.search(_fold(user_text)) else _books_or_page(user_text, ui_state, lang, trace)
    if direct is not None:
        return direct
    entities = extract_entities(user_text, ui_state)
    trace["entities"] = entities
    if entities.get("group_by") and not any(entities.get(k) for k in STRATEGY_KEYS):
        # "change the chart to group by kind": a chart grouping, not "change the kind" in the wizard.
        entities["section"] = None
        entities["change"] = False
    if is_definition_question(user_text) and (ui_state.get("tab") or "") != "pattern":
        # "what does palindrome mean" / "وش يعني الطردي العكسي": the guide answers. The pattern or kind
        # named in it is neither a filter nor an answer to the auction wizard.
        for k in ("patterns", "sold_pattern", "kind", "kind_mix", "n_lots", "section", "change", "tab"):
            entities[k] = None  # the page named in it ("الثقة في التقدير") is the subject, not a destination
    if (
        entities.get("section")
        and entities.get("intent") in (DATA_QUESTION_INTENTS | LOOKUP_INTENTS)
        and not (entities.get("change") or entities.get("revise") or entities.get("revise_followup"))
        and (ui_state.get("tab") or "") != "pattern"
    ):
        # "which kind brings in the most money": "kind" is what to split the answer by, not a wizard step.
        entities["section"] = None
    if entities.get("intent") in DATA_QUESTION_INTENTS and (ui_state.get("tab") or "") != "pattern":
        # "اي شهر عادة يكون فيه افضل مبيعات": "any" is not a wizard answer on a data question
        if entities.get("patterns") == ["any"]:
            entities["patterns"] = None
        entities["n_lots"] = None
        entities["kind_mix"] = None
    if entities.get("set_lang") in ("en", "ar"):
        lang = entities["set_lang"]
    strategy = ui_state.get("strategy") if isinstance(ui_state.get("strategy"), dict) else {}
    missing = missing_fields(strategy)
    tab_now = str(ui_state.get("tab") or "")
    last_assistant = _last_assistant_text(req.messages)
    kind_asks = _ask_set("kind")
    lots_asks = _ask_set("n_lots", "change_lots")
    date_only_asks = _ask_set("auction_date")
    prefer_asks = _ask_set("prefer")
    sale_date_asks = _ask_set("change_date")
    sale_price_asks = _ask_set("change_price")
    if last_assistant in sale_date_asks | sale_price_asks:
        entities["revise_followup"] = True
    elif is_keep(user_text) and last_assistant in kind_asks | lots_asks | date_only_asks | prefer_asks:
        entities["revise_followup"] = True
    _apply_mix_answer(entities, user_text, last_assistant, missing)
    preview_mix = dict(_mix_ints(strategy.get("kind_mix")))
    preview_mix.update(_mix_ints(entities.get("kind_mix")))
    if len(preview_mix) == 3:
        mix_total = preview_mix["private"] + preview_mix["classic"] + preview_mix["motorcycle"]
        if mix_total < MIN_LOTS or mix_total > MAX_LOTS:
            return _stamp_ask_key(
                PlanOut(
                    reply=ask_text(lang, "lot_range"),
                    ask=ask_text(lang, "lot_range"),
                    confirm=False,
                    lang=lang,
                ),
                lang,
            )

    # "yes" answers whatever was last asked. It must not wake the wizard on its own.
    kept_yes = bool(entities.get("yes"))
    if entities.get("yes") and not _awaiting_yes(ui_state, strategy, last_assistant, lang):
        entities["yes"] = False

    # The last wizard question owns this reply (skip optional patterns, bind lots number-words, …).
    _apply_last_ask(entities, user_text, last_assistant, strategy)
    if not entities.get("patterns") and (entities.get("no") or entities.get("proceed")):
        if _asked_prefer(last_assistant) or (entities.get("no") and missing[:1] == ["prefer"]):
            entities["patterns"] = ["any"]
            entities["proceed"] = True

    def _new_vals() -> bool:
        return any(entities.get(k) for k in ("kind", "n_lots", "kind_mix", "patterns", "amount_aed", "date"))

    keeping = is_keep(user_text) or kept_yes
    if keeping and not _new_vals():
        if last_assistant in kind_asks and strategy.get("kind"):
            entities["revise"] = "kind_mix" if strategy.get("kind") == "all" else "n_lots"
        elif last_assistant in lots_asks:
            n = strategy.get("n_lots")
            if isinstance(n, int) and MIN_LOTS <= n <= MAX_LOTS:
                entities["n_lots"] = n

    change_asks = {ask_text("en", "change_what"), ask_text("ar", "change_what")}
    section = entities.get("section")
    if section == "n_lots" and strategy.get("kind") == "all":
        section = "kind_mix"
        entities["section"] = section
    if last_assistant in change_asks and entities.get("no") and not _new_vals() and not section:
        return _stamp_ask_key(PlanOut(reply=ack_text(lang, "confirm_again"), confirm=True, lang=lang), lang)
    if (
        strategy.get("kind")
        and (entities.get("change") or last_assistant in change_asks)
        and not _new_vals()
        and not section
        and not entities.get("yes")
        and not entities.get("no")
        and not keeping
    ):
        q = ask_text(lang, "change_what")
        return _stamp_ask_key(PlanOut(reply=q, ask=q, confirm=False, lang=lang), lang)
    if section and not _new_vals() and (
        last_assistant in change_asks or entities.get("change") or not missing_fields(strategy)
    ):
        entities["revise"] = section
    answering_change = last_assistant in change_asks or bool(entities.get("change"))
    wizard_done = bool(strategy.get("built")) or not missing_fields(strategy)
    if entities.get("section") and (answering_change or (wizard_done and tab_now == "pattern")):
        entities["intent"] = None
        entities["tab"] = None
        entities["q"] = None

    # Answering "Auction 71 ran in 2023 / 2024. Which year?": redo the compare with that year.
    if _is_compare_year_ask(last_assistant):
        year_m = re.search(r"\b(19\d{2}|20\d{2})\b", _fold(user_text))
        if year_m:
            earlier = extract_entities(_prev_user_text(req.messages), ui_state)
            prev_cmp = earlier.get("compare") if isinstance(earlier.get("compare"), dict) else {}
            if prev_cmp:
                merged_cmp = dict(prev_cmp)
                merged_cmp["year"] = int(year_m.group(1))
                merged_cmp.pop("years", None)
                entities["compare"] = merged_cmp
                entities["intent"] = "compare"
                entities["year"] = None
                entities["q"] = None
                for key in ("kind", "digits", "sold_pattern"):
                    if not entities.get(key) and earlier.get(key):
                        entities[key] = earlier[key]

    # Answering "Past sales filter, or Auction strategy?": re-apply the earlier request.
    if last_assistant in _ambiguous_asks(lang):
        earlier = extract_entities(_prev_user_text(req.messages), ui_state)
        for key in ("kind", "digits", "q", "year", "sort", "channel", "sold_pattern", "month", "group_by", "metric", "category"):
            if not entities.get(key) and earlier.get(key):
                entities[key] = earlier[key]
        if _picked_strategy(user_text) and not _picked_filter(user_text):
            entities["intent"] = None
            entities["tab"] = "pattern"
        else:
            entities["intent"] = _tab_intent(entities.get("tab") or tab_now)
    elif _kind_only_on_data_tab(entities, tab_now, user_text):
        # On a data screen, a bare kind means "filter this view" unless the wizard is mid-flight.
        if strategy.get("kind"):
            q = ask_text(lang, f"ambiguous_{tab_now}")
            return _stamp_ask_key(PlanOut(reply=q, ask=q, confirm=False, lang=lang), lang)  # type: ignore[arg-type]
        entities["intent"] = _tab_intent(tab_now)

    if entities.get("contains") and not entities.get("q"):
        return _fallback_plan(lang, missing, entities)
    if entities.get("contains"):
        # they named a number but asked for contains: refuse, do not search-as-contains
        return _stamp_ask_key(
            PlanOut(
                reply=ask_text(lang, "exact_only"),
                ask=ask_text(lang, "exact_only"),
                confirm=False,
                lang=lang,
            ),
            lang,
        )

    lots = entities.get("n_lots")
    if isinstance(lots, int) and (lots < MIN_LOTS or lots > MAX_LOTS):
        return _stamp_ask_key(
            PlanOut(
                reply=ask_text(lang, "lot_range"),
                ask=ask_text(lang, "lot_range"),
                confirm=False,
                lang=lang,
            ),
            lang,
        )

    followup = _chart_followup(ui_state.get("last_query"), user_text, entities)
    if followup is not None:
        # A redraw of the chart above is drawn, even when worded "show the average instead". Nothing in it is
        # an answer to the auction wizard ("now for classics" names a kind, not a lot list).
        entities["intent"] = "chart_followup"
        for k in ("section", "change", "revise", "revise_followup", "n_lots", "kind_mix"):
            entities[k] = None
        rule_actions, policy_show = [followup], [{"name": "__drawn__"}]
    else:
        rule_actions = _force_named_tab(_entities_to_actions(entities, ui_state), entities, user_text)
        rule_actions, policy_show = _draw_policy(rule_actions, user_text, tab_now)
    trace["drawn"] = bool(policy_show)
    trace["policy_show"] = [a for a in policy_show if a.get("name") != "__drawn__"]
    if entities.get("compare_ask"):
        key, vars_ = entities["compare_ask"]
        q = _ask_fmt(lang, key, vars_)
        return _stamp_ask_key(
            PlanOut(reply=q, ask=q if key != "compare_unknown_auction" else None, confirm=False, lang=lang),
            lang,
        )
    if entities.get("prefs_ask"):
        q = ask_text(lang, str(entities["prefs_ask"]))
        return _stamp_ask_key(
            PlanOut(reply=q, ask=q if entities["prefs_ask"] == "prefs_what" else None, confirm=False, lang=lang),
            lang,
        )
    strategy_flow = filling_strategy(entities, ui_state)
    # "yes" on a complete strategy is a build. The model never decides the page.
    ready_confirm = bool(entities.get("yes")) and bool(strategy) and not missing
    covered = ready_confirm or rules_cover_turn(entities, rule_actions, strategy_flow)
    trace.update(covered=covered, rule_actions=rule_actions, strategy_flow=strategy_flow)
    if entities.get("smalltalk"):
        skip_llm = False
    else:
        kb_topic = None
        if not covered:
            _log_uncovered(user_text, last_assistant, tab_now, lang)
            kb_topic = knowledge.best(user_text, tab=tab_now)
            trace["kb_topic"] = kb_topic
        # The rules answer what they understood. The model only takes what they could not read,
        # and only when a curated answer does not already fit.
        skip_llm = covered or kb_topic is not None or not getattr(llm, "handles_uncovered", False)
    messages: list[dict[str, str]] = []
    schema: dict[str, Any] | None = None

    raw_plan: dict[str, Any] | None = None
    if skip_llm:
        raw_plan = {
            "reply": "",
            "actions": list(rule_actions),
            "ask": None,
            "confirm": False,
            "lang": lang,
        }
    else:
        schema = plan_json_schema()
        if getattr(llm, "prompt_style", "full") == "compact":
            sys = compact_prompt(ui_state, entities, lang, missing, filling_strategy=strategy_flow)
        else:
            sys = system_prompt(ui_state, entities, lang, missing, filling_strategy=strategy_flow)
        messages = [{"role": "system", "content": sys}]
        for m in req.messages[-12:]:
            role = m.get("role")
            if role in ("user", "assistant") and m.get("content"):
                messages.append({"role": role, "content": str(m.get("content"))})
        if req.last_results and not entities.get("smalltalk"):
            messages.append({"role": "user", "content": "Last action results (facts): " + str(req.last_results)[:2000]})

        parse_error = None
        _emit("model")
        for attempt in range(2):
            try:
                raw_plan = llm.plan(messages, schema)
            except OllamaError:
                trace["offline"] = True  # degrade to the rules and the knowledge base, never a 503
                raw_plan = None
                break
            except Exception as exc:
                parse_error = str(exc)
                raw_plan = None
            if raw_plan is not None and not isinstance(raw_plan.get("actions"), list) and "actions" in raw_plan:
                parse_error = "actions must be a list"
                raw_plan = None
            if raw_plan is not None:
                break
            messages.append(
                {
                    "role": "user",
                    "content": f"Your last output was invalid ({parse_error}). Return JSON matching the schema only.",
                }
            )
        if raw_plan is None:
            trace["model_failed"] = True
            plan = _fallback_plan(lang, missing, entities, tab=tab_now, strategy_flow=strategy_flow)
            plan.actions = [action_from_dict(a) for a in rule_actions] if rule_actions else []
            return _finalize(
                plan, lang, ui_state, entities, user_text, [], missing, strategy_flow, last_ask=entities.get("last_ask")
            )

    if not skip_llm and getattr(llm, "handles_uncovered", False):
        trace["used_model"] = True
        trace["model_topic"] = raw_plan.get("topic")
    model_actions, _errs = validate_actions(raw_plan.get("actions"))
    # On a turn the rules could not read, the model's page actions stand ("stuff nobody bought" opens
    # Unsold). Auction strategy is different: the model may fill a value only when the rules saw a
    # wizard signal in the text. It must never start or advance the wizard from nothing
    # ("the boss signed off" is not "all kinds"; "write me a poem" is not "skip patterns").
    model_owns_turn = bool(trace.get("used_model")) and not trace.get("covered", True)
    if model_owns_turn:
        if not any(entities.get(k) for k in STRATEGY_KEYS):
            kept = [a for a in model_actions if not str(a.get("name") or "").startswith("strategy.")]
            if len(kept) < len(model_actions):
                # Its reply described the wizard step we refused ("The list is built."): drop it too.
                raw_plan["reply"] = ""
                raw_plan["ask"] = None
            model_actions = kept
        # "Open the page you are on" is a no-op that would also replace the model's reply with "Here you go".
        model_actions = [a for a in model_actions if not (a.get("name") == "navigate" and a.get("tab") == tab_now)]
    merged = prune_strategy_actions(merge_actions(rule_actions, model_actions), ui_state)
    if entities.get("kind") is None:
        merged = [a for a in merged if a.get("name") != "strategy.set_kind"]
    if entities.get("smalltalk"):
        merged = []
    elif not strategy_flow and not model_owns_turn:
        keep = {a.get("name") for a in rule_actions} | {"set_language", "set_theme"} | set(SERVER_NAMES)
        if entities.get("tab") or any(a.get("name") == "navigate" for a in rule_actions):
            keep.add("navigate")  # only move the user when they named a screen
        if not entities.get("smalltalk"):
            dest = entities.get("tab") or tab_now
            intent_now = entities.get("intent")
            if dest == "market" or intent_now == "market_filter":
                keep.add("market.filter")
            if dest == "book" or intent_now == "search_sold":
                keep.add("sold.search")
            if dest == "available" or intent_now in ("search_unsold", "count_unsold"):
                keep.add("unsold.search")
            if dest == "value" or intent_now == "estimate":
                keep.add("estimate.value")
            if dest == "compare" or intent_now == "compare":
                keep.add("compare.show")
            if intent_now in PREFS_INTENTS:
                keep.update({"prefs.save", "prefs.apply", "prefs.clear"})
        merged = [a for a in merged if a.get("name") in keep]

    tool_results: list[dict[str, Any]] = []
    client_actions: list[dict[str, Any]] = []
    rounds = 0
    pending = list(merged)
    while pending and rounds < 3:
        rounds += 1
        next_pending: list[dict[str, Any]] = []
        for a in pending:
            name = a.get("name")
            if name in SERVER_NAMES:
                _emit("data", str(name))
                result = run_data_tool(name, a)
                tool_results.append(result)
            elif name in CLIENT_NAMES:
                client_actions.append(a)
            else:
                continue
        # One round only. The reply for data tools is written from their numbers below, never by a
        # second model call: faster, and a number can only come from the tool.
        break

    reply = str(raw_plan.get("reply") or "")
    ask = raw_plan.get("ask")
    if tool_results and (skip_llm or not reply or trace.get("used_model")):
        tool_reply = _reply_from_tools(lang, tool_results, entities.get("intent"))
        if tool_reply:
            reply = tool_reply
            ask = None
            entities["trusted_reply"] = True  # built from tool numbers, so grounding must not reject it
    confirm = False
    wizard_questions = {
        ask_text(lang, k)
        for k in (
            "kind",
            "n_lots",
            "prefer",
            "auction_date",
            "target_aed",
            "kind_mix",
            "mix_private",
            "mix_classic",
            "mix_motorcycle",
        )
    }
    if not strategy_flow:
        if ask in wizard_questions:
            ask = None
        if reply in wizard_questions:
            reply = ""

    user_confirmed = bool(entities.get("yes"))
    stripped: list[dict[str, Any]] = []
    pending_confirm = False
    for a in client_actions:
        if a.get("name") in CONFIRM_NAMES:
            if user_confirmed or (a.get("name") == "strategy.export_list" and _says_export(user_text)) or (
                a.get("name") == "strategy.build_list" and _says_build(user_text)
            ):
                stripped.append(a)
            else:
                pending_confirm = True
        else:
            stripped.append(a)
    if trace.get("drawn"):
        client_actions = [a for a in stripped if a.get("name") != "navigate"]  # drawn in the chat; the page stays
    else:
        client_actions = _force_named_tab(stripped, entities, user_text)

    sim = simulate(ui_state, client_actions)
    missing_after = missing_fields(sim.get("strategy") if isinstance(sim.get("strategy"), dict) else {})
    if strategy_flow and not missing_after and not user_confirmed:
        has_strategy = any(str(a.get("name")).startswith("strategy.set_") for a in client_actions)
        if has_strategy or pending_confirm:
            confirm = True

    if user_confirmed and not missing_after:
        if not any(a.get("name") == "strategy.build_list" for a in client_actions):
            strat_now = strategy or {}
            # Build when there is no list yet, when the list on screen no longer matches the
            # form (user changed something after building), or when they explicitly say "build".
            if not strat_now.get("built") or strat_now.get("stale") or _says_build(user_text):
                client_actions.append({"name": "strategy.build_list"})
                confirm = False
    elif _says_build(user_text) and not missing_after:
        if not any(a.get("name") == "strategy.build_list" for a in client_actions):
            client_actions.append({"name": "strategy.build_list"})
            confirm = False

    if entities.get("proceed") and "prefer" in missing_after:
        if not any(a.get("name") == "strategy.set_patterns" for a in client_actions):
            client_actions.append({"name": "strategy.set_patterns", "patterns": ["any"]})
            sim = simulate(ui_state, client_actions)
            missing_after = missing_fields(sim.get("strategy") if isinstance(sim.get("strategy"), dict) else {})

    typed: list[Action] = []
    for a in client_actions:
        try:
            typed.append(action_from_dict(a))
        except (ValidationError, ValueError):
            continue

    if strategy_flow and not ask and missing_after and not confirm:
        key = missing_after[0]
        if key == "n_lots" and strategy.get("lots_committed") and isinstance(strategy.get("n_lots"), int):
            key = "change_lots"
        ask = ask_text(lang, key)
        if not reply:
            if entities.get("patterns") == ["any"]:
                reply = _connect_skip_prefer(lang, ask)
            else:
                reply = ask

    # Never parrot the last question. If we filled something, ask the next field.
    last = (last_assistant or "").strip()
    if last and str(reply or "").strip() == last:
        if missing_after:
            nxt = ask_text(lang, missing_after[0])
            if nxt != last:
                reply = _connect_skip_prefer(lang, nxt) if entities.get("patterns") == ["any"] else nxt
                ask = nxt
            elif client_actions:
                reply = ack_text(lang, "strategy")
                ask = nxt
        else:
            reply = ack_text(lang, "strategy")
            ask = None

    wrote_vals = any(str(a.get("name") or "").startswith("strategy.set_") for a in client_actions)
    revise = entities.get("revise")
    if revise and not wrote_vals:
        confirm = False
        ask_key = {
            "kind": "kind",
            "n_lots": "change_lots",
            "kind_mix": "mix_private",
            "prefer": "prefer",
            "target_aed": "change_price",
            "auction_date": "auction_date",
        }.get(revise, "kind")
        ask = ask_text(lang, ask_key)
        reply = ask

    date_revise_asks = sale_date_asks
    price_revise_asks = sale_price_asks
    if last in date_revise_asks and not entities.get("amount_aed"):
        confirm = False
        q = ask_text(lang, "change_price")
        ask = q
        reply = q
    elif last in price_revise_asks and not entities.get("amount_aed") and not missing_after:
        confirm = True
        reply = ack_text(lang, "confirm_again")
        ask = None
    elif keeping and not entities.get("date") and last in date_only_asks and not missing_after:
        confirm = True
        reply = ack_text(lang, "confirm_again")
        ask = None
    elif keeping and not entities.get("patterns") and last in prefer_asks and not missing_after:
        confirm = True
        reply = ack_text(lang, "confirm_again")
        ask = None

    dest_nav = next((a.get("tab") for a in client_actions if a.get("name") == "navigate"), None)
    if dest_nav and dest_nav != "pattern":
        confirm = False
        dead = {ack_text(lang, "done"), ack_text(lang, "strategy"), "ماشي.", "ماشي", "تم.", "تم"}
        if dest_nav == "own" or not reply or str(reply).strip() in dead or reply in wizard_questions:
            reply = _nav_reply(lang, dest_nav, user_text)
        ask = None

    show_raw: list[dict[str, Any]] = list(trace.get("policy_show") or [])
    if not show_raw:
        for a in merged:
            if a.get("name") in SERVER_NAMES:
                result = next((tr.get("result") for tr in tool_results if tr.get("name") == a.get("name") and tr.get("ok")), None)
                show_raw = _show_for(a, result)
                if show_raw:
                    break
    plan = PlanOut(
        reply=reply or (ask or ""),
        actions=typed,
        ask=ask,
        confirm=confirm,
        lang=lang,  # type: ignore[arg-type]
        tool_results=tool_results or None,
        show=_typed(show_raw) or None,
    )
    return _finalize(
        plan,
        lang,
        ui_state,
        entities,
        user_text,
        tool_results,
        missing_after,
        strategy_flow,
        last_ask=entities.get("last_ask"),
    )


_EMIT: contextvars.ContextVar[Any] = contextvars.ContextVar("plate_ai_emit", default=None)


def _emit(stage: str, detail: str = "") -> None:
    """Progress for the streaming endpoint ("reading", "checking the sales book", ...). Never raises."""
    cb = _EMIT.get()
    if cb is None:
        return
    try:
        cb({"type": "stage", "stage": stage, "detail": detail})
    except Exception:
        return


# Explanation questions ("how is X calculated", "what does confidence mean", "ليش ما في سعر").
# "how many" / "how much" / "show me" are data or page requests and never match.
_EXPLAIN = re.compile(
    r"^\s*(why|explain|define|describe|tell me about|what happens|whats? (a|an|the)\b|what'?s (a|an|the)\b|"
    r"what (is|are|does|do) (a|an|the|this|that|these|my|your|it|they|you|i)\b|what (is|are) [a-z]+\?|"
    r"how (is|are|does|do you|do they|do we|was|were) (?!many|much)|how accurate|how reliable|"
    r"who (approves|decides|votes|can|is|does|signs)|difference between|meaning of|"
    r"what (kinds?|types?|sorts?) of|what [a-z ]{2,30} (are|is) there|which (patterns|categories|roles|pages|tabs) (are|is) there)|"
    r"\b(explain|what does .{1,40} mean|what .{1,40} means|stand for|how .{0,30}(calculated|computed|priced|worked out|made)|"
    r"difference between|what happens (after|when|if))\b|"
    r"(كيف (يحسب|تحسب|يتم|يشتغل|تشتغل|يعمل|تعمل|انحسب)|ليش|لماذا|اشرح|وضح|يعني (ايش|وش|شو)|"
    r"(ايش|وش|شو|شنو) (يعني|معن[ىي]|الفرق|هو|هي|هذا|هذه|هاذا)|ما (هو|هي|معن[ىي]|الفرق)|مين|من يوافق|"
    r"ماذا يحدث|(وش|ايش|شو) يصير|^(ايش|وش|شو|شنو) ال[ء-ي]+\s*[?؟]?$|^ما هي ال)"
)
_DATA_KEYS = ("q", "number", "year", "month", "compare", "auction", "amount_aed", "n_lots", "date", "kind_mix", "category")
_DATA_INTENTS = DATA_QUESTION_INTENTS | {"count_unsold", "count_sold"}


def is_explain_question(text: str) -> bool:
    return bool(_EXPLAIN.search(knowledge.fold(text)))


def _mid_wizard(ui_state: dict[str, Any], tab: str) -> bool:
    strat = ui_state.get("strategy") if isinstance(ui_state.get("strategy"), dict) else {}
    return tab == "pattern" and bool(strat.get("kind")) and not strat.get("built")


def _open_chip(lang: str, tab: str) -> dict[str, Any]:
    name = _TAB_LABEL["ar" if lang == "ar" else "en"].get(tab, tab)
    return {"label": (f"افتح {name}" if lang == "ar" else f"Open {name}"), "send": (f"افتح {name}" if lang == "ar" else f"open {name}"), "open": tab}


_NAV_VERB = re.compile(
    r"\b(take me|go to|go back to|open|show me|bring up|pull up|jump to|navigate|switch to|i need to|i want to|let me see|lemme see|"
    r"where is|where's|wheres|where can i|where do i)\b|"
    r"(ودني|وديني|خذني|افتح|روح|اعرض|ابي اشوف|ابغى اشوف|ابي اجهز|ابغى اجهز|اجهز|ابي افتح|وين)"
)


def _topic_plan(plan: PlanOut, topic: knowledge.Topic, lang: str, tab: str, *, keep_nav: bool) -> PlanOut:
    card = knowledge.card(topic, lang)
    plan.reply = card["body"]
    plan.ask = None
    plan.ask_key = None
    plan.confirm = False
    plan.actions = [a for a in plan.actions if a.name == "navigate"] if keep_nav else []
    plan.cards = [card]
    chips: list[dict[str, Any]] = [{"label": f["title"], "topic": f["id"]} for f in card["follow"]][:3]
    navigating = any(getattr(a, "tab", None) == topic.tab for a in plan.actions)
    if topic.tab and topic.tab != tab and not navigating:
        chips.insert(0, _open_chip(lang, topic.tab))
    plan.suggest = chips or None
    return plan


def _examples(lang: str, tab: str) -> list[str]:
    hint = hint_text(lang, tab)
    found = re.findall(r"[\"“«]([^\"”»]{4,90})[\"”»]", hint)
    return found[:3]


def _clarify(plan: PlanOut, text: str, lang: str, tab: str) -> PlanOut:
    """Could not read it: say so briefly and offer what they most likely meant, as one-tap chips."""
    near = [t for score, t in knowledge.search(text, tab=tab, limit=2) if score >= 0.8]
    chips: list[dict[str, Any]] = [{"label": t.title["ar" if lang == "ar" else "en"], "topic": t.id} for t in near]
    chips += [{"label": ex, "send": ex} for ex in _examples(lang, tab or "market")]
    if not chips:
        chips = [{"label": ex, "send": ex} for ex in _examples(lang, "market")]
    chips.append({"label": "ماذا تستطيع أن تفعل؟" if lang == "ar" else "What can you do?", "topic": "ai_help"})
    plan.suggest = chips[:5]
    plan.source = "clarify"
    return plan


def answer_topic(topic_id: str, lang: str, tab: str = "") -> PlanOut | None:
    topic = knowledge.BY_ID.get(str(topic_id or ""))
    if not topic:
        return None
    plan = PlanOut(lang=lang)  # type: ignore[arg-type]
    plan = _topic_plan(plan, topic, lang, tab, keep_nav=False)
    plan.source = "kb"
    return plan


def _answer_layer(plan: PlanOut, trace: dict[str, Any], text: str, ui_state: dict[str, Any]) -> PlanOut:
    lang = plan.lang
    tab = str(trace.get("tab") or "")
    ents = trace.get("entities") or {}
    if trace.get("route") in ("multi", "direct"):
        plan.source = "rules"
        return plan
    if ents.get("smalltalk"):
        plan.source = "model" if trace.get("used_model") else "smalltalk"
        return plan
    model_topic = knowledge.BY_ID.get(str(trace.get("model_topic") or ""))
    if trace.get("used_model") and not trace.get("model_failed"):
        plan.source = "model"
        if model_topic:
            _topic_plan(plan, model_topic, lang, tab, keep_nav=True)
        elif not plan.actions and not plan.tool_results and not plan.confirm:
            # The model asked a question back: keep its words, add one-tap guesses under them.
            chips = _clarify(PlanOut(lang=lang), text, lang, tab).suggest  # type: ignore[arg-type]
            plan.suggest = chips
        return plan
    if not trace.get("covered", True):
        topic = trace.get("kb_topic")
        if topic and topic.id.startswith("page_") and topic.tab and _NAV_VERB.search(knowledge.fold(text)):
            # They asked to go somewhere ("take me to grants", "وين القى المنح"): open it, with the page's own
            # figures under one short line, the same as "go to the ownership dashboard".
            _topic_plan(plan, topic, lang, tab, keep_nav=False)
            card = _page_card(topic.tab)
            if topic.tab != tab:
                plan.actions = [action_from_dict({"name": "navigate", "tab": topic.tab})]
                plan.suggest = [c for c in (plan.suggest or []) if not c.get("open")] or None
                if card:
                    plan.reply = _nav_reply(lang, topic.tab, text)
                    plan.cards = [card]
            elif card:
                plan.cards = [{**card, "asked": True}]
            plan.source = "kb"
            return plan
        failed = bool(trace.get("model_failed"))
        if failed and not plan.actions and not plan.confirm:
            # The model was down or returned nothing usable: say what this page can do, not "offline".
            plan.reply = hint_text(lang, tab or "market")
            plan.ask = None
            plan.ask_key = None
        # The rules may still have done part of it ("go ahead and build" asks to confirm): keep that.
        acted = bool(plan.actions) or plan.confirm or (bool(plan.ask) and not failed)
        topic = trace.get("kb_topic")
        if topic and (not acted or is_explain_question(text) or looks_like_question(text)):
            _topic_plan(plan, topic, lang, tab, keep_nav=True)
            plan.source = "kb"
            return plan
        if not acted:
            return _clarify(plan, text, lang, tab)
    # Covered by the rules, but it is really a "how / why / what is" question about the desk.
    if (
        is_explain_question(text)
        and not plan.tool_results
        and ents.get("intent") not in _DATA_INTENTS
        and not any(ents.get(k) for k in _DATA_KEYS)
        and not _mid_wizard(ui_state, tab)
        and not plan.confirm
    ):
        # a plain "what does X mean" is a guide question even on a weaker word match
        topic = knowledge.best(text, tab=tab, floor=1.4 if is_definition_question(text) else 2.0)
        own_page = parse_own_topic(text) and any(getattr(a, "tab", None) == "own" for a in plan.actions)
        if own_page and not (topic and topic.id.startswith("own_") and topic.id != "own_formula"):
            topic = None  # "how does ownership work" / the formula keep the page's own explanation
        if topic:
            _topic_plan(plan, topic, lang, tab, keep_nav=True)
            plan.source = "kb"
            return plan
    plan.source = "rules"
    return plan


def chat(req: ChatIn, llm: LLM | None = None, on_event: Any = None) -> PlanOut:
    """One Plate AI turn: repair typos, let the rules act, answer questions from the knowledge base,
    hand unreadable turns to the local model (when one is configured), else offer clear choices."""
    t0 = time.perf_counter()
    token = _EMIT.set(on_event)
    try:
        llm = llm or _default_llm()
        lang = "ar" if req.lang == "ar" else "en"
        topic_id = getattr(req, "topic", None)
        if topic_id:
            direct = answer_topic(str(topic_id), lang, str((req.ui_state or {}).get("tab") or ""))
            if direct is not None:
                direct.ms = int((time.perf_counter() - t0) * 1000)
                return direct
        _emit("read")
        text = _user_text(req.messages)
        fixed, fixes = fuzzy.correct(text)
        if fixes:
            _emit("fix", ", ".join(f"{a}→{b}" for a, b in fixes))
            msgs = [dict(m) for m in req.messages]
            for m in reversed(msgs):
                if m.get("role") == "user":
                    m["content"] = fixed
                    break
            req = req.model_copy(update={"messages": msgs})
        trace: dict[str, Any] = {}
        plan = _chat_core(req, llm, trace)
        plan = _answer_layer(plan, trace, fixed if fixes else text, req.ui_state or {})
        _add_page_card(plan, req.ui_state or {})
        if fixes:
            plan.read_as = fixed
        plan.ms = int((time.perf_counter() - t0) * 1000)
        _emit("done", plan.source or "")
        return plan
    finally:
        _EMIT.reset(token)


def _add_page_card(plan: PlanOut, ui_state: dict[str, Any]) -> None:
    """A turn that only opens a page answers with that page's headline figures, not a bare "Here you go"."""
    if plan.tool_results or plan.cards or plan.ask or plan.confirm:
        return
    names = [a.name for a in plan.actions]
    if not names or names[0] != "navigate":
        return
    for extra in plan.actions[1:]:
        # "open past sales" also clears the page's search: still just opening the page
        fields = extra.model_dump(exclude_none=True)
        if extra.name not in ("sold.search", "unsold.search") or set(fields) - {"name", "plate_type", "sort"} or fields.get("plate_type", "all") != "all":
            return  # a real filter: the search result is the answer, not the page
    dest = getattr(plan.actions[0], "tab", None)
    if not dest or dest == str(ui_state.get("tab") or ""):
        return
    card = _page_card(str(dest))
    if card:
        plan.cards = [card]


def json_dumps(obj: Any) -> str:
    import json

    return json.dumps(obj, ensure_ascii=False, default=str)


def _stamp_ask_key(plan: PlanOut, lang: str) -> PlanOut:
    if plan.confirm:
        plan.ask_key = "confirm_build"
    else:
        plan.ask_key = ask_key_of(plan.ask, lang)
        if not plan.ask_key and plan.ask:
            plan.ask_key = ask_key_of(plan.reply, lang)
    plan.lang = lang  # type: ignore[assignment]
    return plan


def _finalize(
    plan: PlanOut,
    lang: str,
    ui_state: dict[str, Any],
    entities: dict[str, Any],
    user_text: str,
    tool_results: list[dict[str, Any]],
    missing: list[str],
    strategy_flow: bool = False,
    last_ask: str | None = None,
) -> PlanOut:
    allowed = allowed_numbers(user_text, ui_state, entities, tool_results)
    if plan.reply and not entities.get("trusted_reply") and not grounding_ok(plan.reply, allowed):
        key = missing[0] if (strategy_flow and missing) else "offline_ask"
        plan.reply = ask_text(lang, key)
        plan.ask = plan.ask or plan.reply
    raw_reply = str(plan.reply or "").strip()
    plan.reply = _gloss_reply(lang, _human(plan.reply))
    if not plan.reply and raw_reply:
        plan.reply = _gloss_reply(lang, raw_reply)
    if plan.ask:
        plan.ask = _gloss_reply(lang, _human(plan.ask))
    if entities.get("smalltalk"):
        plan.ask = None
        plan.confirm = False
        if plan.reply in wizard_asks(lang):
            plan.reply = raw_reply if raw_reply not in wizard_asks(lang) else ""
    dest = next((getattr(a, "tab", None) for a in plan.actions if a.name == "navigate"), None)
    if dest == "own" or (dest and dest != "pattern" and (not plan.reply or _is_dead_ack(plan.reply, lang))):
        if dest:
            plan.reply = _nav_reply(lang, dest, user_text)
    if not plan.reply:
        if entities.get("smalltalk"):
            plan.reply = raw_reply
        else:
            plan.reply = plan.ask or _ack(lang, plan.actions, str(ui_state.get("tab") or ""))
    _ban_dead_ack(plan, lang, ui_state, entities, missing, last_ask, user_text)
    return _stamp_ask_key(plan, lang)


def _is_dead_ack(reply: str, lang: str) -> bool:
    s = (reply or "").strip()
    if not s:
        return False
    if s in _DEAD_ACK:
        return True
    return s in {ack_text(lang, "done"), ack_text(lang, "strategy")}


def _ban_dead_ack(
    plan: PlanOut,
    lang: str,
    ui_state: dict[str, Any],
    entities: dict[str, Any],
    missing: list[str],
    last_ask: str | None,
    user_text: str = "",
) -> None:
    """Never leave a lone ماشي/تم with nothing for the page to do."""
    if entities.get("smalltalk"):
        return
    dest = next((getattr(a, "tab", None) for a in plan.actions if a.name == "navigate"), None)
    if dest == "own" or (dest and dest != "pattern" and (not plan.reply or _is_dead_ack(plan.reply, lang))):
        if dest:
            plan.reply = _nav_reply(lang, dest, user_text)
            plan.ask = None
            return
    if plan.actions:
        return
    if plan.reply and not _is_dead_ack(plan.reply, lang):
        return
    if last_ask:
        q = ask_text(lang, str(last_ask))
        plan.reply = q
        plan.ask = q
        return
    if missing:
        q = ask_text(lang, missing[0])
        plan.reply = q
        plan.ask = q
        return
    plan.reply = hint_text(lang, str(ui_state.get("tab") or ""))
    plan.ask = None


_FILLER = (
    "let me know",
    "feel free",
    "if you need anything",
    "if you have any",
    "happy to help",
    "happy to assist",
    "hope this helps",
    "anything else",
    "as an ai",
    "as a language model",
    "شيء آخر",
    "لا تتردد",
    "أتمنى أن",
    "يمكنك أن تسألني",
)
_OPENERS = (
    "certainly",
    "sure thing",
    "sure",
    "of course",
    "absolutely",
    "great",
    "no problem",
    "understood",
)


def _human(text: str) -> str:
    """Strip assistant filler so replies read like a person, whatever the model returns."""
    s = str(text or "").strip()
    if not s:
        return ""
    parts = re.split(r"(?<=[.!?؟])\s+", s)
    kept = []
    for p in parts:
        low = p.strip().lower()
        if not low:
            continue
        if any(f in low for f in _FILLER):
            continue
        kept.append(p.strip())
    out = " ".join(kept) if kept else ""
    leftover = out
    for opener in _OPENERS:
        leftover = re.sub(rf"^{opener}[!,.\s]+", "", leftover, flags=re.IGNORECASE)
    leftover = leftover.strip()
    if leftover:
        out = leftover
    out = out.replace("!", ".").strip()
    return out[:1].upper() + out[1:] if out and out[0].isascii() else out


def _ack(lang: str, actions: list[Action], tab: str = "") -> str:
    """Every turn answers. Search turns stay empty: the client reports the real count."""
    names = [a.name for a in actions]
    if not names:
        return hint_text(lang, tab)
    # The client answers these from the real result: a count, the market view, both compare sides, a price.
    if all(n in ("unsold.search", "sold.search", "market.filter") for n in names):
        return ""
    if len(names) > 1 and all(n in _CLIENT_REPORTS or n == "navigate" for n in names) and any(n in _CLIENT_REPORTS for n in names):
        return ""
    if "strategy.build_list" in names:
        return ack_text(lang, "build")
    if "strategy.export_list" in names:
        return ack_text(lang, "export")
    if "estimate.value" in names:
        if any(getattr(a, "number", None) and getattr(a, "date", None) for a in actions):
            return ""  # client quotes today's figure and the as-of figure
        if any(getattr(a, "number", None) for a in actions):
            return ack_text(lang, "estimate")
        return hint_text(lang, "value")
    if "compare.show" in names:
        return ""  # client quotes both sides from the real result
    if "prefs.save" in names:
        return ack_text(lang, "prefs_save")
    if "prefs.apply" in names:
        return ack_text(lang, "prefs_apply")
    if "prefs.clear" in names:
        return ack_text(lang, "prefs_clear")
    if any(str(n).startswith("strategy.") for n in names):
        return ack_text(lang, "strategy")
    if "set_language" in names:
        return ack_text(lang, "language")
    if "set_theme" in names:
        return ack_text(lang, "theme")
    if names == ["navigate"]:
        dest = next((getattr(a, "tab", None) for a in actions if a.name == "navigate"), None)
        if dest == "own":
            return ack_text(lang, "own")
        return ack_text(lang, "navigate")
    return ack_text(lang, "done")


_LLM: LLM | None = None


def _default_llm() -> LLM:
    global _LLM
    if _LLM is None:
        from .llm import default_llm

        _LLM = default_llm()
    return _LLM


def set_llm(llm: LLM | None) -> None:
    global _LLM
    _LLM = llm


def preview(text: str, ui_state: dict[str, Any] | None, lang: str) -> dict[str, Any]:
    """What a turn would do, for the line under the input while the user types.

    Rules only: no model, no data tools, no logging. Fast enough to run on every pause.
    """
    ui = ui_state or {}
    lang = "ar" if lang == "ar" else "en"
    raw = str(text or "").strip()
    if len(raw) < 2:
        return {"actions": [], "topic": None, "read_as": None, "intent": None}
    fixed, fixes = fuzzy.correct(raw)
    out: dict[str, Any] = {"actions": [], "topic": None, "read_as": fixed if fixes else None, "intent": None}
    tab = str(ui.get("tab") or "")
    acts: list[dict[str, Any]] = []
    state = dict(ui)
    segments = split_turns(fixed) or [fixed]
    for seg in segments[:4]:
        try:
            ents = extract_entities(seg, state)
            follow = _chart_followup(state.get("last_query"), seg, ents) if len(segments) == 1 else None
            if follow is not None:
                seg_acts = [follow]
                out["drawn"] = True
            else:
                seg_acts = _force_named_tab(_entities_to_actions(ents, state), ents, seg)
                if len(segments) == 1:
                    seg_acts, drawn = _draw_policy(seg_acts, seg, tab)
                    if drawn:
                        out["drawn"] = True
                        seg_acts = [a for a in seg_acts if a.get("name") != "navigate"]
        except Exception:
            continue
        if ents.get("smalltalk"):
            out["intent"] = "smalltalk"
            continue
        out["intent"] = out["intent"] or ents.get("intent")
        acts.extend(seg_acts)
        state = simulate(state, [a for a in seg_acts if a.get("name") in CLIENT_NAMES])
    explain = is_explain_question(fixed)
    meaningful = [a for a in acts if a.get("name") != "navigate"]
    if explain or not meaningful:
        topic = knowledge.best(fixed, tab=tab, floor=2.0 if explain else 2.4)
        if topic and (explain or not acts):
            out["topic"] = {"id": topic.id, "title": topic.title[lang]}
            acts = [a for a in acts if a.get("name") == "navigate"]
    out["actions"] = [{k: v for k, v in a.items() if v not in (None, "", [], {})} for a in acts[:6]]
    return out


def feedback_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "assistant_feedback.jsonl"


def record_feedback(row: dict[str, Any]) -> None:
    """Thumbs up or down on a reply. Reviewed later and fed into the next fine-tune round."""
    path = feedback_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def warm() -> None:
    """Pay the one-off costs at startup, not on the first question."""
    try:
        fuzzy.targets()
        knowledge.search("warm up")
        from ..predict import load_artifacts

        load_artifacts()
        from .data_tools import market_pulse

        market_pulse()
        from ..strategy import strategy_context

        strategy_context("all")  # pattern masks over the stock: seconds once, then instant for the strategy page
        from .books_data import warm as warm_books

        warm_books()  # the ownership books and every page's headline figures
        preview("estimate 7777 private category 8", {"tab": "market"}, "en")
    except Exception:
        pass
    try:
        llm = _default_llm()
        if hasattr(llm, "warm"):
            llm.warm()
    except Exception:
        pass
