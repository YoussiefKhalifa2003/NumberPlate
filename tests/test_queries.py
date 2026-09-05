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
