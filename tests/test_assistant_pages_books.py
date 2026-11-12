"""Plate AI on every page: page questions, page cards, the ownership books, price vs volume wording, search slices."""

from src.assistant.books_intent import books_query, page_question
from src.assistant.schema import ChatIn
from src.assistant.service import chat


class _Rules:
    handles_uncovered = False

    def plan(self, messages, schema):  # never called: these turns are all read by the rules
        return {"reply": "", "actions": []}


def _chat(text, tab="market", lang="en", **ui):
    state = {"tab": tab, **ui}
    return chat(ChatIn(messages=[{"role": "user", "content": text}], ui_state=state, lang=lang), _Rules())


def _tool(plan, name):
    return next((t for t in plan.tool_results or [] if t.get("name") == name), None)


# ------------------------------------------------------------------------------------------- page questions


def test_page_question_answers_with_the_page_and_its_figures():
    p = _chat("is this all in the auction dashboard?", tab="odesk")
    assert not p.actions  # answered, not navigated
    assert "premium auction sales only" in p.reply
    card = p.cards[0]
    assert card["type"] == "page" and card["tab"] == "market" and card["asked"]
    assert {s["k"] for s in card["stats"]} == {"sales", "money", "auctions"}


def test_this_page_means_the_page_on_screen():
    assert page_question("what's on this page", "books") == "books"
    assert page_question("what can I do here?", "value") == "value"
    assert page_question("وش في هذي الصفحة", "odesk") == "odesk"
    assert page_question("how many sales in 2025 on the auction dashboard", "market") is None
    assert page_question("take me to ownership dashboard", "market") is None


def test_opening_a_page_answers_with_its_figures():
    p = _chat("take me to ownership dashboard")
    assert [a.name for a in p.actions] == ["navigate"] and p.actions[0].tab == "odesk"
    card = p.cards[0]
    assert card["type"] == "page" and card["tab"] == "odesk"
    assert [s["k"] for s in card["stats"]] == ["titled", "grants", "in_both"]


# ------------------------------------------------------------------------------------------- ownership books


def test_books_questions_draw_from_the_books():
    p = _chat("which category has the most titled plates", tab="odesk")
    t = _tool(p, "data.books")
    assert t["args"] == {"source": "stock", "by": "category"}
    top = t["result"]["rows"][0]
    assert top["key"] == "5" and f"{top['n']:,}" in p.reply
    g = _chat("how many grants in 2026", tab="odesk")
    res = _tool(g, "data.books")["result"]
    assert res["year"] == 2026 and res["partial"] and f"{res['total']:,}" in g.reply and "so far" in g.reply


def test_transfers_by_year_flags_the_part_year():
    p = _chat("transfers by year", tab="books")
    res = _tool(p, "data.books")["result"]
    assert [pt["year"] for pt in res["points"]] == [2023, 2024, 2025, 2026]
    assert res["points"][-1]["partial"] and "part year" in p.reply


def test_titled_list_has_no_dates_so_month_reads_grants():
    p = _chat("busiest month?", tab="odesk")
    res = _tool(p, "data.books")["result"]
    assert res["source"] == "grants" and res["by"] == "month" and "no dates" in p.reply


def test_books_arabic():
    p = _chat("التنازلات حسب السنة", tab="books", lang="ar")
    assert _tool(p, "data.books")["args"] == {"source": "transfers", "by": "year"}
    assert "سنة 2026 جزئية" in p.reply
    q = _chat("كم منح في 2026", tab="odesk", lang="ar")
    assert _tool(q, "data.books")["result"]["year"] == 2026 and "حتى الآن" in q.reply


def test_books_follow_up_redraws():
    lq = {"name": "data.books", "args": {"source": "stock", "by": "category"}}
    p = _chat("by digits instead", tab="odesk", last_query=lq)
    assert _tool(p, "data.books")["args"] == {"source": "stock", "by": "digits"}
    q = _chat("and grants?", tab="odesk", last_query=lq)
    assert _tool(q, "data.books")["args"] == {"source": "grants", "by": "category"}


def test_show_and_where_still_open_the_page():
    assert any(a.name == "navigate" and a.tab == "books" for a in _chat("take me to transfers").actions)
    assert any(a.name == "navigate" and a.tab == "books" for a in _chat("Show plates that moved more than once").actions)
    assert any(a.name == "navigate" and a.tab == "books" for a in _chat("وين القى التنازلات", lang="ar").actions)


def test_auction_questions_on_the_books_pages_stay_auction_questions():
    for text in ("how did 2025 compare to 2024?", "how many sold in 2025", "which category sells the most"):
        assert books_query(text, "odesk") is None and books_query(text, "books") is None, text
    assert books_query("how has the market moved this year", "market") is None


# ------------------------------------------------------------------------------------------- price vs volume


def _breakdown(text, lang="en"):
    t = _tool(_chat(text, lang=lang), "data.breakdown")
    return t and (t["args"].get("by"), t["args"].get("metric"))


