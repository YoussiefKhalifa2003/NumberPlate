"""System prompt for the local model. Short on purpose."""

from __future__ import annotations

import json
from typing import Any

from .registry import TOOLS

ASK = {
    "en": {
        "kind": "Which kind are we selling: private, classic, motorcycle, or all of them?",
        "n_lots": "How many plates do you want to sell?",
        "prefer": "Any patterns you want me to favour, or skip?",
        "auction_date": "What date are we aiming for?",
        "target_aed": "And what's the sales target in dirhams?",
        "kind_mix": "How should that split between private, classic, and motorcycle?",
        "mix_private": "How many of those should be private?",
        "mix_classic": "And how many classic?",
        "mix_motorcycle": "And how many motorcycle?",
        "exact_only": "Search is an exact plate number. 333 finds plate 333, not plates that contain 333.",
        "lot_range": "The list can hold 8 to 80 plates.",
        "offline_ask": "Tell me what you want to do on Auction strategy, or which tab to open.",
        "hint_market": "You're on Market. I can change the year, the month, the kind, the digit length, live or electronic, a pattern, the grouping, or switch between money and number of sales. Try \"show me 2025\", \"live only\", or \"group by category\".",
        "hint_book": "You're on Past sales. I can filter by plate, auction number, year, live or electronic, pattern, and sort by newest or highest price. Try \"electronic sales in 2025\".",
        "hint_available": "You're on Unsold. I can filter by kind, digit length, or an exact plate. Try \"unsold 4 digit plates\" or \"find plate 777\".",
        "hint_value": "You're on Estimate. Tell me the kind, the plate number, and the category if it's private. Try \"estimate plate 500 category 17\" or \"classic 12\".",
        "hint_pattern": "You're on Auction strategy. Tell me the kind, and if that's all kinds, how many private, classic, and motorcycle, then the date and the target. Patterns are optional.",
        "ambiguous_market": "Do you mean the Market view, or Auction strategy?",
        "ambiguous_book": "Do you want that as a Past sales filter, or in Auction strategy?",
        "ambiguous_available": "Do you want that as an Unsold filter, or in Auction strategy?",
        "change_what": "What would you like to change: kind, how many plates, pattern, date, or target sales?",
        "change_target": "Tell me the new target in dirhams, or the new auction date.",
        "change_date": "Want a different auction date, or keep the one we have?",
        "change_price": "And the target in dirhams: keep it, or set a new amount?",
        "change_lots": "How many plates: keep the current count, or a new number?",
    },
    "ar": {
        "kind": "أي نوع نبيع: خصوصي، كلاسيك، دراجة نارية، أم الكل؟",
        "n_lots": "كم لوحة تريد أن تبيع؟",
        "prefer": "هل هناك أنماط تفضّلها، أم نتخطى؟",
        "auction_date": "ما التاريخ الذي نستهدفه؟",
        "target_aed": "وكم المبيعات المستهدفة بالدراهم؟",
        "kind_mix": "كيف يتوزع الخصوصي والكلاسيك والدراجة؟",
        "mix_private": "كم منها خصوصي؟",
        "mix_classic": "وكم كلاسيك؟",
        "mix_motorcycle": "وكم دراجة نارية؟",
        "exact_only": "البحث رقم لوحة مطابق بالكامل. ٣٣٣ يجد اللوحة ٣٣٣، لا اللوحات التي تحتوي ٣٣٣.",
        "lot_range": "القائمة تتسع من ٨ إلى ٨٠ لوحة.",
        "offline_ask": "قل ماذا تريد في استراتيجية المزاد، أو أي تبويب نفتح.",
        "hint_market": "أنت في السوق. أستطيع تغيير السنة أو الشهر أو النوع أو عدد الخانات أو حضوري/إلكتروني أو النمط أو التجميع، أو التبديل بين المال وعدد البيوع. جرّب «اعرض 2025» أو «الحضوري فقط» أو «اجمع حسب الفئة».",
        "hint_book": "أنت في البيوع السابقة. أستطيع التصفية بالرقم أو المزاد أو السنة أو حضوري/إلكتروني أو النمط، والترتيب بالأحدث أو الأغلى. جرّب «البيوع الإلكترونية في 2025».",
        "hint_available": "أنت في غير المباعة. أستطيع التصفية بالنوع أو عدد الخانات أو رقم لوحة محدد. جرّب «غير المباعة رباعية الخانات».",
        "hint_value": "أنت في التقدير. قل لي النوع ورقم اللوحة والفئة إن كانت خصوصي. جرّب «قدّر اللوحة 500 فئة 17» أو «كلاسيك 12».",
        "hint_pattern": "أنت في استراتيجية المزاد. قل لي النوع، وإن كان الكل، كم خصوصي وكلاسيك ودراجة، ثم التاريخ والمستهدف. الأنماط اختيارية.",
        "ambiguous_market": "تقصد عرض السوق أم استراتيجية المزاد؟",
        "ambiguous_book": "تريدها تصفية في البيوع السابقة أم في استراتيجية المزاد؟",
        "ambiguous_available": "تريدها تصفية في غير المباعة أم في استراتيجية المزاد؟",
        "change_what": "ماذا تريد أن تعدّل: النوع، عدد اللوحات، الأنماط، التاريخ، أم المبيعات المستهدفة؟",
        "change_target": "قل لي المستهدف الجديد بالدراهم، أو تاريخ المزاد الجديد.",
        "change_date": "هل تريد تاريخ مزاد مختلف، أم نبقي التاريخ الحالي؟",
        "change_price": "والمبيعات المستهدفة بالدراهم: نبقيها، أم رقم جديد؟",
        "change_lots": "كم لوحة: نبقي العدد الحالي، أم رقم جديد؟",
    },
}


