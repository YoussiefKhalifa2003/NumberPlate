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
        "prefer_skip": "All good, any distinctive is fine.",
        "auction_date": "What date are we aiming for?",
        "target_aed": "And what's the sales target in dirhams?",
        "kind_mix": "How should that split between private, classic, and motorcycle?",
        "mix_private": "How many of those should be private?",
        "mix_classic": "And how many classic?",
        "mix_motorcycle": "And how many motorcycle?",
        "exact_only": "Search is an exact plate number. 333 finds plate 333, not plates that contain 333.",
        "lot_range": "The list can hold 8 to 200 plates.",
        "offline_ask": "Tell me what you want to do on Auction strategy, or which tab to open.",
        "hint_market": "You're on Auction Dashboard. I can change the year, the month, the kind, the digit length, live or electronic, a pattern, the grouping, or switch between money and number of sales. Try \"Show live palindromes in 2025\", \"Group the chart by pattern\", or \"Count of sales for 4-digit private plates\".",
        "hint_book": "You're on Past sales. I can filter by plate, auction number, year, live or electronic, pattern, and sort by newest or highest price. Try \"Show plate 7777 sorted by highest price\" or \"Only electronic palindromes in 2025\".",
        "hint_available": "You're on Unsold. I can filter by kind, digit length, or an exact plate. Try \"Show unsold motorcycle 4 digit plates\" or \"Find unsold plate 8888\".",
        "hint_value": "You're on Estimate. Tell me the kind, the plate number, and the category if it's private. Try \"Estimate 7117 private category 8\" or \"What would classic 12 go for in October\".",
        "hint_pattern": "You're on Auction strategy. Tell me the kind, and if that's all kinds, how many private, classic, and motorcycle, then the date and the target. Patterns are optional. Try \"I want to sell 30 private plates\" or a full brief: \"Build a 40 plate private list with palindromes, 15 October 2026, target 25 million\".",
        "ambiguous_market": "Do you mean Auction Dashboard, or Auction strategy?",
        "ambiguous_book": "Do you want that as a Past sales filter, or in Auction strategy?",
        "ambiguous_available": "Do you want that as an Unsold filter, or in Auction strategy?",
        "change_what": "What would you like to change: kind, how many plates, pattern, date, or target sales?",
        "change_target": "Tell me the new target in dirhams, or the new auction date.",
        "change_date": "Want a different auction date, or keep the one we have?",
        "change_price": "And the target in dirhams: keep it, or set a new amount?",
        "change_lots": "How many plates: keep the current count, or a new number?",
        "hint_compare": "You're on Compare. Name two sides: two years, two auctions, or live vs electronic. Try \"Compare 2025 vs 2024 palindromes\", \"Compare live vs electronic for 5-digit plates\", or \"Compare the latest two auctions\".",
        "hint_own": "You're on Ownership. I can explain the formula, but I cannot vote or submit. Try \"How is the ownership price calculated?\", \"Explain the ownership multiplier\", or \"What happens after the committee votes?\". The chairman's accept is what approves a pack.",
        "hint_books": "You're on Transfers Dashboard. Titled stock, grants, and transfers — no prices. Try \"Take me to Transfers Dashboard\" or \"Show plates that moved more than once\".",
        "hint_odesk": "You're on Ownership Dashboard. Grants and titled stock by month. Try \"Open Ownership Dashboard\" or \"Take me to grants and titled stock\".",
        "compare_need_two": "What should I compare? Two years, two auction numbers, or live vs electronic.",
        "compare_which_year": "Auction {n} ran in more than one year ({years}). Which year?",
        "compare_unknown_auction": "I can't find auction {n} in the sales file.",
        "prefs_what": "What should I remember? Kind, digit length, patterns, category, budget, or a buy date.",
        "prefs_empty": "No saved preferences yet. Tell me what you usually want and I'll remember it.",
    },
    "ar": {
        "kind": "أي نوع نبيع: خصوصي، كلاسيك، دراجة نارية، ولا الكل؟",
        "n_lots": "كم لوحة تبي تبيع؟",
        "prefer": "تبغى أنماط معينة، ولا نتخطاها؟",
        "prefer_skip": "ماشي، نمشي على أي نمط.",
        "auction_date": "أي تاريخ نبيه للمزاد؟",
        "target_aed": "وكم نبي المبيعات المستهدفة بالدراهم؟",
        "kind_mix": "كيف يتوزع الخصوصي والكلاسيك والدراجة؟",
        "mix_private": "كم منها خصوصي؟",
        "mix_classic": "وكم كلاسيك؟",
        "mix_motorcycle": "وكم دراجة نارية؟",
        "exact_only": "البحث رقم لوحة مطابق بالكامل. ٣٣٣ يجد اللوحة ٣٣٣، لا اللوحات التي تحتوي ٣٣٣.",
        "lot_range": "القائمة تتسع من ٨ إلى ٢٠٠ لوحة.",
        "offline_ask": "قل ماذا تريد في استعداد المزاد، أو أي تبويب نفتح.",
        "hint_market": "أنت في لوحة المزاد. أستطيع تغيير السنة أو الشهر أو النوع أو عدد الخانات أو حضوري/إلكتروني أو النمط أو التجميع، أو التبديل بين المال وعدد المبيعات. جرّب «اعرض 2025» أو «الحضوري فقط» أو «اجمع حسب الفئة».",
        "hint_book": "أنت في المبيعات السابقة. أستطيع التصفية بالرقم أو المزاد أو السنة أو حضوري/إلكتروني أو النمط، والترتيب بالأحدث أو الأغلى. جرّب «المبيعات الإلكترونية في 2025».",
        "hint_available": "أنت في غير المباعة. أستطيع التصفية بالنوع أو عدد الخانات أو رقم لوحة محدد. جرّب «غير المباعة رباعية الخانات».",
        "hint_value": "أنت في التقدير. قل لي النوع ورقم اللوحة والفئة إن كانت خصوصي. جرّب «قدّر اللوحة 500 فئة 17» أو «كلاسيك 12».",
        "hint_pattern": "أنت في استعداد المزاد. قل لي النوع، وإن كان الكل، كم خصوصي وكلاسيك ودراجة، ثم التاريخ والمستهدف. الأنماط اختيارية.",
        "ambiguous_market": "تقصد لوحة المزاد أم استعداد المزاد؟",
        "ambiguous_book": "تريدها تصفية في المبيعات السابقة أم في استعداد المزاد؟",
        "ambiguous_available": "تريدها تصفية في غير المباعة أم في استعداد المزاد؟",
        "change_what": "ماذا تريد أن تعدّل: النوع، عدد اللوحات، الأنماط، التاريخ، أم المبيعات المستهدفة؟",
        "change_target": "قل لي المستهدف الجديد بالدراهم، أو تاريخ المزاد الجديد.",
        "change_date": "هل تريد تاريخ مزاد مختلف، أم نبقي التاريخ الحالي؟",
        "change_price": "والمبيعات المستهدفة بالدراهم: نبقيها، أم رقم جديد؟",
        "change_lots": "كم لوحة: نبقي العدد الحالي، أم رقم جديد؟",
        "hint_compare": "أنت في المقارنة. سمّ طرفين: سنتين، أو مزادين، أو حضوري مقابل إلكتروني. جرّب «قارن 2025 مقابل 2024 للمتناظر» أو «قارن حضوري مقابل إلكتروني لـ 5 خانات» أو «قارن آخر مزادين».",
        "hint_own": "أنت في الملكية. أشرح المعادلة ولا أصوّت ولا أقدّم الطلب. جرّب «كيف يُحسب سعر التملك؟» أو «اشرح مضاعف التملك» أو «ماذا يحدث بعد تصويت اللجنة؟». موافقة الرئيس هي التي تعتمد الحزمة.",
        "hint_books": "أنت في لوحة التنازل. المخزون المملوك والتمليك والتنازل — بلا أسعار. جرّب «خذني إلى لوحة التنازل» أو «اعرض اللوحات التي انتقلت أكثر من مرة».",
        "hint_odesk": "أنت في لوحة الملكية. التمليك والمخزون المملوك حسب الشهر، بلا أسعار. سير المقيّم واللجنة في شاشة الملكية. جرّب «افتح لوحة الملكية» أو «خذني إلى التمليك والمخزون المملوك».",
        "compare_need_two": "ماذا أقارن؟ سنتين، أو رقمي مزادين، أو حضوري مقابل إلكتروني.",
        "compare_which_year": "المزاد {n} أقيم في أكثر من سنة ({years}). أي سنة تقصد؟",
        "compare_unknown_auction": "لا أجد المزاد {n} في ملف المبيعات.",
        "prefs_what": "ماذا أحفظ لك؟ النوع، عدد الخانات، الأنماط، الفئة، الميزانية، أو تاريخ الشراء.",
        "prefs_empty": "لا توجد تفضيلات محفوظة بعد. قل لي ماذا تريد عادةً وسأحفظه.",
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
        "theme": "Done, the look is switched.",
        "done": "Done.",
        "confirm_again": "Here's the list again.",
        "compare": "Here's the comparison.",
        "prefs_save": "Saved. I'll use that as your default from now on.",
        "prefs_apply": "Applied your preferences.",
        "prefs_clear": "Forgotten. Back to the plain defaults.",
        "own": "Ownership is mulkiya. The evaluator prices titled stock. With Across categories off, a plate is priced only from previous sales in that category — if there are none, there is no price. Turn Across categories on to fill from other categories or the auction model. Ownership price is that times the multiplier. The committee votes once, then every pack goes to the Director General even if they decline. The chairman's accept is enough. A company attaches documents after approval.",
    },
    "ar": {
        "navigate": "تفضل.",
        "strategy": "ماشي.",
        "build": "القائمة جاهزة.",
        "export": "حفظت الملف.",
        "estimate": "هذا هو التقدير.",
        "language": "حوّلت اللغة.",
        "theme": "تم، غيّرت المظهر.",
        "done": "ماشي.",
        "confirm_again": "هذه هي القائمة مجدداً.",
        "compare": "هذه هي المقارنة.",
        "prefs_save": "حفظتها. سأعتمدها كإعدادك الافتراضي من الآن.",
        "prefs_apply": "طبّقت تفضيلاتك.",
        "prefs_clear": "نسيتها. رجعنا للإعدادات العادية.",
        "own": "الملكية هي التملك. يسعّر المقيّم المخزون المملوك. مع إيقاف عبر الفئات يُسعَّر السطر فقط من مبيعات هذه الفئة، وإن لم توجد فلا سعر. فعّل عبر الفئات لتعبئة السعر من فئات أخرى أو من نموذج المزاد. سعر التملك ذلك × المضاعف. تصوّت اللجنة مرة ثم تذهب الحزمة إلى المدير العام حتى لو رفضوا. موافقة الرئيس تكفي. الشركة ترفق المستندات بعد القبول.",
    },
}


