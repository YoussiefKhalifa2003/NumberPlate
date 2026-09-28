from src.assistant.normalize import (
    ascii_digits,
    extract_entities,
    parse_amount,
    parse_auction_no,
    parse_date,
    parse_category,
    parse_digits,
    parse_kind,
    parse_market_metric,
    parse_kind_mix,
    parse_lots,
    parse_mix_count,
    parse_section,
    parse_year,
    wants_start_strategy,
    parse_tab,
    parse_patterns,
    is_keep,
    is_no,
    is_shrug,
    is_smalltalk,
    looks_like_question,
    wants_contains,
    wants_reset,
)


def test_target_sales_chip_is_not_past_sales():
    ar = extract_entities("المبيعات المستهدفة", {"tab": "pattern"})
    assert ar["section"] == "target_aed"
    assert ar.get("intent") != "search_sold"
    en = extract_entities("Target sales", {"tab": "pattern"})
    assert en["section"] == "target_aed"
    assert en.get("intent") != "search_sold"
    lots = extract_entities("عدد اللوحات", {"tab": "pattern"})
    assert lots["section"] == "n_lots"
    assert lots.get("intent") not in ("count_sold", "count_unsold", "search_sold")
    assert parse_section("الأنماط") == "prefer"
    assert parse_section("How many plates") == "n_lots"
    nxt = extract_entities("next month", {"tab": "pattern"})
    assert nxt.get("date")
    market = extract_entities("show me last month", {"tab": "market"})
    assert market.get("date") is None
    assert market.get("month")
    assert market.get("intent") == "market_filter"


def test_eastern_digits():
    assert ascii_digits("٥٠٠") == "500"
    assert ascii_digits("١٥") == "15"


def test_amount_en():
    assert parse_amount("500 million") == 500_000_000
    assert parse_amount("Set target sales to 500m") == 500_000_000
    assert parse_amount("1.5m") == 1_500_000
    assert parse_amount("400,000") == 400_000


def test_amount_ar():
    assert parse_amount("خلّي المبيعات المستهدفة ٥٠٠ مليون") == 500_000_000
    assert parse_amount("400 ألف") == 400_000 or parse_amount("400 الف") == 400_000


def test_kind_synonyms():
    assert parse_kind("Private") == "private"
    assert parse_kind("خصوصي") == "private"
    assert parse_kind("motorcycle") == "motorcycle"
    assert parse_kind("دراجة نارية") == "motorcycle"
    assert parse_kind("all kinds") == "all"
    assert parse_kind("all of them") == "all"
    assert parse_kind("الكل") == "all"
    assert parse_kind("كلهم") == "all"
    assert parse_kind("id like to place an auction") is None
    assert wants_start_strategy("id like to place an auction")
    assert wants_start_strategy("I want to place an auction")
    assert wants_start_strategy("خطوات المزاد")
    assert wants_start_strategy("استعداد المزاد")
    assert wants_start_strategy("استراتيجية المزاد")
    assert parse_tab("خطوات المزاد") == "pattern"
    assert parse_tab("استعداد المزاد") == "pattern"
    assert parse_tab("الخطوات") == "pattern"
    assert parse_tab("خطوات") == "pattern"
    assert parse_tab("اعرض خطوات المزاد") == "pattern"
    assert parse_tab("Auction strategy") == "pattern"
    assert parse_tab("show me Auction strategy") == "pattern"
    assert parse_tab("غير المباعة") == "available"
    assert parse_tab("للسوق") == "market"
    assert parse_tab("show me the value tab") == "value"
    assert wants_start_strategy("I want to sell")
    assert wants_start_strategy("ابي ابيع")
    assert wants_start_strategy("أرغب في بيع لوحات في المزاد")
    assert wants_start_strategy("أود بيع")
    assert wants_start_strategy("المزاد")
    assert wants_start_strategy("افتح المزاد")
    assert not wants_start_strategy("المزاد الحي")
    assert parse_patterns("فبراير") is None
    assert parse_patterns("Looks like a year.") == ["year"]
    assert not wants_start_strategy("Show me auction 12")


