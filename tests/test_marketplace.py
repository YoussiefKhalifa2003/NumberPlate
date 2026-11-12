"""Marketplace (read from PlateWatch): sources go to admins only, the marketplace price for Estimate, a feed that is
down says so, and the live relay strips sources too. PlateWatch itself is faked: these tests never need it running."""

import json

import pytest

from src import marketplace as mk

LISTED = {
    "plate_key": "private:2:7777",
    "plate_type": "private",
    "category": "2",
    "number": "7777",
    "family": "repdigit",
    "listings": [
        {"site": "xplate", "url": "https://xplate.com/x/1", "status": "active", "price": 1_500_000, "call_for_price": 0, "days_listed": 12, "views": 300},
        {"site": "licenseplate", "url": "https://licenseplate.ae/y/2", "status": "active", "price": 1_450_000, "call_for_price": 0, "days_listed": 30, "views": None},
    ],
    "events": [{"ts": "2026-11-10T10:00:00Z", "site": "xplate", "kind": "price", "old_value": 1_600_000, "new_value": 1_500_000}],
}
ROWS = [
    {"plate_key": f"private:{c}:{n}", "plate_type": "private", "category": str(c), "number": n, "price": p, "sites": ["xplate", "licenseplate"], "family": "repdigit"}
    for c, n, p in ((2, "1111", 1_200_000), (5, "3333", 1_400_000), (8, "9999", 1_900_000), (9, "4444", 300))  # 300: a typo, left out
]


class FakeFeed:
    """Answers the PlateWatch paths the desk calls."""

    def __init__(self, plates=None, detail=None, down=False):
        self.plates = plates if plates is not None else ROWS
        self.detail = detail or {}
        self.down = down
        self.calls = []

    def __call__(self, path, params=None, timeout=mk.TIMEOUT):
        self.calls.append((path, dict(params or {})))
        if self.down:
            raise mk.MarketDown("not running")
        if path.startswith("/api/plates/"):
            key = path[len("/api/plates/"):]
            return self.detail.get(key)
        if path == "/api/plates":
            rows = [r for r in self.plates if not (params or {}).get("category") or r["category"] == str(params["category"])]
            off, lim = int((params or {}).get("offset") or 0), int((params or {}).get("limit") or 60)
            return {"total": len(rows), "rows": rows[off : off + lim]}
        if path == "/api/summary":
            return {"plates": 14270, "new_today": 68, "price_changes_today": 2, "gone_today": 1, "by_type": {"private": 14208}, "by_site": {"xplate": {"active": 1958}}, "at": "2026-11-12T07:00:00Z"}
        if path == "/api/feed":
            return [{"id": 9, "ts": "2026-11-12T06:59:00Z", "site": "xplate", "kind": "price", "old_value": 90000, "new_value": 85000, "plate_key": "private:7:88266", "plate_type": "private", "category": "7", "number": "88266", "price": 85000, "url": "https://xplate.com/z"}]
        if path == "/api/agents":
            return [{"site": "xplate", "label": "xplate.com", "home": "https://xplate.com", "state": "sweep", "enabled": True, "next_quick": "2026-11-12T07:05:00Z"}]
        return None


@pytest.fixture(autouse=True)
def _fresh_cache():
    mk.clear_cache()  # each test brings its own fake feed
    yield
    mk.clear_cache()


@pytest.fixture
def feed(monkeypatch):
    f = FakeFeed(detail={"private:2:7777": LISTED})
    monkeypatch.setattr(mk, "_get", f)
    return f


def _no_sources(obj):
    """Nothing about where a listing came from, anywhere in what a non-admin receives."""
    text = json.dumps(obj)
    return not any(s in text for s in ("xplate", "licenseplate", "buyanycar", "autotraders", "https://"))


# ------------------------------------------------------------------------------------------- sources: admins only


def test_a_non_admin_never_receives_a_source(feed):
    assert _no_sources(mk.listings({"view": "forsale"}, admin=False))
    assert _no_sources(mk.feed(admin=False))
    assert _no_sources(mk.summary(admin=False))
    assert _no_sources(mk.status(admin=False))
    assert _no_sources(mk.plate("private:2:7777", admin=False))


def test_an_admin_sees_the_website_and_the_link(feed):
    row = mk.listings({"view": "forsale"}, admin=True)["rows"][0]
    assert [s["label"] for s in row["sources"]] == ["xplate.com", "licenseplate.ae"]
    detail = mk.plate("private:2:7777", admin=True)
    assert detail["listings"][0]["url"] == "https://xplate.com/x/1" and detail["listings"][0]["source"]["label"] == "xplate.com"
    assert mk.status(admin=True)["sources"][0]["label"] == "xplate.com"
    assert mk.summary(admin=True)["by_source"] == [{"site": "xplate", "label": "xplate.com", "for_sale": 1958}]


def test_the_live_relay_strips_sources_for_non_admins():
    raw = json.dumps({"site": "xplate", "url": "https://xplate.com/a", "plate_key": "private:5:12345", "plate_type": "private", "category": "5", "number": "12345", "price": 40000})
    plain = mk.relay_event("new", raw, admin=False)
    assert plain.startswith("event: new") and _no_sources(plain) and '"category_id": 5' in plain
    assert "xplate.com" in mk.relay_event("new", raw, admin=True)
    busy = mk.relay_event("agent", json.dumps({"site": "xplate", "state": "sweep", "action": "Full sweep"}), admin=False)
    assert busy.startswith("event: activity") and '"busy": true' in busy and _no_sources(busy)
    assert mk.relay_event("kept_out", "{}", admin=True) is None  # rejects stay inside PlateWatch


