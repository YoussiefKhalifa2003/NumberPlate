"""Compare tab backend: catalog, ambiguous auction numbers, deltas, empty sides."""

import pytest

from src.dashboard import CompareError, auction_catalog, compare, resolve_auction_year, slice_summary
from src.predict import load_artifacts


def test_catalog_length_equals_unique_year_auction_pairs():
    _, sold, _ = load_artifacts()
    rows = auction_catalog("all")
    view = sold.dropna(subset=["auction_number"])
    pairs = {(int(d.year), int(a)) for d, a in zip(view["sale_date"], view["auction_number"])}
    assert len(rows) == len(pairs)
    assert rows == sorted(rows, key=lambda r: r["date"], reverse=True)
    assert all({"year", "auction_number", "date", "n", "median", "total", "live", "electronic"} <= set(r) for r in rows)
    assert all(r["live"] + r["electronic"] == r["n"] for r in rows)


def test_auction_number_resolves_per_year():
    rows = auction_catalog("all")
    by_number: dict[int, set[int]] = {}
    for r in rows:
        by_number.setdefault(int(r["auction_number"]), set()).add(int(r["year"]))
    for number, years in by_number.items():
        assert set(resolve_auction_year(number, "all")) == years
    assert resolve_auction_year(999_999, "all") == []


def test_compare_years_deltas_read_a_to_b():
    out = compare({"year": 2024}, {"year": 2025}, "all", None, None)
    a, b, d = out["a"], out["b"], out["deltas"]
    assert a["label"] == "2024" and b["label"] == "2025"
    for key in ("n_sales", "total", "median", "mean"):
        assert d[key]["a"] == a[key] and d[key]["b"] == b[key]
        assert d[key]["abs"] == b[key] - a[key]
    swapped = compare({"year": 2025}, {"year": 2024}, "all", None, None)
    assert swapped["deltas"]["n_sales"]["abs"] == -d["n_sales"]["abs"]


def test_compare_channels_and_shared_filters():
    out = compare({"channel": "live"}, {"channel": "electronic"}, "private", 4, None)
    assert out["a"]["label"] == "Live" and out["b"]["label"] == "Electronic"
    assert out["plate_type"] == "private" and out["digits"] == 4
    assert all(k["id"] for k in out["a"]["kinds"])
    assert out["a"]["n_sales"] + out["b"]["n_sales"] > 0


def test_auction_side_needs_year_and_empty_sides_error():
    with pytest.raises(CompareError):
        slice_summary("all", None, None, {"auction": 70})
    with pytest.raises(CompareError):
        compare({"year": 1990}, {"year": 1991}, "all", None, None)


def test_slice_summary_shape():
    rows = auction_catalog("all")
    first = rows[0]
    s = slice_summary("all", None, None, {"year": first["year"], "auction": first["auction_number"]})
    assert s["n_sales"] == first["n"]
    assert s["median"] == first["median"]
    assert s["n_auctions"] == 1
    assert s["label"].startswith("Auction ")
    assert {"kinds", "by_digits", "patterns", "channel", "by_category", "top", "date_first", "date_last"} <= set(s)
    assert len(s["top"]) <= 3
    assert len(s["by_category"]) <= 8


def test_overview_patterns_include_combination():
    from src.dashboard import overview

    rows = overview("all")["patterns"]
    ids = [row["id"] for row in rows]
    assert "combination" in ids
    combo = next(row for row in rows if row["id"] == "combination")
    assert combo["n"] >= 25
    assert combo["examples"]
    assert combo["label"] == "Meaningful numbers"


def test_overview_splits_paired_xxyy_from_alternating_xyxy():
    from src.dashboard import overview

    by_id = {row["id"]: row for row in overview("all")["patterns"]}
    assert "paired" in by_id
    assert "alternating" in by_id
    assert by_id["paired"]["label"] == "Paired (XXYY)"
    assert by_id["alternating"]["label"] == "Alternating (XYXY)"
    assert "XYXY" not in by_id["paired"]["label"]
    assert "XXYY" not in by_id["alternating"]["label"]
    assert by_id["paired"]["n"] >= 25
    assert by_id["alternating"]["n"] >= 25
    from src.features import pattern_signature

    assert by_id["paired"]["examples"]
    assert by_id["alternating"]["examples"]
    assert all(pattern_signature(ex) == "XXYY" for ex in by_id["paired"]["examples"])
    assert all(pattern_signature(ex) == "XYXY" for ex in by_id["alternating"]["examples"])


def test_pattern_filter_does_not_change_digit_length_cards():
    from src.dashboard import overview

    base = overview("private")
    paired = overview("private", pattern="paired")
    def pack(rows):
        return {d["n_digits"]: (d["n"], d["mean"], d["low"], d["high"]) for d in rows}
    assert pack(base["by_digits"]) == pack(paired["by_digits"])
    assert base["by_digits"]
    for row in base["by_digits"]:
        assert row["high"] >= row["low"]


def test_digit_filter_does_not_change_pattern_cards():
    from src.dashboard import overview

    base = overview("private")
    four = overview("private", digits=4)
    def pack(rows):
        return {p["id"]: (p["n"], p["lift"]) for p in rows}
    assert pack(base["patterns"]) == pack(four["patterns"])


def test_overview_top_sales_lists_sixteen_highest():
    from src.dashboard import overview

    rows = overview("private")["top"]
    assert len(rows) == 16
    values = [row["sale_value"] for row in rows]
    assert values == sorted(values, reverse=True)