def ask_text(lang: str, key: str) -> str:
    pack = ASK["ar" if lang == "ar" else "en"]
    return pack.get(key, pack["offline_ask"])


def ask_key_of(text: str | None, lang: str) -> str | None:
    """Which ASK key produced this question, if any."""
    raw = (text or "").strip()
    if not raw:
        return None
    pack = ASK["ar" if lang == "ar" else "en"]
    for key, line in pack.items():
        if line == raw:
            return key
        if "{" in line:
            prefix = line.split("{", 1)[0]
            if prefix and raw.startswith(prefix):
                return key
    return None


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
            "Screen: Auction Dashboard. Follow-ups change this chart with market.filter "
            "(year, month, kind, 1–5 digits, live/electronic, pattern, grouping, money vs sales count). "
            "Keep the other filters. A lone plate number is not an Auction Dashboard filter: say so and offer Unsold, Past sales, or Estimate. "
            "A bare kind with no filter words still belongs to Auction strategy (this is the home screen)."
        ),
        "available": (
            "Screen: Unsold. Follow-ups change this list with unsold.search (kind, digit length, pattern, category, or an exact plate). "
            "A lone number or \"try 555\" is the plate field. Search is exact match. "
            "\"How many\" counts the current filters via data.count_unsold."
        ),
        "book": (
            "Screen: Past sales. Follow-ups change this list with sold.search "
            "(plate, auction, year, live/electronic, pattern, category, sort). A lone number is the plate. "
            "\"How many\" counts matching sales via data.count_sold."
        ),
        "value": (
            "Screen: Estimate. Set kind, plate number, private category, and an optional buy date with estimate.value. "
            "A month or date here is the buy date (`date`, YYYY-MM-DD), never the auction date. "
            "Kind, category, or date alone must keep the number already on the form. "
            "The result shows today's figure and an as-of figure for the buy date, plus three signals: sold book, unsold stock, calendar."
        ),
        "pattern": (
            "Screen: Auction strategy. Fill kind → lots or the all-kinds split → optional patterns → date → target → confirm."
        ),
        "compare": (
            "Screen: Compare. Two sides, each a year, an auction (year + number), or a channel. Emit compare.show with both sides. "
            "A single new value replaces side b unless they name a side. Kind, digits, and pattern narrow both sides."
        ),
        "books": (
            "Screen: Transfers Dashboard. The three ADTR extracts, read only: titled stock, grants, and transfers. "
            "They hold no amounts, so never quote a price from them. The list shows plate and category pairs that "
            "appear twice or more in transfers. Navigate here with tab books."
        ),
        "odesk": (
            "Screen: Ownership Dashboard. Grants and titled stock by month. Navigate here with tab odesk. No prices."
        ),
        "own": (
            "Screen: Ownership (mulkiya). The evaluator opens a number pattern and prices every matching titled plate. "
            "With Across categories off, a plate is priced only from previous sales in that category. If there are none, there is no price. "
            "Turn Across categories on to fill from other categories or the auction model (same model as Estimate). "
            "Ownership price is that times the multiplier. "
            "The committee votes once, then the pack always goes to the Director General. A decline does not return it to the evaluator. "
            "The chairman's accept approves it. A company attaches documents after approval. Navigate here with tab own. Do not vote or submit requests."
        ),
    }
    extra = packs.get(tab or "")
    if not extra:
        extra = (
            "- If they named a screen, navigate there. "
            "Phrases like \"I want to sell\", \"ابي ابيع\", \"استعداد المزاد\", or \"Auction strategy\" open Auction strategy."
        )
    prefs = (
        "Saved preferences (ui_state.prefs) hold the user's usual kind, digits, patterns, category, budget, and buy date. "
        "\"Remember ...\" is prefs.save, \"use my preferences\" is prefs.apply, \"forget my preferences\" is prefs.clear. "
        "Never ask for something already in ui_state or prefs."
    )
    return f"- {extra}\n- {prefs}"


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
    if lang == "ar":
        glossary = (
            "- Site wording in Arabic (use these even if the user said an older word): "
            "استعداد المزاد (never استراتيجية المزاد, خطوات المزاد, or Auction strategy); "
            "المبيعات السابقة; غير المباعة; مبيعات (never بيوع); "
            "متوسط المبيعات for the mean sale (never وسط المبيعات, المعتاد, البيع الوسط, البيع المعتاد); "
            "درهم after the number (never AED). "
            "Counts: عملية بيع واحدة / عمليتا بيع / عمليات بيع (3–10) / عملية بيع (11+)."
        )
    else:
        glossary = (
            "- Site wording in English: Auction strategy; Past sales; Unsold; "
            "average for the mean sale (same word as the charts); do not say typical or median; "
            "AED before the number."
        )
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
- Arabic: warm Gulf-leaning MSA is fine (ماشي, تبي, يلا). Never a lone تم. After they skip patterns, ask the date in the same breath.
- Banned on task turns: "Certainly", "Sure thing", "I'd be happy to", "As an AI", "Let me know if you need anything else",
  bullet lists, emoji, headings, and recapping what the user just said.
