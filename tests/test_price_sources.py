"""Your price: the marketplace model (learns from listings, retrains on news), the blend of the three sources,
and the endpoints. PlateWatch is faked and nothing is written to models/: these tests never need it running."""

from __future__ import annotations

import json
import math
import random

import pytest

from src import market_model as mm
from src import marketplace as mk
from src import price_sources as ps


def _rows(n_plain: int = 260, typo: bool = True) -> list[dict]:
    """Synthetic listings with clear rules: plain 5-digit plates ask ~3,000, two-digit 5-digit plates ~80,000,
    4-digit repdigits ~1.5 million (only three of them), plus one typo ask on a plain plate."""
    rnd = random.Random(11)
    rows = []

    def add(num: str, cat: int, price: float) -> None:
        rows.append({"plate_key": f"private:{cat}:{num}", "plate_type": "private", "category": str(cat), "number": num, "price": int(price)})

    seen = set()
    while len(rows) < n_plain:
        num = "".join(rnd.choice("123456789") for _ in range(5))
        if len(set(num)) < 4 or num in seen:
            continue
        seen.add(num)
        add(num, rnd.randint(5, 20), 3000 * math.exp(rnd.gauss(0, 0.12)))
    for a, b in ((4, 5), (2, 7), (3, 8), (1, 6), (6, 9), (2, 3), (5, 8), (1, 9), (4, 7), (3, 6)):
        for pat in ("XYYXY", "XXYXX", "XYXXY", "YXXYX", "XXYYX"):
            num = pat.replace("X", str(a)).replace("Y", str(b))
            add(num, rnd.randint(5, 20), 80_000 * math.exp(rnd.gauss(0, 0.12)))
    for d, cat in ((3, 2), (4, 20), (1, 9)):
        add(str(d) * 4, cat, 1_500_000)
    for i in range(40):  # some 4-digit plain plates so 4-digit plates have a length group
        num = f"{1000 + 37 * i:04d}"
        if len(set(num)) == 4:
            add(num, 10, 60_000 * math.exp(rnd.gauss(0, 0.1)))
    if typo:
        add("38261", 7, 5_850_000)  # a plain plate at millions: a typo
    return rows


@pytest.fixture()
def trained(tmp_path, monkeypatch):
    monkeypatch.setattr(mm, "MODEL_PATH", tmp_path / "market_model.joblib")
    monkeypatch.setattr(mm, "_distinction_map", lambda: {})
    mm.reset()
    art = mm.train(_rows(), event_id=41, save=False)
    yield art
    mm.reset()


# ------------------------------------------------------------------------------------------- the marketplace model


def test_the_model_learns_what_plates_like_it_ask(trained):
    plain = mm.value("35791", "private", 9)
    two = mm.value("45545", "private", 5)
    assert plain["state"] == "ok" and 1_500 <= plain["mid"] <= 6_000
    assert two["state"] == "ok" and 40_000 <= two["mid"] <= 160_000  # not lumped in with plain plates
    assert plain["low"] <= plain["mid"] <= plain["high"]
    assert plain["learned_from"] == trained["n_train"] and plain["n_like"] > 200


def test_a_typo_is_left_out_but_a_rare_plate_is_kept(trained):
    assert trained["n_left_out"] >= 1
    assert trained["support"].get("private:4:repdigit") == 3  # only three 4-digit repdigits, all kept
    assert trained["n_train"] + trained["n_left_out"] == trained["n_listings"]


def test_unknown_patterns_and_short_plates_are_thin(trained):
    assert mm.value("88888", "private", 1)["state"] == "thin"  # no 5-digit repdigit was ever listed
    assert mm.value("77", "private", 1)["state"] == "thin"
    assert mm.value("123", "classic", None)["state"] == "thin"
    assert mm.value("abc", "private", 5)["state"] == "bad"


def test_a_pattern_seen_only_a_few_times_gets_a_wider_range(trained):
    rare = mm.value("7777", "private", 3)
    common = mm.value("35791", "private", 9)
    assert rare["state"] == "ok" and rare["n_like"] == 3
    width = lambda v: math.log(v["high"] / v["low"])  # noqa: E731
    assert width(rare) > 2 * width(common)


def test_no_model_yet(tmp_path, monkeypatch):
    monkeypatch.setattr(mm, "MODEL_PATH", tmp_path / "none.joblib")
    mm.reset()
    assert mm.value("35791", "private", 9) == {"state": "none"}


