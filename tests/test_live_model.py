"""Our model kept current (src/live_model.py): retrained on the auction history with the marketplace's reading as
an input, checked on the latest sales it did not see, used by every estimate, with a fallback to the plain auction
model, and the live data view it writes for Excel. The marketplace model is trained here on synthetic listings;
nothing is written to models/ or data/."""

from __future__ import annotations

import csv

import pytest

from src import live_model as lm
from src import market_model as mm
from src import predict

from test_price_sources import _rows  # noqa: E402 (tests/ is on the path, not a package)


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    out = tmp_path_factory.mktemp("live")
    mp = pytest.MonkeyPatch()
    mp.setattr(mm, "MODEL_PATH", out / "market_model.joblib")
    mp.setattr(mm, "_distinction_map", lambda: {})
    mp.setattr(lm, "LIVE_PATH", out / "plate_model_live.joblib")
    mp.setattr(lm, "LIVE_DIR", out / "data")
    mm.reset()
    rows = _rows()
    mm.train(rows, event_id=1, save=False)
    art = lm.train(rows, save=True)
    yield {"art": art, "dir": out, "rows": rows}
    predict._ART = predict._BASE_ART  # back to the plain auction model for the other tests
    predict._ESTIMATE_CACHE.clear()
    mm.reset()
    mp.undo()


def test_our_model_learns_with_the_market_input(live):
    art = live["art"]
    assert art["features"][-1] == "mkt" and set(art["models"]) >= {"all", "d3", "d4", "d5"}
    info = art["live"]
    assert info["n_sales"] > 5000 and info["n_listings"] == mm.current()["n_train"]
    check = info["check"]
    assert {"with_market", "history_only"} <= set(check)
    for c in check.values():
        assert c["n"] >= lm.MIN_TEST and 0 < c["within_25"] <= 1 and c["typical_miss"] > 0
    assert art["market"]["trained_at"] == mm.current()["trained_at"]  # it keeps the marketplace model it learnt with


def test_every_estimate_uses_it(live):
    assert predict.live_info()["trained_at"] == live["art"]["live"]["trained_at"]
    row, feats = predict._feature_row(7777, "private", 8, predict._ART)
    assert "mkt" in row.columns and feats["mkt"] == pytest.approx(mm.reading(7777, "private", 8, art=live["art"]["market"]))
    est = predict.estimate_price(7777, "private", 8)
    assert est["low"] <= est["mid"] <= est["high"] and est["mid"] > 100_000


def test_with_no_reading_the_plain_auction_model_prices_it(live, monkeypatch):
    monkeypatch.setattr(mm, "reading", lambda *a, **k: None)
    row, _ = predict._feature_row(7777, "private", 8, predict._ART)
    assert "mkt" not in row.columns
    plain = predict._predict_quantiles(row, predict._ART, 4)
    base = predict._predict_quantiles(row, predict._BASE_ART, 4)
    assert plain == base


def test_the_live_data_view_for_excel(live):
    data = live["dir"] / "data" / "plates_live_data.csv"
    facts = live["dir"] / "data" / "plates_live_model.csv"
    with data.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert list(rows[0]) == ["Source", "Plate", "Kind", "Category", "Digits", "Price (AED)", "Price is", "Date", "Market reading (AED)"]
    sources = {r["Source"] for r in rows}
    assert sources == {"Auction history", "Marketplace listing"}
    assert all(r["Category"] for r in rows) and all(int(r["Market reading (AED)"]) > 0 for r in rows[:50])
    with facts.open(encoding="utf-8-sig") as f:
        what = [r["What"] for r in csv.DictReader(f)]
    assert "Our model last learnt" in what and "Within 25% of the real sale, with the market" in what


def test_it_is_saved_and_read_back(live, monkeypatch):
    saved = lm.load_saved()
    assert saved is not None and saved["live"]["trained_at"] == live["art"]["live"]["trained_at"]
    monkeypatch.setattr(lm, "LIVE_PATH", live["dir"] / "missing.joblib")
    assert lm.load_saved() is None


def test_a_retrain_waits_for_news(live, monkeypatch):
    art_m = mm.current()
    assert not lm.due(art_m)  # just trained with this marketplace model and these sales
    newer = {**art_m, "trained_at": "2099-01-01T00:00:00Z"}
    assert not lm.due(newer)  # news, but within LIVE_GAP_S
    monkeypatch.setattr(lm, "LIVE_GAP_S", 0)
    assert lm.due(newer)
    assert not lm.due(None)  # no marketplace model: nothing to learn with


def test_the_admin_sees_how_it_checks_out(live, monkeypatch):
    from fastapi.testclient import TestClient

    import app as appmod

    client = TestClient(appmod.app)
    assert client.get("/api/model/live").status_code in (401, 403)  # nobody but an admin
    monkeypatch.setattr(appmod, "_need_admin", lambda request: {"role": "admin"})
    body = client.get("/api/model/live").json()
    assert body["model"]["check"]["with_market"]["n"] >= lm.MIN_TEST