def test_patterns():
    assert parse_patterns("Prioritize palindromes") == ["palindrome"]
    assert parse_patterns("combinations") == ["combination"]
    assert parse_patterns("meaningful numbers") == ["combination"]
    assert parse_patterns("تركيبة") == ["combination"]
    assert parse_patterns("أرقام ذات معنى") == ["combination"]
    assert parse_patterns("all same digits") == ["repdigit"]
    assert parse_patterns("I don't care about patterns") == ["any"]
    assert parse_patterns("أرقام مكررة") == ["repdigit"]
    assert parse_patterns("متناظر") == ["palindrome"]
    assert parse_patterns("XYYX") == ["palindrome"]
    assert parse_patterns("XXYY") == ["paired"]
    assert parse_patterns("XYXY") == ["alternating"]
    assert parse_patterns("XXXY") == ["run"]
    assert parse_patterns("AABB") == ["paired"]
    assert parse_patterns("ABAB") == ["alternating"]
    assert parse_patterns("1221") == ["palindrome"]
    assert parse_patterns("XYX") == ["palindrome"]
    assert parse_patterns("no") is None
    assert parse_patterns("no patterns") == ["any"]
    assert parse_patterns("ليس مهما") == ["any"]
    assert parse_patterns("ليس مهم") == ["any"]
    assert parse_patterns("مش مهم") == ["any"]
    assert parse_patterns("it's not important") == ["any"]
    assert parse_patterns("not important") == ["any"]
    assert parse_patterns("عادي") == ["any"]
    assert parse_patterns("ما المهمة") is None
    assert is_shrug("ليس مهما")
    assert is_shrug("عادي")
    assert looks_like_question("اشرح الأنماط؟")
    assert not looks_like_question("ليس مهما")
    assert is_no("no")
    assert is_no("لا")
    assert not is_no("now")
    assert not is_no("know")


def test_reset_phrases():
    assert wants_reset("reset the filters")
    assert wants_reset("put the filters to default")
    assert wants_reset("put the filters to normal")
    assert wants_reset("no i want the filters back to default")
    assert wants_reset("clear filters")
    assert wants_reset("امسح الفلاتر")
    assert wants_reset("ارجع الفلاتر للافتراضي")
    assert wants_reset("ارجع الفلاتر للوضع العادي")
    assert wants_reset("خل الفلاتر عادية")
    assert wants_reset("بدون تصفية")
    assert not wants_reset("preset palindromes")
    assert not wants_reset("clearly show me 2025")
    assert not wants_reset("highest price")


def test_lots():
    assert parse_lots("100 plates") == 100
    assert parse_lots("20 lots") == 20


def test_date_month_name():
    limits = {"date_min": "2025-01-01", "date_max": "2028-12-31"}
    iso = parse_date("October 15th", limits)
    assert iso is not None
    assert iso.endswith("-10-15")
    iso2 = parse_date("15 أكتوبر", limits)
    assert iso2 is not None
    assert iso2.endswith("-10-15")


def test_contains_flag():
    assert wants_contains("Show me unsold plates containing 333")
    assert wants_contains("لوحات غير مباعة فيها 333")
    ent = extract_entities("Show me unsold plates containing 333")
    assert ent["contains"] is True


def test_extract_strategy_turn():
    ent = extract_entities("Private, 40 plates, target 2 million, prioritize palindromes, October 15 2026")
    assert ent["kind"] == "private"
    assert ent["n_lots"] == 40
    assert ent["amount_aed"] == 2_000_000
    assert ent["patterns"] == ["palindrome"]
    assert ent["date"] == "2026-10-15"


def test_digits_not_confused_with_plate():
    assert parse_digits("Show me unsold 4 digit private plates") == 4
    ent = extract_entities("Show me unsold 4 digit private plates")
    assert ent["digits"] == 4
    assert ent["q"] is None
    assert ent["intent"] == "search_unsold"


def test_put_plate_on_unsold_is_search():
    ent = extract_entities("try putting 555", {"tab": "available"})
    assert ent["q"] == "555"
    assert ent["intent"] == "search_unsold"
    ent2 = extract_entities("now put the plate to 500", {"tab": "available"})
    assert ent2["q"] == "500"
    assert ent2["intent"] == "search_unsold"


def test_screen_followup_stays_on_that_view():
    unsold = extract_entities("classic", {"tab": "available"})
    assert unsold["kind"] == "classic"
    assert unsold["intent"] == "search_unsold"
    book = extract_entities("electronic", {"tab": "book"})
    assert book["channel"] == "electronic"
    assert book["intent"] == "search_sold"
    estimate = extract_entities("classic", {"tab": "value"})
    assert estimate["kind"] == "classic"
    assert estimate["intent"] == "estimate"
    home = extract_entities("Private.", {"tab": "market"})
    assert home["kind"] == "private"
    assert home["intent"] is None
    only = extract_entities("only classic", {"tab": "market"})
    assert only["kind"] == "classic"
    assert only["intent"] == "market_filter"
    count_u = extract_entities("how many are there", {"tab": "available"})
    assert count_u["intent"] == "count_unsold"
    count_s = extract_entities("how many are there", {"tab": "book"})
    assert count_s["intent"] == "count_sold"
    four = extract_entities("make it 4 digits", {"tab": "available"})
    assert four["digits"] == 4
    assert four["n_lots"] is None
    assert four["intent"] == "search_unsold"
    chatter = extract_entities("now I need help", {"tab": "available"})
    assert chatter["intent"] is None
    year = extract_entities("this year", {"tab": "market"})
    assert year["year"] == "2026"
    assert year["intent"] == "market_filter"