def test_too_few_listings_to_learn(monkeypatch):
    monkeypatch.setattr(mm, "_distinction_map", lambda: {})
    with pytest.raises(mm.TooFewListings):
        mm.train(_rows()[:50], save=False)


def test_the_model_is_saved_and_read_back(tmp_path, monkeypatch):
    monkeypatch.setattr(mm, "MODEL_PATH", tmp_path / "market_model.joblib")
    monkeypatch.setattr(mm, "_distinction_map", lambda: {})
    mm.reset()
    mm.train(_rows(), event_id=7)
    first = mm.value("35791", "private", 9)
    mm.reset()  # a fresh desk: reads the file
    assert mm.current()["event_id"] == 7 and mm.value("35791", "private", 9)["mid"] == first["mid"]
    mm.reset()


# ------------------------------------------------------------------------------------------- retraining on news


class Feed:
    def __init__(self, rows, event_id=100, down=False):
        self.rows, self.event_id, self.down, self.plate_reads = rows, event_id, down, 0

    def __call__(self, path, params=None, timeout=mk.TIMEOUT):
        if self.down:
            raise mk.MarketDown("not running")
        if path == "/api/feed":
            return [{"id": self.event_id, "kind": "new"}]
        if path == "/api/plates":
            self.plate_reads += 1
            off, lim = int(params["offset"]), int(params["limit"])
            return {"total": len(self.rows), "rows": self.rows[off : off + lim]}
        return None


def test_the_trainer_retrains_when_listings_change(tmp_path, monkeypatch):
    monkeypatch.setattr(mm, "MODEL_PATH", tmp_path / "market_model.joblib")
    monkeypatch.setattr(mm, "_distinction_map", lambda: {})
    monkeypatch.setattr(mm, "RETRAIN_GAP_S", 0)
    mm.reset()
    feed = Feed(_rows())
    monkeypatch.setattr(mk, "_get", feed)
    t = mm.Trainer()
    assert t.tick() is True and mm.current()["event_id"] == 100  # no model yet: learn
    assert feed.plate_reads >= 1
    assert t.tick() is False  # nothing new
    feed.event_id = 101
    assert t.tick() is True and mm.current()["event_id"] == 101  # a plate was listed or re-priced
    feed.down = True
    assert t.tick() is False and t.status()["state"] == "waiting"  # PlateWatch down: keep the last model
    assert mm.value("35791", "private", 9)["state"] == "ok"
    mm.reset()


def test_retraining_waits_for_the_gap_but_not_forever(trained, monkeypatch):
    t = mm.Trainer()
    assert not t.due(41)  # same news, just trained
    assert not t.due(42)  # news, but trained moments ago (gap is 10 minutes)
    trained["trained_ts"] -= mm.RETRAIN_GAP_S + 1
    assert t.due(42) and not t.due(41)
    trained["trained_ts"] -= mm.REFRESH_S
    assert t.due(41)  # hours old: refresh anyway


def test_the_trainer_stays_off_when_told(monkeypatch):
    monkeypatch.setenv("MARKET_MODEL_TRAINER", "off")
    t = mm.Trainer()
    t.start()
    assert t._thread is None


# ------------------------------------------------------------------------------------------- the blend


def _p(mid, low, high, trust=1.0):
    return {"mid": mid, "low": low, "high": high, "trust": trust}


def test_one_source_is_its_own_price():
    assert ps.blend([_p(100_000, 80_000, 130_000)]) == {"mid": 100_000, "low": 80_000, "high": 130_000}
    assert ps.blend([]) is None


def test_equal_sources_meet_in_the_middle_of_the_log_not_the_median():
    a, b = _p(100_000, 70_000, 140_000), _p(400_000, 280_000, 560_000)
    out = ps.blend([a, b])
    assert out["mid"] == 200_000  # weighted geometric mean of 100k and 400k with equal weights
    assert a["weight"] == b["weight"] == 0.5


def test_the_surer_source_counts_more():
    narrow, wide = _p(100_000, 95_000, 105_000), _p(200_000, 100_000, 400_000)
    out = ps.blend([narrow, wide])
    assert narrow["weight"] > 0.9 and out["mid"] < 110_000
    trusted, doubted = _p(100_000, 80_000, 125_000, 1.0), _p(200_000, 160_000, 250_000, 0.25)
    ps.blend([trusted, doubted])
    assert trusted["weight"] == pytest.approx(0.8, abs=0.01)


