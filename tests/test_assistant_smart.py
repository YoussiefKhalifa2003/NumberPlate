"""Plate AI follow-ups and direct answers: counts that take "and 2024?", a price held against an estimate, one plate's
own record, a pattern split for one calendar month, and the pulse only when the question is about now."""

import pytest

from src.assistant.schema import ChatIn
from src.assistant.service import chat


class _Rules:
    handles_uncovered = False

    def plan(self, messages, schema):  # never called: the rules read every turn here
        return {"reply": "", "actions": []}


def _chat(text, tab="market", lang="en", history=None, **ui):
    msgs = list(history or []) + [{"role": "user", "content": text}]
    return chat(ChatIn(messages=msgs, ui_state={"tab": tab, **ui}, lang=lang), _Rules())


def _tool(plan):
    return (plan.tool_results or [{}])[0]


_PAL_2025 = {"name": "data.count_sold", "args": {"plate_type": "all", "year": "2025", "pattern": "palindrome"}}


# ------------------------------------------------------------------------------------------- follow-ups after a count


@pytest.mark.parametrize(
    "text,lang,name,want",
    [
        ("and 2024?", "en", "data.count_sold", {"year": "2024", "pattern": "palindrome"}),
        ("وفي 2024؟", "ar", "data.count_sold", {"year": "2024", "pattern": "palindrome"}),
        ("only classics", "en", "data.count_sold", {"plate_type": "classic", "year": "2025", "pattern": "palindrome"}),
        ("by month", "en", "data.trend", {"by": "month", "year": 2025, "pattern": "palindrome", "metric": "n"}),
        ("top 5 of these", "en", "data.top_sales", {"n": 5, "year": 2025, "pattern": "palindrome"}),
        ("split by category", "en", "data.breakdown", {"by": "category", "year": 2025, "pattern": "palindrome", "metric": "n"}),
        ("for all plates", "en", "data.count_sold", {"year": "2025"}),
    ],
)
def test_a_count_takes_a_follow_up_on_the_same_plates(text, lang, name, want):
    p = _chat(text, lang=lang, last_query=_PAL_2025)
    tr = _tool(p)
    assert tr.get("name") == name, (text, tr)
    assert all(tr["args"].get(k) == v for k, v in want.items()), tr["args"]
    if text == "for all plates":
        assert "pattern" not in tr["args"]


def test_an_unsold_count_takes_a_new_slice_but_not_a_year():
    lq = {"name": "data.count_unsold", "args": {"plate_type": "motorcycle"}}
    p = _chat("and classic?", tab="available", last_query=lq)
    assert _tool(p)["name"] == "data.count_unsold" and _tool(p)["args"]["plate_type"] == "classic"
    assert "Classic plates" in p.reply


def test_a_new_question_after_a_count_is_a_new_question():
    p = _chat("which kind brings in the most money?", last_query=_PAL_2025)
    assert _tool(p)["name"] == "data.breakdown" and _tool(p)["args"]["by"] == "kind"


def test_a_split_names_the_plates_it_splits():
    p = _chat("split by category", last_query=_PAL_2025)
    assert p.reply.startswith("Palindrome plates in 2025 by category:")


# ------------------------------------------------------------------------------------------- a price against an estimate

# What the page sends (App.getUiState().estimate): the form, and the estimate on screen under "last".
_LAST = {"plate": "7777", "plate_type": "private", "category_id": 8, "mid": 1650000, "low": 1100000, "high": 2300000, "status": "ok"}
_EST = {"plate": "7777", "plate_type": "private", "category_id": 8, "target_date": None, "last": _LAST}


def test_a_flat_estimate_is_read_too():
    p = _chat("is 2 million ok?", tab="value", estimate=_LAST)
    assert p.cards[0]["verdict"] == "inside"


def test_the_form_alone_is_not_an_estimate():
    form = {"plate": "7777", "plate_type": "private", "category_id": 8, "target_date": None, "last": None}
    p = _chat("is 2 million ok?", tab="value", estimate=form)
    assert not p.cards and "Which plate" in p.reply  # nothing priced on screen yet: ask, never the lot-list wizard


@pytest.mark.parametrize(
    "text,lang,verdict",
    [
        ("is 500k a fair price for it?", "en", "below"),
        ("is 2 million ok?", "en", "inside"),
        ("would 3m be overpriced?", "en", "above"),
        ("is that a good price?", "en", None),
        ("هل 500 الف سعر مناسب؟", "ar", "below"),
        ("هل مليونين معقول؟", "ar", "inside"),
    ],
)
def test_a_price_is_weighed_against_the_estimate_on_screen(text, lang, verdict):
    p = _chat(text, tab="value", lang=lang, estimate=_EST)
    card = p.cards[0]
    assert card["type"] == "estimate" and card["plate"] == "7777" and card["verdict"] == verdict
    assert not p.actions
    assert ("1,100,000" in p.reply) and ("2,300,000" in p.reply)