- A brief thanks or hello may sound human. Do not hype a filter change.
{glossary}

Rules:
- Output only the JSON object matching the schema. No markdown.
- Use only the listed actions. Never invent plates, prices, counts, filters, or tabs.
- Search is EXACT plate number. Never imply contains-match.
- List size is 8 to 200. Target sales 50000 to 500000000 AED.
- Kind split (strategy.set_kind_mix) only when kind is all.
- Do not call strategy.build_list or strategy.export_list unless the user clearly confirmed (yes / نعم).
- For Auction Dashboard year/month/kind/digits/channel/pattern/grouping, emit market.filter. A year like 2024 or 2025 is `year` as a string.
- For Estimate, emit estimate.value. Include `number` when they named a plate, `plate_type` when they named a kind, `category_id` (1–50) when they named a private category, and `date` (YYYY-MM-DD) when they named when they want to buy. Number may be omitted to open the tab or set kind/category/date only.
- For Compare, emit compare.show with sides a and b. For preferences, emit prefs.save / prefs.apply / prefs.clear.
- Questions about numbers are answered from data tools, never from memory: data.count_unsold / data.count_sold (how many), data.market_summary (average price, total sold for a slice), data.auction_catalog (which auction was biggest), data.estimate (what a plate is worth, optionally by a date), data.compare_summary (two slices as numbers), data.prefs_echo (what did you save). Quote only their results.
- Several steps in one message ("... then ...", "بعدين"): emit the actions in the order the user said them.
- ui_state.visible_summary is what the user sees right now. Quote it instead of asking for it, and use it to resolve "same but ...", "the other one", "make it 5 digits".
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


