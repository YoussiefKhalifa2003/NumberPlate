"""System prompt for the local model. Short on purpose."""

from __future__ import annotations

import json
from typing import Any

from .registry import TOOLS

ASK = {
    "en": {
        "kind": "Which kind — private, classic, motorcycle, or all?",
        "n_lots": "How many plates on the list? 8 to 80.",
        "prefer": "Which number styles should the list lean toward? Or say you don't care.",
        "auction_date": "What date should the auction target?",
        "target_aed": "What are the target sales in dirhams?",
        "kind_mix": "How should all-kinds split between private, classic, and motorcycle?",
        "exact_only": "Search is an exact plate number. 333 finds plate 333, not plates that contain 333.",
        "lot_range": "The list can hold 8 to 80 plates.",
        "offline_ask": "Tell me what you want to do on Auction strategy, or which tab to open.",
    },
    "ar": {
        "kind": "أي نوع — خصوصي، كلاسيك، دراجة نارية، أم الكل؟",
        "n_lots": "كم لوحة في القائمة؟ من ٨ إلى ٨٠.",
        "prefer": "أي أنماط أرقام نُفضّل؟ أو قل إنك لا تمانع.",
        "auction_date": "ما تاريخ المزاد المستهدف؟",
        "target_aed": "كم المبيعات المستهدفة بالدراهم؟",
        "kind_mix": "كيف يتوزع الكل بين خصوصي وكلاسيك ودراجة نارية؟",
        "exact_only": "البحث رقم لوحة مطابق بالكامل. ٣٣٣ يجد اللوحة ٣٣٣، لا اللوحات التي تحتوي ٣٣٣.",
        "lot_range": "القائمة تتسع من ٨ إلى ٨٠ لوحة.",
        "offline_ask": "قل ماذا تريد في استراتيجية المزاد، أو أي تبويب نفتح.",
    },
}


def ask_text(lang: str, key: str) -> str:
    pack = ASK["ar" if lang == "ar" else "en"]
    return pack.get(key, pack["offline_ask"])


def catalogue() -> str:
    lines = []
    for t in TOOLS:
        lines.append(f"- {t['name']} ({t['side']}, {t['risk']}): {t['purpose']}")
    return "\n".join(lines)


def system_prompt(
    ui_state: dict[str, Any],
    entities: dict[str, Any],
    lang: str,
    missing: list[str],
    filling_strategy: bool = True,
) -> str:
    next_ask = ask_text(lang, missing[0]) if missing else ""
    lang_name = "Arabic" if lang == "ar" else "English"
    if filling_strategy:
        strategy_block = (
            "- If a strategy field is missing, set `ask` to the next needed question and do not skip ahead.\n"
            f"Missing Auction strategy fields (in order): {json.dumps(missing)}\n"
            f"Ask next, if anything is missing: {next_ask}"
        )
    else:
        strategy_block = (
            "- This turn is not filling Auction strategy. Do not ask kind, lot count, date, target, or patterns.\n"
            "- Set confirm=false. Only emit actions for this request (navigate, search, estimate, or data tools)."
        )
    return f"""You operate the NumberPlate website through typed JSON actions only.

Reply language: {lang_name}. JSON field `lang` must be "{"ar" if lang == "ar" else "en"}".

Rules:
- Output only the JSON object matching the schema. No markdown.
- Use only the listed actions. Never invent plates, prices, counts, filters, or tabs.
- Search is EXACT plate number. Never imply contains-match.
- List size is 8 to 80. Target sales 50000 to 500000000 AED.
- Kind split (strategy.set_kind_mix) only when kind is all.
- Do not call strategy.build_list or strategy.export_list unless the user clearly confirmed (yes / نعم).
- For "how many" questions call a data.* tool, do not guess a number in reply.
- Never put a number in `reply` unless it appeared in the user text, ui_state, extracted entities, or a tool result.
- If the user says they don't care about patterns, use strategy.set_patterns with ["any"].
- If unsure, emit no actions and set ask.
{strategy_block}

Actions:
{catalogue()}

Current UI state:
{json.dumps(ui_state, ensure_ascii=False, default=str)[:4000]}

Extracted from this user turn (rules, not guesses):
{json.dumps(entities, ensure_ascii=False, default=str)}
"""
