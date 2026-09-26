"""ADTR extract lookups. Small frames, not the full workbooks."""

from __future__ import annotations

import inspect
from pathlib import Path

import pandas as pd
import pytest

from src.mulkiya.books import activity, combination_sales, lookup, move_line, move_story, mover_facets, movers, ownership_desk, reset_books, use_frames
from src.mulkiya.words import plate_word
from src.mulkiya.pricing import quote_price
from src.mulkiya import settings as mk_settings
from src.mulkiya.store import letters_dir, reset_dir, write_json
from src.mulkiya.workflow import MulkiyaError, attach_letter, create_request, submit_request

SALES = [
    {
        "plate": "2000",
        "category_id": 4,
        "pattern": "palindrome",
        "plate_type": "private",
        "sale_price": 100000,
        "sale_date": "2024-01-01",
        "source": "sample",
    }
]


def _pdf(path: Path) -> None:
    path.write_bytes(b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n")


@pytest.fixture
def frames(tmp_path):
    reset_dir(tmp_path)
    write_json("sample_sales.json", SALES)
    mk_settings.save_settings(mk_settings.default_settings())
    yield
    reset_books()
    reset_dir(None)


def _stock():
    return pd.DataFrame(
        [
            {"Plate number": 141, "Category": "Category 8", "Plate type": "Private", "Digit class": "3-digit"},
            {"Plate number": 141, "Category": "Category 8", "Plate type": "Private", "Digit class": "3-digit"},
            {"Plate number": 7, "Category": "Red", "Plate type": "Classic", "Digit class": "1-digit"},
            {"Plate number": 8, "Category": "nope", "Plate type": "Private", "Digit class": "1-digit"},
        ]
    )


def _grants():
    return pd.DataFrame(
        [
            {
                "Plate number": 141,
                "Category": "Category 9",
                "Plate type": "Private",
                "Digit class": "3-digit",
                "Transaction date": "2024-02-01",
            },
            {
                "Plate number": 141,
                "Category": "Category 9",
                "Plate type": "Private",
                "Digit class": "3-digit",
                "Transaction date": "2024-05-01",
            },
            {
                "Plate number": 3000,
                "Category": "Category 4",
                "Plate type": "Private",
                "Digit class": "4-digit",
                "Transaction date": "2023-01-15",
            },
        ]
    )


def _transfers():
    days = ["2024-01-01", "2024-03-01", "2025-01-01", "2025-06-01", "2026-09-15"]
    rows = [
        {
            "Plate number": 2000,
            "Category": "Category 4",
            "Plate type": "Private",
            "Digit class": "4-digit",
            "Transaction date": day,
            "Pattern": "AAAA" if day != "2026-09-15" else "XYZK",
        }
        for day in days
    ]
    rows.append(
        {
            "Plate number": 141,
            "Category": "Category 8",
            "Plate type": "Motorcycle",
            "Digit class": "3-digit",
            "Transaction date": "2025-04-01",
            "Pattern": "XY00",
        }
    )
    return pd.DataFrame(rows)


def _load():
    use_frames(_stock(), _grants(), _transfers())


def test_same_digits_stay_in_their_category(frames):
    _load()
    eight = lookup(141, 8)
    nine = lookup(141, 9)
    assert eight["on_stock"] is True
    assert eight["grant_count"] == 0
    assert eight["transfer_count"] == 1
    assert nine["on_stock"] is False
    assert nine["grant_count"] == 2
    assert nine["grant_first"] == "2024-02-01"
    assert nine["transfer_count"] == 0


def test_stock_blocks_submit_transfer_only_does_not(frames):
    _load()
    titled = lookup(3000, 4)
    assert titled["already_titled"] is True
    row = create_request(
        {"plate": "3000", "category_id": 4, "pattern": "palindrome", "years": 5, "entity_name": "Demo LLC"}
    )
    _pdf(letters_dir() / "a.pdf")
    attach_letter(row["id"], "a.pdf", kind="letter")
    attach_letter(row["id"], "a.pdf", kind="licence")
    attach_letter(row["id"], "a.pdf", kind="rep_card")
    with pytest.raises(MulkiyaError, match="already in the ownership extract"):
        submit_request(row["id"])

    moved = lookup(2000, 4)
    assert moved["already_titled"] is False
    assert moved["transfer_count"] == 5
    other = create_request(
        {"plate": "2000", "category_id": 4, "pattern": "palindrome", "years": 5, "entity_name": "Demo LLC"}
    )
    _pdf(letters_dir() / "b.pdf")
    attach_letter(other["id"], "b.pdf", kind="letter")
    attach_letter(other["id"], "b.pdf", kind="licence")
    attach_letter(other["id"], "b.pdf", kind="rep_card")
    submitted = submit_request(other["id"])
    assert submitted["status"] == "submitted"


def test_five_transfers_keep_first_last_and_latest_pattern(frames):
    _load()
    hit = lookup("2000", 4)
    assert hit["transfer_count"] == 5
    assert hit["transfer_first"] == "2024-01-01"
    assert hit["transfer_last"] == "2026-09-15"
    assert hit["latest_pattern"] == "XYZK"
    assert hit["transfer_dates"][0] == "2024-01-01"
    assert hit["transfer_dates"][-1] == "2026-09-15"


def test_activity_totals_are_not_added_together(frames):
    _load()
    act = activity()
    assert act["stock_n"] == 2
    assert act["grant_n"] == 3
    assert act["transfer_n"] == 6
    assert act["grant_n"] + act["transfer_n"] != act["stock_n"]
    assert act["repeat_keys"] == 1
    assert act["transfers_by_kind"]["private"] == 5
    assert act["transfers_by_kind"]["motorcycle"] == 1
    assert act["transfers_by_kind"]["classic"] == 0


def test_partial_year_when_max_date_is_not_year_end(frames):
    _load()
    years = {row["year"]: row for row in activity()["transfers_by_year"]}
    assert years[2026]["partial"] is True
    assert years[2026]["n"] == 1
    assert years[2025]["partial"] is False


def test_quote_stays_on_sample(frames):
    import src.mulkiya.pricing as pricing

    src = inspect.getsource(pricing)
    assert "books" not in src
    assert "sold.parquet" not in src
    q = quote_price(plate="2000", category_id=4, pattern="palindrome", years=5, as_of="2026-09-16")
    assert q["source"] == "sample"
    assert q["price"] == 25000


def test_red_maps_and_unparsed_category_is_dropped(frames):
    _load()
    red = lookup(7, 0)
    assert red["on_stock"] is True
    assert red["plate_type"] == "classic"
    assert lookup(8, 0)["on_stock"] is False
    assert activity()["stock_n"] == 2


def test_movers_hold_only_keys_that_moved_twice_or_more(frames):
    _load()
    out = movers()
    assert out["total"] == activity()["repeat_keys"] == 1
    row = out["rows"][0]
    assert row["plate"] == "2000"
    assert row["category_id"] == 4
    assert row["moves"] == 5
    assert row["first"] == "2024-01-01"
    assert row["last"] == "2026-09-15"
    assert row["latest_pattern"] == "XYZK"
    assert row["dates"] == ["2024-01-01", "2024-03-01", "2025-01-01", "2025-06-01", "2026-09-15"]
    # The single transfer for 141 in category 8 stays out.
    assert all(hit["plate"] != "141" for hit in out["rows"])


def test_mover_filters_and_paging(frames):
    _load()
    assert movers(min_moves=6)["total"] == 0
    assert movers(plate_type="motorcycle")["total"] == 0
    assert movers(digit_class="4-digit")["total"] == 1
    assert movers(category_id=9)["total"] == 0
    assert movers(q="9")["total"] == 0
    assert movers(q="20")["total"] == 1
    exact = movers(moves=5)
    assert exact["total"] == 1
    assert exact["by_moves"] == [{"moves": 5, "n": 1}]
    assert movers(moves=2)["total"] == 0
    page = movers(offset=1)
    assert page["rows"] == [] and page["total"] == 1
    with pytest.raises(ValueError):
        movers(q="abc")


def test_mover_row_keeps_the_three_facts_apart(frames):
    auction = pd.DataFrame([{"plate_number": 2000, "category_id": 4, "sale_date": "2025-06-01", "sale_value": 9000}])
    use_frames(_stock(), _grants(), _transfers(), auction)
    row = movers()["rows"][0]
    assert row["on_stock"] is False
    assert row["grant_count"] == 0
    assert row["auction"] == {"date": "2025-06-01", "sale_value": 9000}
    assert "price" not in row and "sale_price" not in row


def test_move_line_marks_the_busiest_year_and_opens_its_days(frames):
    _load()
    years = move_line()
    assert years["grain"] == "year"
    assert years["peak"] == {"year": 2025, "n": 3, "partial": False}
    assert [p for p in years["points"] if p["peak"]][0]["year"] == 2025
    assert years["points"][-1]["partial"] is True
    months = {p["month"]: p["n"] for p in move_line(year=2025)["points"]}
    assert months[1] == 1 and months[4] == 1 and months[6] == 1 and months[2] == 0
    days = move_line(year=2024, month=1)
    assert days["grain"] == "day"
    assert len(days["points"]) == 31
    assert days["points"][0] == {"day": 1, "n": 1}


def test_mover_facets_count_keys_not_events(frames):
    _load()
    facets = mover_facets()
    assert facets["keys"] == 1
    assert facets["by_moves"] == [{"moves": 5, "n": 1}]
    assert facets["kinds"] == {"private": 1, "classic": 0, "motorcycle": 0}
    assert facets["digit_classes"] == [{"digit_class": "4-digit", "n": 1}]


def test_overlap_counts_transfer_keys_only(frames):
    _load()
    ov = activity()["overlap"]
    assert ov["transfer_keys"] == 2
    assert ov["transfer_plates"] == 2
    assert ov["on_stock"] == 1
    assert ov["granted"] == 0
    assert ov["auction"] == 0
    # 141/8 is on stock; 2000/4 is in none of the other two extracts.
    assert ov["none_of_three"] == 1


def test_auction_line_is_latest_sale_only(frames):
    auction = pd.DataFrame(
        [
            {"plate_number": 2000, "category_id": 4, "sale_date": "2023-01-01", "sale_value": 1000},
            {"plate_number": 2000, "category_id": 4, "sale_date": "2025-06-01", "sale_value": 9000},
            {"plate_number": 2000, "category_id": 9, "sale_date": "2025-06-01", "sale_value": 50},
        ]
    )
    use_frames(_stock(), _grants(), _transfers(), auction)
    hit = lookup(2000, 4)
    assert hit["auction"] == {"date": "2025-06-01", "sale_value": 9000}
    assert lookup(141, 8)["auction"] is None


def _move(plate, category, day, n=1):
    return [
        {
            "Plate number": plate,
            "Category": f"Category {category}",
            "Plate type": "Private",
            "Digit class": f"{len(str(plate))}-digit",
            "Transaction date": day,
            "Pattern": "XX",
        }
        for _ in range(n)
    ]


def test_transfer_story_growth_forecast_and_words(frames):
    assert plate_word("8055") == "BOSS"
    assert plate_word("143") == "I love you"
    assert plate_word("1971") == "UAE founding year"
    assert plate_word("110") == "علي"
    assert plate_word("533") is None
    rows = []
    rows += _move(1881, 4, "2023-04-08", 10)
    rows += _move(1881, 4, "2024-04-08", 10)
    rows += _move(1881, 4, "2025-04-08", 40)
    rows += _move(533, 4, "2023-01-08", 10)
    rows += _move(533, 4, "2024-01-08", 9)
    rows += _move(533, 4, "2025-01-08", 10)
    rows += _move(8055, 6, "2024-03-01", 2)
    rows += _move(8055, 6, "2025-03-01", 2)
    rows += _move(1881, 4, "2026-06-01", 40)
    auction = pd.DataFrame(
        [{"plate_number": 8055, "category_id": 6, "sale_date": "2024-05-01", "sale_value": 250000}]
    )
    use_frames(pd.DataFrame(), pd.DataFrame(), pd.DataFrame(rows), auction)
    story = move_story()
    assert story["complete_years"] == [2023, 2024, 2025]
    assert story["plot_years"] == [2023, 2024, 2025, 2026]
    assert story["year_a"] == 2023 and story["year_b"] == 2026
    assert next(row for row in story["growth"] if row["month"] == 6)["years"]["2026"] == 40
    assert story["busiest_month"]["year"] != 2026
    assert story["forecast"]["next_year"] == sum(story["forecast"]["months"])
    fallen = move_story(year_a=2023, year_b=2024)
    january = next(row for row in fallen["growth"] if row["month"] == 1)
    assert january["pct"] < 0
    assert fallen["headline"]["month"] == 1
    quarter = move_story(months=[1, 2, 3], year_a=2024, year_b=2025)
    assert quarter["period"]["a"] == sum(row["a"] for row in quarter["growth"])
    assert quarter["period"]["b"] == sum(row["b"] for row in quarter["growth"])
    window = move_story(year_a=2024, year_b=2025)
    assert window["plot_years"] == [2024, 2025]
    jan_window = next(row for row in window["growth"] if row["month"] == 1)
    assert set(jan_window["years"]) == {"2024", "2025"}
    assert jan_window["low_year"] != 2023
    january_only = move_story(months=[1], year_a=2024, year_b=2025)
    assert [row["month"] for row in january_only["growth"]] == [1]
    assert january_only["plot_years"] == [2024, 2025]
    only6 = move_story(categories=[6])
    assert only6["digits"]["counts"]["4"] > 0
    assert only6["digits"]["counts"]["3"] == 0
    words = {item["plate"]: item for item in story["words"]}
    assert words["8055"]["word"] == "BOSS"
    assert words["8055"]["sale"]["sale_value"] == 250000
    assert words["8055"]["in_transfers"] is True
    assert words["143"]["word"] == "I love you"
    assert words["143"]["in_transfers"] is False
    assert story["digits"]["top"] in (3, 4, 5)
    combos = {item["plate"]: item for item in combination_sales()}
    assert combos["8055"]["sale"]["sale_value"] == 250000
    assert combos["143"]["sale"] is None
    assert set(combos) == set(words)


def test_ownership_desk_counts_stock_and_grants(frames):
    _load()
    desk = ownership_desk()
    assert desk["stock_n"] >= 1
    assert desk["grant_n"] >= 1
    assert desk["digits"]
    assert desk["categories"]
    assert isinstance(desk["on_both"], int)
    assert desk["tree"]["stock"]["total"] == desk["stock_n"]
    assert desk["tree"]["grants"]["total"] == desk["grant_n"]
    assert desk["tree"]["stock"]["digits"]


def test_ownership_mix_matches_desk_totals(frames):
    _load()
    desk = ownership_desk()
    mix = desk["mix"]
    stock = mix["stock"]
    grants = mix["grants"]
    assert sum(row["n"] for row in stock["digits"]) == desk["stock_n"]
    assert sum(row["n"] for row in stock["categories"]) == desk["stock_n"]
    assert sum(row["n"] for row in grants["digits"]) == desk["grant_n"]
    assert sum(row["n"] for row in grants["categories"]) == desk["grant_n"]
    assert 2024 in mix["years"]
    assert sum(row["by_year"].get("2024", 0) for row in grants["digits"]) == 2
    assert sum(row["by_year"].get("2023", 0) for row in grants["categories"]) == 1
    types = {row["id"]: row["n"] for row in stock["types"]}
    assert types.get("private") == 1
    assert types.get("classic") == 1
    pats = {row["id"]: row["n"] for row in stock["patterns"]}
    other = pats.get("other", 0) + pats.get("none", 0)
    named = sum(n for pid, n in pats.items() if pid not in ("other", "none"))
    assert named + other == desk["stock_n"]


def test_transfer_mix_is_independent_of_ownership(frames):
    _load()
    desk = ownership_desk()
    story = move_story()
    mix = story["mix"]
    assert mix["years"]
    grant_n = sum(row["n"] for row in desk["mix"]["grants"]["digits"])
    move_n = sum(row["n"] for row in mix["digits"])
    assert move_n != grant_n
    types = {row["id"]: row["n"] for row in mix["types"]}
    assert types.get("motorcycle") == 1
    grant_types = {row["id"]: row["n"] for row in desk["mix"]["grants"]["types"]}
    assert grant_types.get("motorcycle", 0) == 0
    assert sum(row["by_year"].get("2024", 0) for row in mix["digits"]) == 2
    only_bike = move_story(plate_type="motorcycle")
    assert sum(row["n"] for row in only_bike["mix"]["digits"]) == 1