def test_price_words_rank_by_average_and_volume_words_by_count():
    assert _breakdown("which pattern sells for the most?") == ("pattern", "avg")
    assert _breakdown("which pattern has the highest price?") == ("pattern", "avg")
    assert _breakdown("which pattern is the most expensive?") == ("pattern", "avg")
    assert _breakdown("which pattern sells the most?") == ("pattern", "n")
    assert _breakdown("which pattern brings in the most money?") == ("pattern", "aed")
    assert _breakdown("أي نمط يباع بأعلى سعر؟", lang="ar") == ("pattern", "avg")
    assert _breakdown("اي نمط ينباع اكثر؟", lang="ar") == ("pattern", "n")
    assert _tool(_chat("what's the most expensive plate ever sold?"), "data.top_sales") is not None


# ------------------------------------------------------------------------------------------- search slices


def test_a_count_that_names_its_slice_ignores_the_filters_on_screen():
    p = _chat("how many unsold palindromes?", tab="available", unsold={"plate_type": "classic", "digits": 3})
    args = _tool(p, "data.count_unsold")["args"]
    assert args.get("pattern") == "palindrome" and args.get("plate_type") == "all" and "digits" not in args


def test_find_a_plate_drops_filters_it_cannot_match():
    p = _chat("find unsold plate 8888", tab="available", unsold={"plate_type": "classic", "digits": 3})
    a = next(x for x in p.actions if x.name == "unsold.search")
    assert a.q == "8888" and a.plate_type == "all" and not a.digits


def test_editing_the_search_keeps_the_kind():
    p = _chat("try putting 555", tab="available", unsold={"plate_type": "classic", "q": "500"})
    a = next(x for x in p.actions if x.name == "unsold.search")
    assert a.q == "555" and a.plate_type == "classic"


def test_show_the_latest_auction_filters_past_sales():
    p = _chat("show past sales in the latest auction", tab="book")
    s = next(x for x in p.actions if x.name == "sold.search")
    assert s.auction == "86"


# ------------------------------------------------------------------------------------------- held-out set F misses


def test_opening_a_page_that_clears_its_search_still_gets_the_page_card():
    p = _chat("open past sales", tab="odesk")
    assert [a.name for a in p.actions] == ["navigate", "sold.search"]
    assert p.cards and p.cards[0]["type"] == "page" and p.cards[0]["tab"] == "book"
    # the browser sends the page's sort along: still just opening the page
    p = _chat("open past sales", tab="odesk", book={"plate_type": "all", "sort": "date", "q": ""})
    assert p.cards and p.cards[0]["type"] == "page" and p.cards[0]["tab"] == "book"
    # a filtered search is its own answer, not the page card
    p = _chat("open past sales for palindromes", tab="odesk")
    assert not any(c.get("type") == "page" for c in p.cards or [])


def test_every_way_of_asking_to_go_somewhere_answers_with_the_page_card():
    for text, lang, tab in (("take me to grants", "en", "odesk"), ("وين القى المنح", "ar", "odesk"), ("ودني للمقارنة", "ar", "compare")):
        p = _chat(text, lang=lang, tab="books" if tab != "books" else "market")
        assert [a.tab for a in p.actions if a.name == "navigate"] == [tab], text
        assert p.cards and p.cards[0]["type"] == "page" and p.cards[0]["tab"] == tab, text


def test_moves_is_a_word_not_a_typo_for_movers():
    p = _chat("which digit length moves the most?", tab="books")
    res = _tool(p, "data.books")["result"]
    assert res["by"] == "digits" and not res.get("repeat") and "5-digit" in p.reply


def test_a_split_of_repeat_movers_says_it_is_all_transfers():
    from src.assistant.books_data import books

    res = books(source="transfers", by="digits", repeat=True)
    assert res["rows"] and "repeat_no_split" in res["notes"]
    p = _chat("which category has the most plates that moved more than once?", tab="books")
    assert "one count on file" in p.reply and _tool(p, "data.books")["result"]["rows"]


def test_the_typo_fixer_leaves_real_words_alone():
    from src.assistant.fuzzy import correct

    for word in ("moves", "action", "solid", "places", "picked", "research", "earning", "fraction", "matters", "slowest", "coldest", "owners"):
        assert correct(f"what about {word}")[1] == [], word
    for typo, fixed in (("privat", "private"), ("slaes", "sales"), ("prcie", "price"), ("averge", "average"), ("highst", "highest"), ("confidance", "confidence"), ("transfered", "transferred")):
        assert correct(typo)[0] == fixed, typo


def test_arabic_to_the_and_with_the_read_as_the_word():
    from src.assistant.normalize import parse_tab

    assert parse_tab("ودني للمقارنة") == "compare"
    assert parse_tab("روح للمبيعات السابقة") == "book"
    assert parse_tab("خذني لغير المباعة") == "available"
    assert parse_tab("لكل فئة") is None and parse_tab("كل شهر") is None
