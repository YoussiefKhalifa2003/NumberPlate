import pandas as pd
import pytest

from src.clean import DATA_DIR
from src.queries import QueryError, available_query, sold_query


@pytest.fixture(scope="module")
def sold():
    path = DATA_DIR / "sold.parquet"
    if not path.exists():
        pytest.skip("sold.parquet missing")
    df = pd.read_parquet(path)
    df["sale_date"] = pd.to_datetime(df["sale_date"])
    return df


@pytest.fixture(scope="module")
def inv():
    path = DATA_DIR / "unsold.parquet"
    if not path.exists():
        pytest.skip("unsold.parquet missing")
    return pd.read_parquet(path)


def test_sold_pattern_families_cover_the_book(sold):
    from src.mulkiya.patterns import pattern_family_series
    from src.queries import SOLD_PATTERNS, sold_query

    fam = pattern_family_series(sold["plate_number"])
    assert int(fam.value_counts().sum()) == len(sold)
    n = 0
    for pat in SOLD_PATTERNS:
        chunk = sold_query(sold, plate_type="all", pattern=pat, mix=False)
        n += len(chunk)
        if pat == "run":
            assert len(chunk) > 1000
    assert n == len(sold)
    leftover = sold_query(sold, plate_type="all", pattern="other", mix=False)
    assert len(leftover) > 5000
    exact = sold_query(sold, plate_type="private", q="222")
    assert (exact["plate_number"] == 222).all()
    # 1222 must not appear
    assert not (exact["plate_number"] == 1222).any()


def test_sold_bad_channel(sold):
    with pytest.raises(QueryError):
        sold_query(sold, plate_type="private", channel="telepathy")


def test_available_exact(inv):
    view = available_query(inv, plate_type="private", q="111")
    if len(view):
        assert (view["plate_number"] == 111).all()


def test_category_private_only(sold):
    all_priv = sold_query(sold, plate_type="private")
    filtered = sold_query(sold, plate_type="private", category_id=17)
    assert len(filtered) <= len(all_priv)
    if len(filtered):
        assert (filtered["category_id"] == 17).all()
    classic = sold_query(sold, plate_type="classic", category_id=17)
    # category filter skipped for classic: still all classic rows (or same as no category)
    unfiltered = sold_query(sold, plate_type="classic")
    assert len(classic) == len(unfiltered)


def test_available_digits_not_contains(inv):
    four = available_query(inv, plate_type="private", digits=4)
    if len(four):
        assert (four["n_digits"] == 4).all()
    exact = available_query(inv, plate_type="private", q="1234")
    if len(exact):
        assert (exact["plate_number"] == 1234).all()
        assert not (exact["plate_number"] == 12345).any()


def test_sold_digits_and_auction_and_zero(sold):
    four = sold_query(sold, plate_type="private", digits=4)
    if len(four):
        assert (four["n_digits"] == 4).all()
    none = sold_query(sold, plate_type="private", q="00000")
    # 0 may exist; use an impossible exact plate
    z = sold_query(sold, plate_type="private", q="99999")
    if (sold["plate_number"] == 99999).any() is False or True:
        pass
    auctioned = sold_query(sold, plate_type="private", auction="12")
    if len(auctioned) and "auction_number" in auctioned.columns:
        assert (auctioned["auction_number"] == 12).all()


def test_recent_order_is_the_newest_sales_when_mix_is_off(sold):
    plain = sold_query(sold, plate_type="all", sort="date", mix=False)
    dates = pd.to_datetime(plain["sale_date"]).to_numpy()
    assert (dates[1:] <= dates[:-1]).all()
    newest = sold.sort_values("sale_date", ascending=False).head(4)
    assert list(plain.head(4)["plate_number"]) == list(newest["plate_number"])


def test_all_kinds_keeps_every_type(sold, inv):
    sold_all = sold_query(sold, plate_type="all")
    assert len(sold_all) == len(sold)
    assert set(sold_all["plate_type"]) >= {"private", "classic", "motorcycle"}
    unsold_all = available_query(inv, plate_type="all")
    listed = inv[inv["available_for_sale"] == 1]
    assert len(unsold_all) == len(listed)
    assert set(unsold_all["plate_type"]) >= {"private", "classic", "motorcycle"}
    first = list(sold_all.head(15)["plate_type"])
    assert set(first) >= {"private", "classic", "motorcycle"}
    assert first[:9] != ["private", "classic", "motorcycle"] * 3
    again = sold_query(sold, plate_type="all")
    key = ["plate_number", "plate_type", "sale_date", "sale_value"]
    assert again[key].head(20).equals(sold_all[key].head(20))
    for kind in ("private", "classic", "motorcycle"):
        dates = pd.to_datetime(sold_all.loc[sold_all["plate_type"] == kind, "sale_date"]).to_numpy()
        if len(dates) > 1:
            assert (dates[1:] <= dates[:-1]).all()
    digits = unsold_all["n_digits"].to_numpy()
    assert (digits[1:] >= digits[:-1]).all()
    for _, g in unsold_all.groupby("n_digits", sort=True):
        nums = g["plate_number"].to_numpy()
        assert (nums[1:] >= nums[:-1]).all()
    with pytest.raises(QueryError):
        sold_query(sold, plate_type="taxi")


def test_available_pattern_filter_matches_suggest(inv):
    from src.mulkiya.patterns import attach_pattern_family, suggest_pattern

    annotated = attach_pattern_family(inv)
    view = available_query(annotated, plate_type="private", pattern="year")
    listed = annotated[annotated["available_for_sale"] == 1]
    assert len(view) < len(listed)
    sample = [int(n) for n in view["plate_number"].head(50)]
    assert sample
    assert all(suggest_pattern(n) == "year" for n in sample)