def test_the_range_widens_when_sources_disagree():
    close = ps.blend([_p(100_000, 80_000, 125_000), _p(110_000, 88_000, 137_000)])
    apart = ps.blend([_p(100_000, 80_000, 125_000), _p(400_000, 320_000, 500_000)])
    assert close["low"] >= 78_000 and close["high"] <= 140_000
    assert apart["low"] <= 100_000 and apart["high"] >= 400_000
    assert apart["low"] <= apart["mid"] <= apart["high"]


# ------------------------------------------------------------------------------------------- the three sources


LISTED = {
    "plate_key": "private:9:35791",
    "listings": [{"site": "xplate", "url": "https://xplate.com/x/1", "status": "active", "price": 3_900, "call_for_price": 0, "days_listed": 4}],
}


class Detail:
    def __init__(self, detail=None, down=False):
        self.detail, self.down = detail or {}, down

    def __call__(self, path, params=None, timeout=mk.TIMEOUT):
        if self.down:
            raise mk.MarketDown("not running")
        if path.startswith("/api/plates/"):
            return self.detail.get(path[len("/api/plates/"):])
        return None


def test_a_listed_plate_counts_its_own_ask(trained, monkeypatch):
    monkeypatch.setattr(mk, "_get", Detail({"private:9:35791": LISTED}))
    part = ps.market_part("35791", "private", 9)
    assert part["state"] == "ok" and part["basis"] == "listed" and part["mid"] == 3_900
    assert part["listed"]["asks"] == [3_900] and part["similar"]["mid"] > 0 and part["live"] is True


def test_a_wild_ask_is_shown_but_not_counted(trained, monkeypatch):
    wild = {**LISTED, "listings": [{**LISTED["listings"][0], "price": 95_000}]}
    monkeypatch.setattr(mk, "_get", Detail({"private:9:35791": wild}))
    part = ps.market_part("35791", "private", 9)
    assert part["ask_far"] is True and part["basis"] == "similar" and part["listed"]["low"] == 95_000
    assert part["mid"] < 10_000


def test_platewatch_down_still_prices_from_the_model(trained, monkeypatch):
    monkeypatch.setattr(mk, "_get", Detail(down=True))
    part = ps.market_part("35791", "private", 9)
    assert part["state"] == "ok" and part["live"] is False and part["basis"] == "similar"


def test_no_model_and_platewatch_down(tmp_path, monkeypatch):
    monkeypatch.setattr(mm, "MODEL_PATH", tmp_path / "none.joblib")
    mm.reset()
    monkeypatch.setattr(mk, "_get", Detail(down=True))
    assert ps.market_part("35791", "private", 9)["state"] == "down"
    monkeypatch.setattr(mk, "_get", Detail())
    assert ps.market_part("35791", "private", 9)["state"] == "thin"


EST = {"plate": "35791", "plate_type": "private", "category_id": 9, "mid": 2_800, "low": 2_000, "high": 4_200, "confidence": "low", "market": "general", "n_comps": 0, "sold_history": []}


def test_your_price_from_three_sources(trained, monkeypatch):
    monkeypatch.setattr(mk, "_get", Detail({"private:9:35791": LISTED}))
    out = ps.for_plate("35791", "private", 9, est=dict(EST))
    assert [s["key"] for s in out["sources"]] == ["model", "market", "social"]
    model, market, social = out["sources"]
    assert social == {"key": "social", "state": "pending", "weight": 0.0}
    assert out["used"] == 2 and out["total"] == 3
    assert model["weight"] + market["weight"] == pytest.approx(1.0, abs=0.002)
    assert market["weight"] > model["weight"]  # thousands of listings like it beat the general-lot rule
    p = out["price"]
    assert min(2_800, 3_900) <= p["mid"] <= max(2_800, 3_900) and p["low"] <= p["mid"] <= p["high"]
    assert out["agree"]["close"] is False or out["agree"]["ratio"] <= ps.CLOSE
    text = json.dumps(out)
    assert not any(s in text for s in ("xplate", "licenseplate", "https://", "trust", "sigma"))


def test_your_price_is_the_model_alone_when_the_market_has_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(mm, "MODEL_PATH", tmp_path / "none.joblib")
    mm.reset()
    monkeypatch.setattr(mk, "_get", Detail())
    out = ps.for_plate("35791", "private", 9, est=dict(EST))
    assert out["price"] == {"mid": 2_800, "low": 2_000, "high": 4_200}
    assert out["used"] == 1 and out["sources"][0]["weight"] == 1.0 and out["agree"] is None


