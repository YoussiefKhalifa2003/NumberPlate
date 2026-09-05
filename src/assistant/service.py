"""Orchestrate NLU → validated actions → server data tools. Stateless per request."""

from __future__ import annotations

import copy
import re
from typing import Any

from pydantic import TypeAdapter, ValidationError

from .data_tools import run_data_tool
from .llm import FakeLLM, LLM, OllamaError
from .normalize import _fold, extract_entities, is_keep, parse_mix_count
from .prompt import ack_text, ask_text, hint_text, system_prompt, wizard_asks
from .registry import CLIENT_NAMES, CONFIRM_NAMES, SERVER_NAMES
from .schema import (
    MAX_LOTS,
    MIN_LOTS,
    Action,
    ChatIn,
    PlanOut,
    action_from_dict,
    plan_json_schema,
)

_ACTION_ADAPTER = TypeAdapter(list[Action])
_NUMBER_RE = re.compile(r"\d[\d,]{2,}")
LOOKUP_INTENTS = {"count_unsold", "count_sold", "search_unsold", "search_sold", "estimate", "market_filter"}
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
    if entities.get("tab") == "value" or entities.get("intent") == "estimate":
        return False
    if entities.get("intent") in LOOKUP_INTENTS:
        return False
    if entities.get("change") or entities.get("section") or entities.get("revise") or entities.get("revise_followup"):
        return True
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
    if not rule_actions:
        return False
    if entities.get("intent") in LOOKUP_INTENTS:
        return True
    if entities.get("set_lang") in ("en", "ar"):
        return True
    if entities.get("tab") and not any(entities.get(k) for k in STRATEGY_KEYS):
        return True
    if strategy_flow and any(entities.get(k) for k in ("kind", "n_lots", "kind_mix", "patterns", "amount_aed", "date", "proceed")):
        return True
    return False


def _reply_from_tools(lang: str, tool_results: list[dict[str, Any]]) -> str:
    for tr in tool_results:
        name = tr.get("name")
        res = tr.get("result") if isinstance(tr.get("result"), dict) else {}
        total = res.get("total")
        if name == "data.count_unsold" and total is not None:
            if lang == "ar":
                return f"غير المباع: {int(total):,} لوحة."
            return f"There are {int(total):,} unsold plates available."
        if name == "data.count_sold" and total is not None:
            if lang == "ar":
                return f"البيوع المطابقة: {int(total):,}."
            return f"There are {int(total):,} matching past sales."
        if name == "data.meta":
            n_sales = res.get("n_sales")
            n_unsold = res.get("n_unsold")
            if lang == "ar":
                return f"الملف: {n_sales} بيعة، {n_unsold} غير مباع."
            return f"On file: {n_sales} sales, {n_unsold} unsold."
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
    for v in (entities.get("q"), entities.get("date"), entities.get("amount_aed"), entities.get("n_lots")):
        if v is not None:
            pool |= _numbers_in(str(v).replace("-", ""))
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
    return any(p in fold for p in ("strateg", "wizard", "استراتيج", "المزاد القادم"))


def _picked_filter(text: str) -> bool:
    fold = _fold(text)
    return any(
        p in fold
        for p in (
            "filter",
            "past sales",
            "unsold",
            "market",
            "this tab",
            "this page",
            "current",
            "فلتر",
            "تصفيه",
            "البيوع",
            "غير المباع",
            "السوق",
            "هذه الصفحه",
            "هذا التبويب",
        )
    )


def _asked_prefer(last_assistant: str) -> bool:
    return (last_assistant or "") in {ask_text("en", "prefer"), ask_text("ar", "prefer")}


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
    """A bare 0–80 after a split prompt fills that kind, not the list size."""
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
    intent = entities.get("intent")
    if intent and intent not in ("search_unsold", "search_sold", "market_filter"):
        return False
    return any(p in fold for p in _REFINE_CUES)


def _fallback_plan(
    lang: str,
    missing: list[str],
    entities: dict[str, Any],
    *,
    tab: str = "",
    strategy_flow: bool = False,
) -> PlanOut:
    if entities.get("contains"):
        return PlanOut(reply=ask_text(lang, "exact_only"), ask=ask_text(lang, "exact_only"), confirm=False, lang=lang)
    if entities.get("smalltalk"):
        q = ask_text(lang, "offline_ask")
        return PlanOut(reply=q, ask=None, confirm=False, lang=lang)
    if not strategy_flow:
        q = hint_text(lang, tab) if tab else ask_text(lang, "offline_ask")
        return PlanOut(reply=q, ask=None, confirm=False, lang=lang)
    key = missing[0] if missing else "offline_ask"
    q = ask_text(lang, key)
    return PlanOut(reply=q, ask=q, confirm=False, lang=lang)


