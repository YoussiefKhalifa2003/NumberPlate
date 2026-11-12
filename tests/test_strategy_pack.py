"""The list builder keeps its promises: asked-for patterns fill the seats, a kind split is exact, and the
strategy page's numbers come from the same stock and sold book the builder uses."""

from src.strategy import (
    _largest_remainder,
    _pattern_hits,
    _pool,
    _row_plate_s,
    historic_hint,
    plan_lots,
    strategy_context,
)
from src.predict import load_artifacts


def _kinds(rows):
    out = {}
    for r in rows:
        out[r["plate_type"]] = out.get(r["plate_type"], 0) + 1
    return out


def _matches(rows, want):
    return sum(1 for r in rows if _pattern_hits(_row_plate_s(r)) & set(want))


def test_largest_remainder_hands_out_every_seat_even_with_zero_shares():
    # Two buckets with no history share 5 seats: before, only one seat per bucket was handed out.
    q = _largest_remainder({("motorcycle", 2): 0.0, ("motorcycle", 3): 0.0}, 5)
    assert sum(q.values()) == 5


def test_asked_for_patterns_fill_the_list_when_stock_allows():
    # Classic stock holds 43 palindromes or repdigits, so a 40-lot list is all of them.
    out = plan_lots("classic", None, 3_000_000, 40, None, "en", auction_date="2026-12-20", prefer_patterns=["palindrome", "repdigit"])
    assert len(out["rows"]) == 40
    assert _matches(out["rows"], ["palindrome", "repdigit"]) == 40
    assert out["prefer_hits"] == 40
    assert "No special pattern" not in " ".join(r["why"] for r in out["rows"])


def test_kind_split_is_exact_without_patterns():
    mix = {"private": 3, "classic": 3, "motorcycle": 10}
    out = plan_lots("all", None, 1_000_000, 16, None, "en", auction_date="2026-12-10", kind_mix=mix)
    assert _kinds(out["rows"]) == mix


def test_kind_split_is_exact_with_patterns_and_each_kind_takes_its_own_matches():
    mix = {"private": 6, "classic": 4, "motorcycle": 6}
    out = plan_lots("all", None, 1_000_000, 16, None, "en", auction_date="2026-12-10", kind_mix=mix, prefer_patterns=["palindrome"])
    assert _kinds(out["rows"]) == mix
    assert _matches(out["rows"], ["palindrome"]) == 16


def test_context_counts_match_the_builders_pattern_test():
    _, _, inv = load_artifacts()
    pool = _pool(inv, "classic")
    pal = int(pool["plate_number"].astype("int64").astype(str).map(lambda s: "palindrome" in _pattern_hits(s)).sum())
    c = strategy_context("all", "palindrome,repdigit")
    classic = c["by_kind"]["classic"]
    assert classic["patterns"]["palindrome"]["stock"] == pal
    assert c["kinds"]["classic"]["stock"] == len(pool)
    assert classic["picked"]["patterns"] == ["palindrome", "repdigit"]
    assert set(classic["picked"]["stock_by_kind"]) == {"private", "classic", "motorcycle"}
    assert all(r["n"] >= 1 for r in classic["auctions"])
    assert set(c["by_kind"]) == {"all", "private", "classic", "motorcycle"}


def test_month_history_adds_up_to_the_month_line():
    h = historic_hint(None, "classic", "2026-12-20")
    assert sum(r["n"] for r in h["by_year"]) == h["n_sales"]
    years = [r["year"] for r in h["by_year"]]
    assert years == sorted(years, reverse=True)