_TAB_NAMES = (
    "market=Auction Dashboard, book=Past sales, available=Unsold, value=Estimate, compare=Compare, "
    "pattern=Auction strategy, odesk=Ownership Dashboard, books=Transfers Dashboard, own=Ownership (mulkiya)"
)


def _compact_ui(ui_state: dict[str, Any]) -> str:
    """Only what changes the answer: the screen, its filters, the strategy form, saved prefs."""
    keep: dict[str, Any] = {"tab": ui_state.get("tab")}
    tab = str(ui_state.get("tab") or "")
    for key in (tab, "strategy", "prefs"):
        val = ui_state.get(key)
        if isinstance(val, dict) and val:
            keep[key] = {k: v for k, v in val.items() if v not in (None, "", [], {}, "all")}
    if ui_state.get("visible_summary"):
        keep["visible_summary"] = str(ui_state.get("visible_summary"))[:300]
    if isinstance(ui_state.get("last_query"), dict):
        keep["last_chart"] = ui_state["last_query"]  # "and 2024?" refers to this
    return json.dumps(keep, ensure_ascii=False, default=str)[:1100]


def compact_prompt(
    ui_state: dict[str, Any],
    entities: dict[str, Any],
    lang: str,
    missing: list[str],
    filling_strategy: bool = False,
) -> str:
    """Short system prompt for the fine-tuned plate-ai model. Training uses this exact text."""
    from .knowledge import TOPICS

    lang_name = "Arabic (Gulf-leaning MSA)" if lang == "ar" else "English"
    actions = "; ".join(t["name"] for t in TOOLS)
    topics = "; ".join(f"{t.id}={t.title['en']}" for t in TOPICS)
    hints = {k: v for k, v in entities.items() if v not in (None, False, "", [], {})}
    wizard = ""
    if filling_strategy and missing:
        wizard = f"\nAuction strategy is being filled. Missing next: {missing[0]}. Ask only for that."
    return (
        "You are Plate AI on the NumberPlate desk (Abu Dhabi number plate auctions). "
        "You drive the site with JSON actions and answer in one or two short, warm sentences.\n"
        f"Reply in {lang_name}. Never invent plates, prices, counts, dates, or tabs; numbers come from tools.\n"
        "Search is an exact plate number. Do not build or export unless the user clearly said so.\n"
        "If they ask how, why, or what about the desk, set `topic` and keep `reply` short; the server adds the answer.\n"
        "Show or draw: 'show/open/filter/take me' changes the page (navigate, market.filter, sold.search, unsold.search, compare.show); "
        "a question about numbers ('how did', 'how much', 'which sells', 'compare', 'trend') uses data.* tools and is drawn in the chat. "
        "A follow-up like 'and 2024?' redraws last_chart with the new value.\n"
        "If the request is unclear, emit no actions and ask one short question in `ask`.\n"
        f"Tabs: {_TAB_NAMES}.\n"
        f"Actions: {actions}.\n"
        f"Topics: {topics}.\n"
        f"Screen now: {_compact_ui(ui_state)}\n"
        f"Rule hints: {json.dumps(hints, ensure_ascii=False, default=str)[:600]}"
        f"{wizard}"
    )