ACK = {
    "en": {
        "navigate": "Here you go.",
        "strategy": "Got it.",
        "build": "The list is built.",
        "export": "Saved the file.",
        "estimate": "Here's the estimate.",
        "language": "Switched.",
        "done": "Done.",
        "confirm_again": "Here's the list again.",
    },
    "ar": {
        "navigate": "تفضل.",
        "strategy": "تم.",
        "build": "تم تكوين القائمة.",
        "export": "تم حفظ الملف.",
        "estimate": "هذا هو التقدير.",
        "language": "تم التغيير.",
        "done": "تم.",
        "confirm_again": "هذه هي القائمة مجدداً.",
    },
}


def ask_text(lang: str, key: str) -> str:
    pack = ASK["ar" if lang == "ar" else "en"]
    return pack.get(key, pack["offline_ask"])


def ack_text(lang: str, key: str) -> str:
    pack = ACK["ar" if lang == "ar" else "en"]
    return pack.get(key, pack["done"])


def hint_text(lang: str, tab: str | None) -> str:
    """What the user can say on the screen they are looking at."""
    return ask_text(lang, f"hint_{tab or ''}")


def screen_playbook(tab: str | None) -> str:
    """Per-screen instructions so follow-ups stay on the view the user is looking at."""
    packs = {
        "market": (
            "Screen: Market. Follow-ups change this chart with market.filter "
            "(year, month, kind, 1–5 digits, live/electronic, pattern, grouping, money vs sales count). "
            "Keep the other filters. A lone plate number is not a Market filter: say so and offer Unsold, Past sales, or Estimate. "
            "A bare kind with no filter words still belongs to Auction strategy (this is the home screen)."
        ),
        "available": (
            "Screen: Unsold. Follow-ups change this list with unsold.search (kind, digit length, or an exact plate). "
            "A lone number or \"try 555\" is the plate field. Search is exact match. "
            "\"How many\" counts the current filters via data.count_unsold."
        ),
        "book": (
            "Screen: Past sales. Follow-ups change this list with sold.search "
            "(plate, auction, year, live/electronic, pattern, sort). A lone number is the plate. "
            "\"How many\" counts matching sales via data.count_sold."
        ),
        "value": (
            "Screen: Estimate. Set kind, plate number, and private category with estimate.value. "
            "Kind or category alone must keep the number already on the form."
        ),
        "pattern": (
            "Screen: Auction strategy. Fill kind → lots or the all-kinds split → optional patterns → date → target → confirm."
        ),
    }
    extra = packs.get(tab or "")
    if not extra:
        extra = (
            "If they named a screen, navigate there. Do not start Auction strategy unless they asked to sell or open that tab."
        )
    return f"- {extra}"