def _entities_to_actions(entities: dict[str, Any], ui_state: dict[str, Any]) -> list[dict[str, Any]]:
    """Safe rule-based actions from extractors. LLM may add more; these are never guesses."""
    if entities.get("smalltalk"):
        return []
    actions: list[dict[str, Any]] = []
    intent = entities.get("intent")
    lookup = intent in ("count_unsold", "count_sold", "search_unsold", "search_sold", "estimate")
    if entities.get("set_lang") in ("en", "ar"):
        actions.append({"name": "set_language", "lang": entities["set_lang"]})
    kind = entities.get("kind")
    q = entities.get("q")
    tab = entities.get("tab")
    digits = entities.get("digits")
    auction = entities.get("auction")
    mix = entities.get("kind_mix") if isinstance(entities.get("kind_mix"), dict) else None
    plate_kind = kind if kind in ("private", "classic", "motorcycle") else "private"

    # New filters stack on what the user already has on screen, unless they ask to clear.
    keep = not entities.get("reset")
    shown_unsold = ui_state.get("unsold") if isinstance(ui_state.get("unsold"), dict) else {}
    shown_book = ui_state.get("book") if isinstance(ui_state.get("book"), dict) else {}

    def _search_args() -> dict[str, Any]:
        prev = shown_unsold if keep else {}
        a: dict[str, Any] = {"plate_type": plate_kind}
        if kind not in ("private", "classic", "motorcycle") and prev.get("plate_type") in ("private", "classic", "motorcycle"):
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
        if kind not in ("private", "classic", "motorcycle") and prev.get("plate_type") in ("private", "classic", "motorcycle"):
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
        if pattern in ("repdigit", "palindrome", "round", "paired"):
            a["pattern"] = pattern
        sort = entities.get("sort") or prev.get("sort")
        if not keep:
            sort = entities.get("sort") or "date"
        if sort in ("date", "price"):
            a["sort"] = sort
        return a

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
        if pattern in ("repdigit", "palindrome", "round", "paired"):
            a["pattern"] = pattern
        if len(a) > 1:
            actions.append(a)
            return actions
        # Named Market, or we are elsewhere: open the tab. Already there with
        # nothing extracted: leave it for the model instead of a no-op navigate.
        here = str(ui_state.get("tab") or "")
        if entities.get("tab") == "market" or here != "market":
            actions.append({"name": "navigate", "tab": "market"})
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
        actions.append(a)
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


def _ask_set(*keys: str) -> set[str]:
    out: set[str] = set()
    for key in keys:
        out.add(ask_text("en", key))
        out.add(ask_text("ar", key))
    return out


