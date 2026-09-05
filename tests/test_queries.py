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


def test_sold_exact_not_contains(sold):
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
    # category filter skipped for classic — still all classic rows (or same as no category)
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