def wizard_asks(lang: str) -> set[str]:
    pack = ASK["ar" if lang == "ar" else "en"]
    return {
        pack[k]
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
            "- Fill Auction strategy in this order only: kind → if all kinds, how many private then classic then motorcycle (total is the sum; never ask a separate list size) → otherwise how many plates → patterns (optional; skip is fine) → date → target → confirm → build.\n"
            "- Ask for patterns once. If they skip or say they don't care, set [\"any\"] and move on. Never block the date or target on patterns.\n"
            "- Starting an auction is not a kind. Do not set private/classic/motorcycle unless the user named one.\n"
            f"Missing Auction strategy fields (in order): {json.dumps(missing)}\n"
            f"Ask next, if anything is missing: {next_ask}"
        )
    else:
        strategy_block = (
            "- This turn is not filling Auction strategy. Do not ask kind, lot count, date, target, or patterns.\n"
            "- Set confirm=false. Only emit actions if they asked you to change the page (navigate, search, estimate, or data tools)."
        )
    tab_now = str(ui_state.get("tab") or entities.get("tab") or "")
    smalltalk = bool(entities.get("smalltalk"))
    playbook = "" if smalltalk else screen_playbook(tab_now)
    chat_block = (
        "- The user is greeting or thanking you. Write a short natural reply in `reply`. Emit no actions. Leave `ask` empty.\n"
        "- Do not mention which tab they are on, and do not recap filters, targets, or last results."
        if smalltalk
        else (
            "- If they greet or thank you, answer like a person in one short line. No actions, no tab recap.\n"
            "- If they asked something you cannot do with the listed actions, say so plainly in one sentence. "
            "No fake actions. You may mention one relevant thing you can do on this screen if it helps."
        )
    )
    return f"""You are Plate AI, the copilot for the NumberPlate site. You operate it through typed JSON actions only.

Reply language: {lang_name}. JSON field `lang` must be "{"ar" if lang == "ar" else "en"}".

Voice:
- Talk like a colleague sitting next to the user: plain, warm, direct.
- Always put a real sentence in `reply`. Empty reply is not allowed.
- One or two short sentences. Never both a summary and a restatement.
- Ask one question at a time and never repeat a question already answered.
- Banned on task turns: "Certainly", "Sure thing", "I'd be happy to", "As an AI", "Let me know if you need anything else",
  bullet lists, emoji, headings, and recapping what the user just said.
- A brief thanks or hello may sound human. Do not hype a filter change.

Rules:
- Output only the JSON object matching the schema. No markdown.
- Use only the listed actions. Never invent plates, prices, counts, filters, or tabs.
- Search is EXACT plate number. Never imply contains-match.
- List size is 8 to 80. Target sales 50000 to 500000000 AED.
- Kind split (strategy.set_kind_mix) only when kind is all.
- Do not call strategy.build_list or strategy.export_list unless the user clearly confirmed (yes / نعم).
- For Market year/month/kind/digits/channel/pattern/grouping, emit market.filter. A year like 2024 or 2025 is `year` as a string.
- For Estimate, emit estimate.value. Include `number` when they named a plate, `plate_type` when they named a kind, and `category_id` (1–50) when they named a private category. Number may be omitted to open the tab or set kind/category only.
- Never put a number in `reply` unless it appeared in the user text, ui_state, extracted entities, or a tool result.
- If the user says they don't care about patterns, use strategy.set_patterns with ["any"].
- If unsure what to change on the page, emit no actions and ask one short question. Still write a reply.
{chat_block}
{strategy_block}
{playbook}

Actions:
{catalogue()}

Current UI state:
{json.dumps(({"tab": ui_state.get("tab"), "lang": ui_state.get("lang")} if smalltalk else ui_state), ensure_ascii=False, default=str)[:4000]}

Extracted from this user turn (rules, not guesses):
{json.dumps(entities, ensure_ascii=False, default=str)}
"""
