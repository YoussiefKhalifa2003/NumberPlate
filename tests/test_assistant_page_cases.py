"""Three regex-backed demo lines per screen. No LLM."""

from __future__ import annotations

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


def _plan(text: str, tab: str, extra: dict | None = None):
    ui = {"tab": tab, "strategy": dict(_EMPTY_STRAT)}
    if extra:
        ui.update(extra)
    return chat(ChatIn(messages=[{"role": "user", "content": text}], ui_state=ui, lang="en"), llm=FakeLLM([]))


def _has(plan, name: str, **want) -> bool:
    for a in plan.actions:
        if a.name != name:
            continue
        data = a.model_dump()
        if all(data.get(k) == v for k, v in want.items()):
            return True
    return False


CASES = [
    ("market", "Show live palindromes in 2025", "market.filter", {"year": "2025", "channel": "live", "pattern": "palindrome"}),
    ("market", "Group the chart by pattern", "market.filter", {"group_by": "pattern"}),
    ("market", "Count of sales for 4-digit private plates", "market.filter", {"plate_type": "private", "digits": 4, "metric": "n"}),
    ("book", "Show plate 7777 sorted by highest price", "sold.search", {"q": "7777", "sort": "price"}),
    ("book", "Past sales in auction 71", "sold.search", {"auction": "71"}),
    ("book", "Only electronic palindromes in 2025", "sold.search", {"year": "2025", "channel": "electronic", "pattern": "palindrome"}),
    ("available", "Show unsold motorcycle 4 digit plates", "unsold.search", {"plate_type": "motorcycle", "digits": 4}),
    ("available", "Find unsold plate 8888", "unsold.search", {"q": "8888"}),
    ("available", "Show unsold classic 3 digit plates", "unsold.search", {"plate_type": "classic", "digits": 3}),
    ("compare", "Compare 2025 vs 2024 palindromes", "compare.show", {"pattern": "palindrome"}),
    ("compare", "Compare live vs electronic for 5-digit plates", "compare.show", {"digits": 5}),
    ("compare", "Compare the latest two auctions", "compare.show", {}),
    ("pattern", "I want to sell 30 private plates", "strategy.set_lots", {"n": 30}),
    (
        "pattern",
        "Build a 40 plate private list with palindromes, 15 October 2026, target 25 million",
        "strategy.build_list",
        {},
    ),
    ("pattern", "Build the list", "strategy.build_list", {}),
    ("value", "Estimate 7117 private category 8", "estimate.value", {"number": "7117", "plate_type": "private", "category_id": 8}),
    ("value", "What would classic 12 go for in October", "estimate.value", {"number": "12", "plate_type": "classic"}),
    ("value", "Estimate plate 353 category 4 as of 1 October 2026", "estimate.value", {"number": "353", "category_id": 4}),
    ("own", "How is the ownership price calculated?", "navigate", {"tab": "own"}),
    ("own", "Explain the ownership multiplier", "navigate", {"tab": "own"}),
    ("own", "Open Ownership", "navigate", {"tab": "own"}),
    ("books", "Take me to Transfers Dashboard", "navigate", {"tab": "books"}),
    ("books", "Show plates that moved more than once", "navigate", {"tab": "books"}),
    ("books", "Open Transfers Dashboard", "navigate", {"tab": "books"}),
    ("odesk", "Open Ownership Dashboard", "navigate", {"tab": "odesk"}),
    ("odesk", "Take me to grants and titled stock", "navigate", {"tab": "odesk"}),
    ("odesk", "Show me the ownership dashboard", "navigate", {"tab": "odesk"}),
]


@pytest.mark.parametrize("tab,text,name,want", CASES)
def test_page_demo_lines_are_regex(tab, text, name, want):
    extra = None
    if tab == "pattern" and "sell" in text.lower():
        tab = "market"
    if tab == "value":
        extra = {"estimate": {"last": {"plate": "500", "plate_type": "private", "category_id": 17}}}
    if text == "Build the list":
        extra = {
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
    plan = _plan(text, tab, extra)
    assert _has(plan, name, **want), [a.model_dump(exclude_none=True) for a in plan.actions]


def test_committee_question_stays_on_ownership():
    plan = _plan("What happens after the committee votes?", "own")
    assert not any(a.name == "estimate.value" for a in plan.actions)
    assert "committee" in (plan.reply or "").lower() or "director" in (plan.reply or "").lower() or "mulkiya" in (plan.reply or "").lower() or "ownership" in (plan.reply or "").lower()


def test_moved_more_than_once_does_not_open_unsold():
    plan = _plan("Show plates that moved more than once", "market")
    assert _has(plan, "navigate", tab="books")
    assert not any(a.name == "unsold.search" for a in plan.actions)
