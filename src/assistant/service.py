"""Orchestrate NLU → validated actions → server data tools. Stateless per request."""

from __future__ import annotations

import copy
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter, ValidationError

from .data_tools import run_data_tool
from .llm import FakeLLM, LLM, OllamaError
from .normalize import (
    _fold,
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
from .prompt import ack_text, ask_text, ask_key_of, hint_text, system_prompt, wizard_asks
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
    "prefs_show",
    "ask_meta",
}
PREFS_INTENTS = {"prefs_save", "prefs_apply", "prefs_clear", "prefs_show"}
DATA_QUESTION_INTENTS = {"ask_typical", "ask_total", "ask_biggest_auction", "prefs_show", "ask_meta"}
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
    if entities.get("tab") in {"market", "pattern", "value", "book", "available", "compare", "own", "books", "odesk"}:
        return True
    if not rule_actions:
        return False
    if entities.get("intent") in LOOKUP_INTENTS:
        return True
    if entities.get("set_lang") in ("en", "ar"):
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
            bits.append(_CHANNEL_NAMES[lang][ch])
        if bits:
            return " · ".join(bits)
    return _localize_side_label(lang, res.get("label") or "")


def _gloss_reply(lang: str, text: str) -> str:
    """Rewrite leftover site wording so the model cannot leak old Arabic terms."""
    s = str(text or "")
    if not s or lang != "ar":
        return s
    for old, new in _GLOSS_AR:
        s = s.replace(old, new)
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
            a, b = res.get("a") or {}, res.get("b") or {}
            avg = _mean_word(lang)
            a_avg = a.get("mean") if a.get("mean") is not None else a.get("median")
            b_avg = b.get("mean") if b.get("mean") is not None else b.get("median")
            if lang == "ar":
                return (
                    f"{_side_title('ar', a)}: {_sale_count('ar', a.get('n_sales'))}، {avg} {_money_text('ar', a_avg)}. "
                    f"{_side_title('ar', b)}: {_sale_count('ar', b.get('n_sales'))}، {avg} {_money_text('ar', b_avg)}."
                )
            return (
                f"{_side_title('en', a)}: {_sale_count('en', a.get('n_sales'))}, {avg} {_money_text('en', a_avg)}. "
                f"{_side_title('en', b)}: {_sale_count('en', b.get('n_sales'))}, {avg} {_money_text('en', b_avg)}."
            )
        if name == "data.estimate" and res.get("mid") is not None:
            num = res.get("number")
            mid = _money_text(lang, res.get("mid"))
            as_of = res.get("as_of") or {}
            if as_of.get("mid") is not None:
                when = _date_text(lang, as_of.get("date"))
                if lang == "ar":
                    return f"{num}: حوالي {mid} اليوم، وحوالي {_money_text('ar', as_of.get('mid'))} بحلول {when}."
                return f"{num}: about {mid} today, around {_money_text('en', as_of.get('mid'))} by {when}."
            return f"{num}: حوالي {mid}." if lang == "ar" else f"{num}: about {mid}."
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
        if name == "data.count_unsold" and total is not None:
            if lang == "ar":
                return f"غير المباعة المطابقة: {int(total):,} لوحة."
            return f"There are {int(total):,} unsold plates available."
        if name == "data.count_sold" and total is not None:
            if lang == "ar":
                return f"المبيعات المطابقة: {_sale_count('ar', total)}."
            return f"There are {int(total):,} matching past sales."
        if name == "data.meta":
            n_sales = res.get("n_sales")
            n_unsold = res.get("n_unsold")
            if lang == "ar":
                return f"الملف: {_sale_count('ar', n_sales)}، {n_unsold} غير مباعة."
            return f"On file: {_sale_count('en', n_sales)}, {n_unsold} unsold."
    return ""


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
    },
}


