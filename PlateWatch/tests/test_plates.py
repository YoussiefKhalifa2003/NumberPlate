from datetime import date, datetime, timedelta, timezone

from platewatch.models import RawListing, validate
from platewatch.plates import (
    from_unix,
    parse_count,
    parse_day_month_year,
    parse_price,
    parse_relative,
    pattern_family,
    pattern_signature,
)


def test_signature_matches_desk():
    assert pattern_signature("60000") == "X0000"
    assert pattern_signature("20006") == "X000Y"
    assert pattern_signature("77017") == "XX0YX"
    assert pattern_signature("11944") == "XXYZZ"
    assert pattern_signature("98756") == "XYZKW"


def test_families():
    assert pattern_family("77777") == "repdigit"
    assert pattern_family("50000") == "round"
    assert pattern_family("2022") == "year"
    assert pattern_family("22522") == "palindrome"
    assert pattern_family("1122") == "paired"
    assert pattern_family("1212") == "alternating"
    assert pattern_family("12345") == "sequence"
    assert pattern_family("31999") == "run"
    assert pattern_family("98756") == "other"


def test_prices_and_counts():
    assert parse_price("AED 16,500") == 16500
    assert parse_price(" AED 689,500 ") == 689500
    assert parse_price("Call For Price") is None
    assert parse_price(45000) == 45000
    assert parse_count("16.8K") == 16800
    assert parse_count("508.7K") == 508700
    assert parse_count("1.2M") == 1_200_000
    assert parse_count("950") == 950


def test_dates():
    now = datetime(2026, 11, 11, 12, 0, tzinfo=timezone.utc)
    assert parse_relative("4 minutes ago", now) == now - timedelta(minutes=4)
    assert parse_relative("1 hour ago", now) == now - timedelta(hours=1)
    assert parse_relative("an hour ago", now) == now - timedelta(hours=1)
    assert parse_relative("3 days ago", now) == now - timedelta(days=3)
    assert parse_relative("whenever", now) is None
    assert parse_day_month_year("8 September 2026") == date(2026, 9, 8)
    assert from_unix("1787764986").date() == date(2026, 8, 26)
    assert from_unix("99") is None


def _raw(**kw):
    base = dict(site="xplate", site_id="1", url="https://x", city="abu dhabi", plate_type="private", code="8", number="11944", price=45000)
    base.update(kw)
    return RawListing(**base)


def test_validate_keeps_abu_dhabi_only():
    row, reason = validate(_raw())
    assert reason is None and row["plate_key"] == "private:8:11944" and row["digits"] == 5
    assert validate(_raw(city="dubai"))[1] == "not_abu_dhabi"
    assert validate(_raw(city="Sharjah"))[1] == "not_abu_dhabi"
    assert validate(_raw(code="@"))[1] == "category_hidden"
    assert validate(_raw(code="?"))[1] == "category_hidden"
    assert validate(_raw(code="AA"))[1] == "unknown_category"
    assert validate(_raw(code="24"))[1] == "unknown_category"
    assert validate(_raw(number="123456"))[1] == "bad_number"
    assert validate(_raw(number="01234"))[1] == "bad_number"
    assert validate(_raw(price=None))[1] == "bad_price"
    assert validate(_raw(price=None, call_for_price=True))[1] is None
    assert validate(_raw(price=5))[1] == "bad_price"


def test_validate_types():
    row, _ = validate(_raw(plate_type="classic", code=None, city="abu dhabi classic"))
    assert row["category"] == "classic" and row["plate_key"] == "classic:classic:11944"
    row, _ = validate(_raw(plate_type="motorcycle", code="1"))
    assert row["category"] == "motorcycle"
    row, _ = validate(_raw(code="50"))
    assert row["category"] == "50"