def chat(req: ChatIn, llm: LLM | None = None) -> PlanOut:
    llm = llm or _default_llm()
    lang = "ar" if req.lang == "ar" else "en"
    ui_state = req.ui_state or {}
    user_text = _user_text(req.messages)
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
            return PlanOut(
                reply=ask_text(lang, "lot_range"),
                ask=ask_text(lang, "lot_range"),
                confirm=False,
                lang=lang,
            )

    # "yes" answers whatever was last asked. It must not wake the wizard on its own.
    kept_yes = bool(entities.get("yes"))
    if entities.get("yes") and not _awaiting_yes(ui_state, strategy, last_assistant, lang):
        entities["yes"] = False

    # "No" to "any patterns you want to favour?" means no preference, not a loop.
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
        return PlanOut(reply=ack_text(lang, "confirm_again"), confirm=True, lang=lang)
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
        return PlanOut(reply=q, ask=q, confirm=False, lang=lang)
    if section and not _new_vals() and (
        last_assistant in change_asks or entities.get("change") or not missing_fields(strategy)
    ):
        entities["revise"] = section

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
            return PlanOut(reply=q, ask=q, confirm=False, lang=lang)  # type: ignore[arg-type]
        entities["intent"] = _tab_intent(tab_now)

    if entities.get("contains") and not entities.get("q"):
        return _fallback_plan(lang, missing, entities)
    if entities.get("contains"):
        # they named a number but asked for contains: refuse, do not search-as-contains
        return PlanOut(
            reply=ask_text(lang, "exact_only"),
            ask=ask_text(lang, "exact_only"),
            confirm=False,
            lang=lang,
        )

    lots = entities.get("n_lots")
    if isinstance(lots, int) and (lots < MIN_LOTS or lots > MAX_LOTS):
        return PlanOut(
            reply=ask_text(lang, "lot_range"),
            ask=ask_text(lang, "lot_range"),
            confirm=False,
            lang=lang,
        )

    rule_actions = _entities_to_actions(entities, ui_state)
    strategy_flow = filling_strategy(entities, ui_state)
    # "yes" on a complete strategy is a build. No need to wake the model for it.
    ready_confirm = bool(entities.get("yes")) and bool(strategy) and not missing
    skip_llm = ready_confirm or rules_cover_turn(entities, rule_actions, strategy_flow)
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
            return _finalize(plan, lang, ui_state, entities, user_text, [], missing, strategy_flow)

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
        reply = _reply_from_tools(lang, tool_results)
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
            if user_confirmed:
                stripped.append(a)
            else:
                pending_confirm = True
        else:
            stripped.append(a)
    client_actions = stripped

    sim = simulate(ui_state, client_actions)
    missing_after = missing_fields(sim.get("strategy") if isinstance(sim.get("strategy"), dict) else {})
    if strategy_flow and not missing_after and not user_confirmed:
        has_strategy = any(str(a.get("name")).startswith("strategy.set_") for a in client_actions)
        if has_strategy or pending_confirm:
            confirm = True

    if user_confirmed and not missing_after:
        if not any(a.get("name") == "strategy.build_list" for a in client_actions):
            if not (strategy or {}).get("built"):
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
            reply = ask

    # Never parrot the last question. If we filled something, ask the next field.
    last = (last_assistant or "").strip()
    if last and str(reply or "").strip() == last:
        if missing_after:
            nxt = ask_text(lang, missing_after[0])
            if nxt != last:
                reply = nxt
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
            "target_aed": "change_date",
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

    plan = PlanOut(
        reply=reply or (ask or ""),
        actions=typed,
        ask=ask,
        confirm=confirm,
        lang=lang,  # type: ignore[arg-type]
        tool_results=tool_results or None,
    )
    return _finalize(plan, lang, ui_state, entities, user_text, tool_results, missing_after, strategy_flow)


def json_dumps(obj: Any) -> str:
    import json

    return json.dumps(obj, ensure_ascii=False, default=str)


def _finalize(
    plan: PlanOut,
    lang: str,
    ui_state: dict[str, Any],
    entities: dict[str, Any],
    user_text: str,
    tool_results: list[dict[str, Any]],
    missing: list[str],
    strategy_flow: bool = False,
) -> PlanOut:
    allowed = allowed_numbers(user_text, ui_state, entities, tool_results)
    if plan.reply and not grounding_ok(plan.reply, allowed):
        key = missing[0] if (strategy_flow and missing) else "offline_ask"
        plan.reply = ask_text(lang, key)
        plan.ask = plan.ask or plan.reply
    raw_reply = str(plan.reply or "").strip()
    plan.reply = _human(plan.reply)
    if not plan.reply and raw_reply:
        plan.reply = raw_reply
    if plan.ask:
        plan.ask = _human(plan.ask)
    if entities.get("smalltalk"):
        plan.ask = None
        plan.confirm = False
        if plan.reply in wizard_asks(lang):
            plan.reply = raw_reply if raw_reply not in wizard_asks(lang) else ""
    if not plan.reply:
        if entities.get("smalltalk"):
            plan.reply = raw_reply
        else:
            plan.reply = plan.ask or _ack(lang, plan.actions, str(ui_state.get("tab") or ""))
    plan.lang = lang  # type: ignore[assignment]
    return plan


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
    "alright",
    "بالطبع",
    "بالتأكيد",
    "حتما",
    "حسنا",
    "تمام",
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
    # The client answers these from the real result: a count, or the market view.
    if all(n in ("unsold.search", "sold.search", "market.filter") for n in names):
        return ""
    if "strategy.build_list" in names:
        return ack_text(lang, "build")
    if "strategy.export_list" in names:
        return ack_text(lang, "export")
    if "estimate.value" in names:
        if any(getattr(a, "number", None) for a in actions):
            return ack_text(lang, "estimate")
        return hint_text(lang, "value")
    if any(str(n).startswith("strategy.") for n in names):
        return ack_text(lang, "strategy")
    if "set_language" in names:
        return ack_text(lang, "language")
    if names == ["navigate"]:
        return ack_text(lang, "navigate")
    return ack_text(lang, "done")


_LLM: LLM | None = None


def _default_llm() -> LLM:
    global _LLM
    if _LLM is None:
        from .llm import OllamaClient

        _LLM = OllamaClient()
    return _LLM


def set_llm(llm: LLM | None) -> None:
    global _LLM
    _LLM = llm