_OWN_HELP = {
    "en": {
        "formula": (
            "You're on Ownership — the mulkiya workflow, not Ownership Dashboard. "
            "With Across categories off, a plate is priced only from previous sales in that category; if there are none, there is no price. "
            "Turn Across categories on to fill from other categories or the auction model. Ownership price is that times the multiplier."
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
            "أنت في الملكية — سير التملك، وليست لوحة الملكية. "
            "مع إيقاف عبر الفئات يُسعَّر السطر فقط من مبيعات هذه الفئة، وإن لم توجد فلا سعر. "
            "فعّل عبر الفئات لتعبئة السعر من فئات أخرى أو من نموذج المزاد. سعر التملك هو التقييم × المضاعف."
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

    def _search_args() -> dict[str, Any]:
        prev = shown_unsold if keep else {}
        a: dict[str, Any] = {"plate_type": plate_kind}
        if kind not in ("private", "classic", "motorcycle", "all") and prev.get("plate_type") in ("private", "classic", "motorcycle", "all"):
            a["plate_type"] = prev["plate_type"]
        d = digits if digits in (1, 2, 3, 4, 5) else prev.get("digits")
        if d in (1, 2, 3, 4, 5):
            a["digits"] = int(d)
        text_q = q or (prev.get("q") or None)
        if text_q:
            a["q"] = str(text_q)
        return a

    def _sold_args() -> dict[str, Any]:
        prev = shown_book if keep else {}
        a: dict[str, Any] = {"plate_type": plate_kind}
        if kind not in ("private", "classic", "motorcycle", "all") and prev.get("plate_type") in ("private", "classic", "motorcycle", "all"):
            a["plate_type"] = prev["plate_type"]
        d = digits if digits in (1, 2, 3, 4, 5) else prev.get("digits")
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
        pattern = entities.get("sold_pattern") or prev.get("pattern")
        if pattern in SOLD_PATTERNS:
            a["pattern"] = pattern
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
        if intent == "ask_biggest_auction":
            a = {"name": "data.auction_catalog", "plate_type": kind if kind in ("private", "classic", "motorcycle", "all") else "all"}
            if entities.get("year"):
                a["year"] = int(entities["year"])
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
                a["year"] = str(entities.get("year") or date.today().year)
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
        actions.append({"name": "data.count_sold", **_sold_args()})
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
        if isinstance(cat, int) and 1 <= cat <= 50:
            a["category_id"] = cat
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


def chat(req: ChatIn, llm: LLM | None = None) -> PlanOut:
    llm = llm or _default_llm()
    lang = "ar" if req.lang == "ar" else "en"
    ui_state = req.ui_state or {}
    user_text = _user_text(req.messages)
    multi = _multi_step(user_text, ui_state, lang)
    if multi is not None:
        return multi
    entities = extract_entities(user_text, ui_state)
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

    rule_actions = _force_named_tab(_entities_to_actions(entities, ui_state), entities, user_text)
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
    if entities.get("smalltalk"):
        skip_llm = False
    else:
        if not covered:
            _log_uncovered(user_text, last_assistant, tab_now, lang)
        skip_llm = True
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
        sys = system_prompt(ui_state, entities, lang, missing, filling_strategy=strategy_flow)
        messages = [{"role": "system", "content": sys}]
        for m in req.messages[-12:]:
            role = m.get("role")
            if role in ("user", "assistant") and m.get("content"):
                messages.append({"role": role, "content": str(m.get("content"))})
        if req.last_results and not entities.get("smalltalk"):
            messages.append({"role": "user", "content": "Last action results (facts): " + str(req.last_results)[:2000]})

        parse_error = None
        for attempt in range(2):
            try:
                raw_plan = llm.plan(messages, schema)
            except OllamaError:
                raise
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
            plan = _fallback_plan(lang, missing, entities, tab=tab_now, strategy_flow=strategy_flow)
            plan.actions = [action_from_dict(a) for a in rule_actions] if rule_actions else []
            return _finalize(
                plan, lang, ui_state, entities, user_text, [], missing, strategy_flow, last_ask=entities.get("last_ask")
            )

    model_actions, _errs = validate_actions(raw_plan.get("actions"))
    merged = prune_strategy_actions(merge_actions(rule_actions, model_actions), ui_state)
    if entities.get("kind") is None:
        merged = [a for a in merged if a.get("name") != "strategy.set_kind"]
    if entities.get("smalltalk"):
        merged = []
    elif not strategy_flow:
        keep = {a.get("name") for a in rule_actions} | {"set_language"} | set(SERVER_NAMES)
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
                result = run_data_tool(name, a)
                tool_results.append(result)
            elif name in CLIENT_NAMES:
                client_actions.append(a)
            else:
                continue
        if skip_llm:
            break
        if schema is not None and any(a.get("name") in SERVER_NAMES for a in pending) and rounds < 2:
            messages.append({"role": "assistant", "content": json_dumps({"tool_results": tool_results})})
            messages.append({"role": "user", "content": "Use only these tool_results for numbers. Return any remaining client actions."})
            try:
                follow = llm.plan(messages, schema)
            except Exception:
                break
            more, _ = validate_actions(follow.get("actions"))
            pending = [a for a in more if a.get("name") not in {x.get("name") for x in client_actions}]
            raw_plan.setdefault("reply", follow.get("reply") or raw_plan.get("reply"))
            continue
        break

    reply = str(raw_plan.get("reply") or "")
    ask = raw_plan.get("ask")
    if skip_llm and not reply:
        reply = _reply_from_tools(lang, tool_results, entities.get("intent"))
        if reply:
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

    plan = PlanOut(
        reply=reply or (ask or ""),
        actions=typed,
        ask=ask,
        confirm=confirm,
        lang=lang,  # type: ignore[arg-type]
        tool_results=tool_results or None,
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