def test_open_estimate_is_not_a_valuation():
    ent = extract_entities("take me to estimate now")
    assert ent["tab"] == "value"
    assert ent["intent"] is None
    assert ent["q"] is None


def test_estimate_category_and_kind():
    assert parse_category("estimate 7777 private category 17") == 17
    ent = extract_entities("estimate 7777 private category 17")
    assert ent["q"] == "7777"
    assert ent["kind"] == "private"
    assert ent["category"] == 17
    assert ent["intent"] == "estimate"
    only_cat = extract_entities("category 17")
    assert only_cat["category"] == 17
    assert only_cat["q"] is None


def test_digits_as_phrasing():
    assert parse_digits("in market put the digits as 4") == 4
    assert parse_digits("set digits to 4") == 4
    assert parse_digits("make the digits 4") == 4
    assert parse_digits("الخانات 4") == 4
    ent = extract_entities("in market put the digits as 4", {"tab": "market"})
    assert ent["digits"] == 4
    assert ent["q"] is None
    assert ent["intent"] == "market_filter"


def test_show_sales_is_market_count():
    assert parse_market_metric("show sales") == "n"
    assert parse_market_metric("show the number of sales instead of money") == "n"
    assert parse_market_metric("past sales in 2025") is None
    ent = extract_entities("show sales", {"tab": "market"})
    assert ent["metric"] == "n"
    assert ent["intent"] == "market_filter"


def test_smalltalk_is_whole_utterance():
    assert is_smalltalk("thank you")
    assert is_smalltalk("thanks")
    assert is_smalltalk("شكرا")
    assert is_smalltalk("hello")
    assert not is_smalltalk("thanks, show me 2025")
    assert not is_smalltalk("in market put the digits as 4")
    assert extract_entities("thank you", {"tab": "market"})["smalltalk"] is True


def test_auction_number():
    assert parse_auction_no("Show me auction 12") == "12"
    ent = extract_entities("Show me auction 12")
    assert ent["auction"] == "12"
    assert ent["q"] is None
    assert ent["intent"] == "search_sold"


def test_kind_mix_and_bare_lots():
    mix = parse_kind_mix("15 private, 10 classic and 5 motorcycles")
    assert mix == {"private": 15, "classic": 10, "motorcycle": 5}
    assert parse_kind_mix("10 private") is None
    assert parse_kind_mix("10 private", partial=True) == {"private": 10}
    assert parse_lots("20") == 20
    assert parse_lots("5") is None
    assert parse_mix_count("5") == 5
    assert parse_mix_count("10") == 10
    assert parse_lots("Actually make it 40.") == 40


def test_year_on_market():
    assert parse_year("show me 2025", "market") == "2025"
    assert parse_year("filter the market so it only shows me 2024 data", "market") == "2024"
    assert parse_year("i wanna look at 2025", "market") == "2025"
    assert parse_year("plate 5000", "market") is None
    assert parse_year("show me 2025", "pattern") is None


def test_parse_section_change_menu():
    assert parse_section("Kind") == "kind"
    assert parse_section("How many plates") == "n_lots"
    assert parse_section("i wanna change the number of plates") == "n_lots"
    assert parse_section("Pattern") == "prefer"
    assert parse_section("Date") == "auction_date"
    assert parse_section("Target sales") == "target_aed"
    assert parse_section("change the price") == "target_aed"
    assert parse_section("عدد اللوحات") == "n_lots"
    assert parse_section("motorcycle plates") is None
    assert parse_section("Plates") == "n_lots"
    assert parse_section("اللوحات") == "n_lots"
    assert parse_section("change the plates") == "n_lots"
    assert parse_section("change the kind and how many") == "kind"
    assert parse_section("Split") == "kind_mix"
    assert parse_section("Patterns") == "prefer"


def test_is_keep_whole_utterance():
    assert is_keep("keep it")
    assert is_keep("keep the date")
    assert is_keep("نفس التاريخ")
    assert not is_keep("all the same digits")