# ------------------------------------------------------------------------------------------- the endpoints


def test_the_price_sources_endpoint(trained, monkeypatch):
    from fastapi.testclient import TestClient

    import app as appmod

    monkeypatch.setattr(mk, "_get", Detail())
    client = TestClient(appmod.app)
    r = client.get("/api/price/sources", params={"number": "35791", "plate_type": "private", "category_id": 9})
    assert r.status_code == 200
    body = r.json()
    assert body["plate"] == "35791" and body["price"]["mid"] > 0 and len(body["sources"]) == 3
    assert body["sources"][0]["mid"] == appmod.predict_plate(35791, "private", 9)["mid"]  # the slip's own figure
    assert client.get("/api/price/sources", params={"number": "35791", "plate_type": "private"}).status_code == 400
    assert client.get("/api/price/sources", params={"number": "12a", "plate_type": "private", "category_id": 9}).status_code == 400
    assert client.get("/api/price/sources", params={"number": "123", "plate_type": "boat"}).status_code == 400
    classic = client.get("/api/price/sources", params={"number": "123", "plate_type": "classic"})
    assert classic.status_code == 200 and classic.json()["plate_type"] == "classic"
    model = client.get("/api/market/model").json()
    assert model["model"]["n_train"] == trained["n_train"] and "accuracy" in model["model"]


# ------------------------------------------------------------------------------------------- Plate AI


class _Rules:
    handles_uncovered = False

    def plan(self, messages, schema):  # never called: the rules read every turn here
        return {"reply": "", "actions": []}


def _ai(text, tab="value", lang="en", **ui):
    from src.assistant.schema import ChatIn
    from src.assistant.service import chat

    return chat(ChatIn(messages=[{"role": "user", "content": text}], ui_state={"tab": tab, **ui}, lang=lang), _Rules())


_YOUR = {
    "mid": 1_500_000, "low": 1_200_000, "high": 1_900_000, "used": 2, "total": 3,
    "sources": [{"key": "model", "state": "ok", "mid": 1_650_000, "weight": 0.7}, {"key": "market", "state": "ok", "mid": 1_250_000, "weight": 0.3}],
}
_SHOWN = {"plate": "7777", "plate_type": "private", "category_id": 8, "mid": 1_650_000, "low": 1_100_000, "high": 2_300_000, "status": "ok"}


@pytest.mark.parametrize("lang,text,word", [("en", "is 2 million ok?", "your price"), ("ar", "هل مليونين معقول؟", "نطاق سعرك")])
def test_plate_ai_weighs_a_price_against_your_price(lang, text, word):
    est = {"plate": "7777", "plate_type": "private", "category_id": 8, "target_date": None, "last": {**_SHOWN, "your": _YOUR}}
    p = _ai(text, lang=lang, estimate=est)
    card = p.cards[0]
    assert card["verdict"] == "above"  # above your range (1.9m), though inside our model's own (2.3m)
    assert card["high"] == 1_900_000 and card["your"]["used"] == 2
    assert word in p.reply.lower() and "1,900,000" in p.reply


def test_plate_ai_keeps_our_model_when_the_marketplace_has_nothing():
    est = {"plate": "7777", "plate_type": "private", "category_id": 8, "target_date": None, "last": {**_SHOWN, "your": {**_YOUR, "used": 1}}}
    p = _ai("is 2 million ok?", estimate=est)
    assert p.cards[0]["verdict"] == "inside" and "estimate's range" in p.reply and "your" not in p.cards[0]


def test_plate_ai_says_your_price_with_its_sources():
    from src.assistant.service import _your_price_line

    line = _your_price_line("en", "7777", _YOUR)
    assert line.startswith("7777: your price is about") and "Our model says" in line and "marketplace" in line and "pending" in line
    assert "سعرك" in _your_price_line("ar", "7777", _YOUR)
    assert _your_price_line("en", "7777", {**_YOUR, "used": 1}) is None


def test_the_estimate_tool_carries_your_price():
    from src.assistant.data_tools import estimate

    out = estimate(number="7777", plate_type="private", category_id=8)
    your = out["your"]
    assert your["used"] == 1 and your["mid"] == out["mid"]  # tests never reach PlateWatch: our model alone
    assert [s["key"] for s in your["sources"]] == ["model", "market", "social"]