def test_a_price_for_another_plate_prices_that_plate():
    p = _chat("is 600k fair for 8888 private category 5?", tab="market")
    card = p.cards[0]
    assert card["plate"] == "8888" and card["category_id"] == 5 and card["verdict"] in ("below", "inside", "above")
    assert [a.name for a in p.show] == ["navigate", "estimate.value"]


def test_a_price_with_no_plate_asks_which_plate():
    p = _chat("is 500k a good price?", tab="market")
    assert "Which plate" in p.reply and not p.actions and not p.cards


@pytest.mark.parametrize(
    "text,tab",
    [
        ("whats 7777 worth", "value"),
        ("and category 5?", "value"),
        ("which pattern is the most expensive?", "value"),
        ("is 500k a fair ownership price?", "own"),
        ("is 50 million a reasonable target?", "pattern"),
        ("how many sold for over 1 million in 2025?", "market"),
    ],
)
def test_the_price_check_leaves_other_questions_alone(text, tab):
    p = _chat(text, tab=tab, estimate=_EST)
    assert not any(c.get("type") == "estimate" for c in p.cards or []), (text, p.reply)


def test_estimate_follow_ups_keep_the_plate_and_drop_a_category_for_classics():
    est = {"plate": "7777", "plate_type": "private", "category_id": 8}
    a = next(x for x in _chat("وفئة 5؟", tab="value", lang="ar", estimate=est).actions if x.name == "estimate.value")
    assert a.number == "7777" and a.category_id == 5
    b = next(x for x in _chat("and as a classic?", tab="value", estimate=est).actions if x.name == "estimate.value")
    assert b.plate_type == "classic" and b.category_id is None


def test_a_good_price_question_with_nothing_on_screen_explains_how_to_judge_it():
    p = _chat("is that a good price?", tab="value")
    assert p.cards and p.cards[0].get("topic") == "estimate_fair"


# ------------------------------------------------------------------------------------------- one plate's own record


def test_a_plate_question_answers_with_its_sales_in_the_chat():
    p = _chat("when was 786 last sold?")
    tr = _tool(p)
    assert tr["name"] == "data.count_sold" and tr["args"]["q"] == "786" and not p.actions
    newest = max(tr["result"]["sample"], key=lambda r: r["sale_date"])
    assert newest["sale_date"][:4] in p.reply and f"{newest['sale_value']:,}" in p.reply
    assert [a.name for a in p.show] == ["navigate", "sold.search"]


def test_a_plate_question_about_stock_answers_from_unsold():
    p = _chat("is 8888 still unsold?", tab="available")
    tr = _tool(p)
    assert tr["name"] == "data.count_unsold" and tr["args"]["q"] == "8888"
    assert "in unsold stock" in p.reply
    q = _chat("هل انباعت 7777 قبل؟", lang="ar")
    assert _tool(q)["name"] == "data.count_sold" and "انباعت" in q.reply


def test_find_and_show_a_plate_still_open_the_page():
    assert [a.name for a in _chat("show past sales for 7777").actions] == ["navigate", "sold.search"]
    assert [a.name for a in _chat("find unsold plate 8888").actions] == ["navigate", "unsold.search"]


# ------------------------------------------------------------------------------------------- months, and now


def test_which_pattern_suits_a_month_splits_that_month():
    for text, lang, tab in (("which pattern suits the december auction?", "en", "value"), ("وش النمط المناسب لمزاد ديسمبر؟", "ar", "value")):
        p = _chat(text, tab=tab, lang=lang, estimate=_EST)
        tr = _tool(p)
        assert tr["name"] == "data.breakdown" and tr["args"]["month"] == 12 and tr["args"]["metric"] == "n", (text, tr)
        assert not p.actions  # never an estimate of the plate on screen


def test_which_month_sells_best_is_a_month_split_not_the_pulse():
    assert _tool(_chat("which month sells best?"))["args"]["by"] == "month"
    assert _tool(_chat("which pattern sells best in december?"))["args"]["month"] == 12
    assert _tool(_chat("which pattern is trending?"))["name"] == "data.market_pulse"
    assert _tool(_chat("what sells best?"))["name"] == "data.market_pulse"
    assert _tool(_chat("اي نمط ماشي الحين؟", lang="ar"))["name"] == "data.market_pulse"


# ------------------------------------------------------------------------------------------- a price band, never a plate


@pytest.mark.parametrize(
    "text,lang,want",
    [
        ("how many sold for over 1 million in 2025?", "en", {"min_price": 1000000, "year": "2025"}),
        ("how many plates went for more than 3 million?", "en", {"min_price": 3000000}),
        ("how many sales under 50,000?", "en", {"max_price": 50000}),
        ("how many classics sold between 100k and 500k?", "en", {"plate_type": "classic", "min_price": 100000, "max_price": 500000}),
        ("كم لوحة انباعت بأكثر من مليون في 2025؟", "ar", {"min_price": 1000000, "year": "2025"}),
        ("كم بيعة بين 300 ألف ومليون؟", "ar", {"min_price": 300000, "max_price": 1000000}),
    ],
)
def test_a_price_band_is_a_count_of_those_sales(text, lang, want):
    p = _chat(text, lang=lang)
    tr = _tool(p)
    assert tr.get("name") == "data.count_sold", (text, tr, p.reply)
    assert all(tr["args"].get(k) == v for k, v in want.items()), tr["args"]
    assert "q" not in tr["args"]  # "500k" / "1 million" is never a plate number
    assert not p.show  # no page filters by price: no Show on page that drops the band


