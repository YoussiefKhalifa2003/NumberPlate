"""As-of pricing: flat when the trend is unclear, clamped factor, no negative months, season thin flag."""

import pandas as pd
import pytest

from src.predict import (
    ASOF_MAX_FACTOR,
    ASOF_MIN_FACTOR,
    ASOF_SEASON_THIN,
    as_of_estimate,
    parse_iso_date,
    predict_plate,
    season_context,
)

BASE = {"low": 80_000, "mid": 100_000, "high": 130_000}


def _sold(n: int = 30, month: int = 10, last: str = "2026-07-21") -> pd.DataFrame:
    dates = [pd.Timestamp(f"2025-{month:02d}-15")] * n
    dates[-1] = pd.Timestamp(last)
    return pd.DataFrame(
        {
            "plate_type": ["private"] * n,
            "n_digits": [4] * n,
            "sale_date": dates,
            "sale_value": [100_000 + i * 1_000 for i in range(n)],
        }
    )


def test_parse_iso_date_strict():
    assert str(parse_iso_date("2026-10-15").date()) == "2026-10-15"
    for bad in ("15/10/2026", "2026-13-01", "2026-02-30", "", None, "october"):
        with pytest.raises(ValueError):
            parse_iso_date(bad)


def test_flat_when_trend_unclear():
    out = as_of_estimate(BASE, {"direction": "unclear", "pct": None}, "private", 4, "2027-07-21", sold=_sold())
    assert out["basis"] == "flat"
    assert out["thin"] is True
    assert out["factor"] == 1.0
    assert out["mid"] == BASE["mid"]


def test_trend_compounds_per_year_and_is_clamped():
    up = as_of_estimate(BASE, {"direction": "up", "pct": 20.0, "n_recent": 40}, "private", 4, "2027-07-21", sold=_sold())
    assert up["basis"] == "trend"
    assert up["months_ahead"] == 12
    assert abs(up["factor"] - 1.2) < 1e-6
    assert up["mid"] > BASE["mid"]
    wild = as_of_estimate(BASE, {"direction": "up", "pct": 300.0, "n_recent": 40}, "private", 4, "2028-07-21", sold=_sold())
    assert wild["factor"] == ASOF_MAX_FACTOR
    crash = as_of_estimate(BASE, {"direction": "down", "pct": -90.0, "n_recent": 40}, "private", 4, "2028-07-21", sold=_sold())
    assert crash["factor"] == ASOF_MIN_FACTOR
    assert crash["low"] < crash["mid"] < crash["high"]


def test_months_ahead_never_negative():
    out = as_of_estimate(BASE, {"direction": "up", "pct": 20.0, "n_recent": 40}, "private", 4, "2025-01-01", sold=_sold())
    assert out["months_ahead"] == 0
    assert out["factor"] == 1.0
    assert out["mid"] == BASE["mid"]


def test_season_thin_flag_and_median():
    thin = season_context("private", 4, 10, sold=_sold(n=ASOF_SEASON_THIN - 1))
    assert thin["thin"] is True and thin["n"] == ASOF_SEASON_THIN - 2  # last row moved to July
    thick = season_context("private", 4, 10, sold=_sold(n=ASOF_SEASON_THIN + 5))
    assert thick["thin"] is False
    assert thick["median"] is not None
    none = season_context("private", 4, 3, sold=_sold())
    assert none["n"] == 0 and none["median"] is None and none["thin"] is True


def test_predict_plate_target_date_adds_as_of_and_signals():
    out = predict_plate("7777", "private", 17, target_date="2026-10-15")
    assert out["as_of"] is not None
    assert out["as_of"]["date"] == "2026-10-15"
    assert out["as_of"]["mid"] > 0
    assert set(out["signals"]) == {"sold", "stock", "calendar"}
    assert out["signals"]["calendar"]["date"] == "2026-10-15"
    plain = predict_plate("7777", "private", 17)
    assert plain["as_of"] is None
    assert plain["signals"]["calendar"] is None
    assert plain["mid"] == out["mid"]  # today's figure never moves with the date
    with pytest.raises(ValueError):
        predict_plate("7777", "private", 17, target_date="15/10/2026")
