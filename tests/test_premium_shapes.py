"""5-digit plates whose shape keeps selling at premium auctions are priced by the model from those sales, not by the
general-lot rule; plain-looking 5-digit plates keep the rule."""

from __future__ import annotations

from src import predict


def _shape(n: int) -> str:
    from src.features import pattern_signature

    return pattern_signature(str(n))


def test_a_shape_with_premium_history_is_priced_by_the_model():
    predict.load_artifacts()
    assert predict._shape_sales(_shape(33212)) >= predict.PREMIUM_SHAPE_MIN  # XXYZY sold at premium auctions
    est = predict.estimate_price(33212, "private", 12)
    assert est["premium"] is True and len(est["comps"]) > 0
    assert 15_000 <= est["mid"] <= 120_000  # those sales were tens of thousands, not a few thousand
    assert est["low"] <= est["mid"] <= est["high"]


def test_plain_five_digit_plates_keep_the_general_lot_rule():
    est = predict.estimate_price(35791, "private", 9)  # five different digits
    assert est["premium"] is False and est["mid"] < 15_000


def test_a_shape_with_no_premium_history_keeps_the_rule(monkeypatch):
    monkeypatch.setattr(predict, "PREMIUM_SHAPE_MIN", 10**9)
    predict._ESTIMATE_CACHE.clear()
    est = predict.estimate_price(33212, "private", 12)
    assert est["premium"] is False and est["mid"] < 15_000
    predict._ESTIMATE_CACHE.clear()