def test_the_one_in_one_million_is_not_a_list_of_one_plate():
    p = _chat("how many sold over 1 million?")
    assert _tool(p)["name"] == "data.count_sold" and not p.ask
    q = _chat("and in 2024?", last_query={"name": "data.count_sold", "args": _tool(p)["args"]})
    assert _tool(q)["args"] == {"plate_type": "all", "min_price": 1000000, "year": "2024"}


def test_charts_take_the_band_too():
    assert _tool(_chat("top 5 palindromes over 1 million"))["args"]["min_price"] == 1000000
    p = _chat("palindromes over 1 million by year")
    assert _tool(p)["name"] == "data.trend" and "over AED 1 million" in p.reply


# ------------------------------------------------------------------------------------------- months

_MK = {"plate_type": "all", "year": "all", "month": None, "group_by": "digits", "metric": "aed", "years": [2023, 2024, 2025, 2026]}


def test_a_month_is_that_month_in_each_year_or_the_latest_one_on_file():
    t = _tool(_chat("how did palindromes do in december?", market=_MK))
    assert t["args"]["month"] == 12 and t["args"]["by"] == "year"
    assert [p["x"] for p in t["result"]["points"]] == ["2023", "2024", "2025"]  # never a December still to come
    a = _tool(_chat("كيف كان أداء الطردي العكسي في ديسمبر؟", lang="ar", market=_MK))
    assert a["args"]["month"] == 12 and a["args"]["by"] == "year"
    c = _chat("how many sold in december?", market=_MK)
    assert _tool(c)["args"]["month"] == 12 and _tool(c)["args"]["year"] == "2025" and "Dec 2025" in c.reply
    f = next(x for x in _chat("show december", market=_MK).actions if x.name == "market.filter")
    assert f.year == "2025" and f.month == 12


def test_a_month_count_keeps_its_month_through_follow_ups():
    lq = {"name": "data.count_sold", "args": {"plate_type": "all", "year": "2025", "month": 12}}
    assert _tool(_chat("and 2024?", last_query=lq))["args"]["month"] == 12
    t = _tool(_chat("split by year", last_query=lq))
    assert t["name"] == "data.trend" and t["args"]["month"] == 12 and t["args"]["by"] == "year"


# ------------------------------------------------------------------------------------------- a lot-list target


def test_a_target_is_held_against_the_last_auctions():
    p = _chat("is 50 million a reasonable target?", tab="pattern")
    card = p.cards[0]
    assert card["type"] == "nights" and card["target"] == 50000000 and len(card["rows"]) == 6
    assert card["reached"] == sum(1 for r in card["rows"] if r["total"] >= 50000000)
    assert f"{card['reached']} of the last 6" in p.reply or "All of the last 6" in p.reply or "None of the last 6" in p.reply
    assert _chat("could we hit 200 million?", tab="pattern").cards[0]["type"] == "nights"
    assert _chat("هل 30 مليون مستهدف معقول؟", tab="pattern", lang="ar").cards[0]["type"] == "nights"


def test_a_target_answer_still_fills_the_wizard():
    strat = {"kind": "private", "n_lots": 40, "lots_committed": True, "step": 3, "max_step": 3}
    p = _chat("50 million", tab="pattern", strategy=strat)
    assert any(a.name == "strategy.set_target" for a in p.actions) and not p.cards


def test_last_price_of_a_plate_in_arabic_is_its_record():
    p = _chat("كم آخر سعر للوحة 999؟", lang="ar")
    assert _tool(p)["name"] == "data.count_sold" and _tool(p)["args"]["q"] == "999"


@pytest.mark.parametrize(
    "text,want",
    [
        ("مليون ونص", 1_500_000),  # a million and a half, never half a million
        ("2 مليون ونص", 2_500_000),
        ("one and a half million", 1_500_000),
        ("نص مليون", 500_000),
        ("half a million", 500_000),
        ("عشرة مليون", 10_000_000),
        ("ثلاثة ملايين", 3_000_000),
        ("is a million fair?", 1_000_000),
        ("كم مليون انباع في 2025", None),
        ("build 40 plates target 25 million", 25_000_000),
    ],
)
def test_money_is_read_as_said(text, want):
    from src.assistant.normalize import parse_amount

    assert parse_amount(text) == want


def test_is_a_plate_worth_an_amount_weighs_that_amount():
    p = _chat("is 7777 worth 2 million?")
    card = p.cards[0]
    assert card["type"] == "estimate" and card["plate"] == "7777" and card["ask"] == 2_000_000 and card["verdict"]
    assert any(a.name == "estimate.value" for a in _chat("whats 7777 worth").actions)  # no amount: an estimate