# ------------------------------------------------------------------------------------------- the marketplace price


def test_a_listed_plate_gives_its_own_asking_price(feed):
    p = mk.price_for("7777", "private", 2)
    assert p["exact"] == {"listed": True, "low": 1_450_000, "high": 1_500_000, "on_request": False, "listings": 2, "days_listed": 30}


def test_an_unlisted_plate_gives_what_similar_plates_ask(feed):
    p = mk.price_for("8888", "private", 7)
    sim = p["similar"]
    assert p["exact"] is None
    assert sim["basis"] == "any_category"  # category 7 has no repdigits listed: any category
    assert sim["n"] == 3 and sim["median"] == 1_400_000  # the AED 300 ask is left out
    assert sim["low"] <= sim["median"] <= sim["high"]
    ask = dict(feed.calls[-1][1])
    assert ask["family"] == "repdigit" and ask["digits"] == 4 and ask["type"] == "private"


def test_too_few_similar_plates_gives_no_price(monkeypatch):
    monkeypatch.setattr(mk, "_get", FakeFeed(plates=ROWS[:1]))
    sim = mk.price_for("2222", "private", 9)["similar"]
    assert sim["n"] == 1 and "median" not in sim


def test_a_plate_on_request_and_a_plate_that_has_gone(monkeypatch):
    hidden = {**LISTED, "listings": [{**LISTED["listings"][0], "price": None, "call_for_price": 1}]}
    gone = {**LISTED, "listings": [{**LISTED["listings"][0], "status": "gone", "gone_at": "2026-11-01T00:00:00Z"}]}
    monkeypatch.setattr(mk, "_get", FakeFeed(detail={"private:2:7777": hidden}))
    assert mk.price_for("7777", "private", 2)["exact"]["on_request"] is True
    monkeypatch.setattr(mk, "_get", FakeFeed(detail={"private:2:7777": gone}))
    ex = mk.price_for("7777", "private", 2)["exact"]
    assert ex == {"listed": False, "last_ask": 1_500_000, "gone_at": "2026-11-01T00:00:00Z"}


def test_classic_and_motorcycle_keys(feed):
    mk.price_for("333", "classic", None)
    assert feed.calls[0][0] == "/api/plates/classic:classic:333"
    mk.price_for("12", "motorcycle", None)
    assert any(c[0] == "/api/plates/motorcycle:motorcycle:12" for c in feed.calls)


def test_a_feed_that_is_down_says_so(monkeypatch):
    monkeypatch.setattr(mk, "_get", FakeFeed(down=True))
    assert mk.price_for("7777", "private", 2) == {"up": False}
    assert mk.summary(False) == {"up": False}
    assert mk.listings({}, False)["up"] is False
    assert mk.status(False) == {"up": False}


def test_pattern_families_match_platewatch():
    cases = {"7777": "repdigit", "1000": "round", "2025": "year", "12321": "palindrome", "1122": "paired", "1212": "alternating", "1234": "sequence", "4321": "sequence", "17772": "run", "38261": "other"}
    assert {n: mk.family_of(n) for n in cases} == cases


# ------------------------------------------------------------------------------------------- the desk's endpoints


def test_endpoints_strip_sources_for_a_non_admin(feed, monkeypatch):
    from fastapi.testclient import TestClient

    import app as appmod

    client = TestClient(appmod.app)
    monkeypatch.setattr(appmod, "_sees_sources", lambda request: False)
    for path in ("/api/market/listings", "/api/market/feed", "/api/market/summary", "/api/market/status", "/api/market/plate/private:2:7777"):
        r = client.get(path)
        assert r.status_code == 200 and _no_sources(r.json()), path
    monkeypatch.setattr(appmod, "_sees_sources", lambda request: True)
    assert "xplate.com" in client.get("/api/market/listings").text
    price = client.get("/api/market/price", params={"number": "7777", "plate_type": "private", "category_id": 2}).json()
    assert price["exact"]["low"] == 1_450_000
    assert client.get("/api/market/plate/private:9:12345").status_code == 404


def test_the_middle_ask_reads_every_similar_listing_not_just_the_first_page(monkeypatch):
    # 725 listings like 45545: the newest 500 ask 6,000 each, the older 225 ask 3,000 each
    many = [{"plate_key": f"private:5:{40000 + i}", "plate_type": "private", "category": "5", "number": str(40000 + i),
             "price": 6000 if i < 500 else 3000, "family": "other"} for i in range(725)]
    f = FakeFeed(plates=many)
    monkeypatch.setattr(mk, "_get", f)
    sim = mk.price_for("45545", "private", 5)["similar"]
    assert sim["n"] == 725 and sim["basis"] == "category"
    assert sim["median"] == 6000 and sim["low"] == 3000  # the older 225 count: the middle half reaches down to them
    pages = [c for c in f.calls if c[0] == "/api/plates"]
    assert [c[1]["offset"] for c in pages] == [0, 500]
    mk.price_for("45545", "private", 5)  # asked again within minutes: read from memory, not from PlateWatch
    assert len([c for c in f.calls if c[0] == "/api/plates"]) == 2
