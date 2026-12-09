import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from conftest import fixture_text

from platewatch.agents import autotraders, buyanycar, licenseplate, luxuryplates, xplate
from platewatch.agents.base import NeedsFix, RunContext
from platewatch.events import EventBus
from platewatch.fetch import Response
from platewatch.models import validate


def _valid(raws):
    good, bad = [], []
    for r in raws:
        row, reason = validate(r)
        (good if row else bad).append(row or (r, reason))
    return good, bad


def test_licenseplate_list_page():
    cards = licenseplate.parse_cards(fixture_text("lp_list.html"))
    assert len(cards) == 15
    by_id = {c.site_id: c for c in cards}
    c = by_id["158247"]
    assert (c.code, c.number, c.price) == ("17", "77017", 55000)
    assert c.bumped_at is not None
    good, bad = _valid(cards)
    assert len(good) == 12  # three cards hide the category ("@")
    assert all(reason == "category_hidden" for _, reason in bad)
    info = licenseplate.page_info(fixture_text("lp_list.html"))
    assert info["total"] == 14464 and info["last_page"] == 965


def test_licenseplate_list_date_and_premium():
    cards = licenseplate.parse_cards(fixture_text("lp_list.html"))
    first = cards[0]
    assert first.site_id == "157677"
    assert first.listed_at is not None and first.listed_at.year == 2026
    assert first.featured is True


def test_licenseplate_livewire_page():
    data = json.loads(fixture_text("lp_livewire_p2.json"))
    html = data["components"][0]["effects"]["html"]
    cards = licenseplate.parse_cards(html)
    assert len(cards) == 15
    assert len({c.site_id for c in cards}) == 15


def test_licenseplate_classic():
    cards = licenseplate.parse_cards(fixture_text("lp_classic.html"), "classic")
    assert len(cards) == 2
    good, _ = _valid(cards)
    assert {g["plate_type"] for g in good} == {"classic"}
    assert {g["number"] for g in good} == {"99899", "4488"}


def test_xplate_list():
    cards = xplate.parse_cards(fixture_text("xp_list.html"))
    assert len(cards) == 45
    c = next(c for c in cards if c.number == "20120")
    assert (c.code, c.price, c.views) == ("2", 75000, 16800)
    call = [c for c in cards if c.call_for_price]
    assert call and call[0].price is None
    good, bad = _valid(cards)
    assert len(good) == 45 and not bad
    page2 = xplate.parse_cards(fixture_text("xp_page2.html"))
    assert len(page2) == 48
    assert not ({c.site_id for c in cards} & {c.site_id for c in page2})


def test_autotraders_list():
    cards = autotraders.parse_cards(fixture_text("at_list.html"))
    assert len(cards) == 24  # 24 listings ...
    good, bad = _valid(cards)
    assert len({g["plate_key"] for g in good}) == 22  # ... of 22 plates: two plates are listed twice
    assert not bad
    c = next(c for c in cards if c.number == "1161")
    assert (c.code, c.price, c.featured) == ("9", 275000, True)
    assert c.listed_at is not None and c.listed_at.year == 2026
    assert autotraders.last_page(fixture_text("at_list.html")) >= 2
    assert autotraders.parse_cards(fixture_text("at_bike.html"), "motorcycle") == []


def test_buyanycar_hits():
    hits, total = buyanycar.parse_hits(fixture_text("bac_list.html"))
    assert len(hits) == 24 and total == 47
    raws = [buyanycar.hit_to_raw(h) for h in hits]
    good, bad = _valid(raws)
    assert len(good) == 23
    assert bad[0][1] == "category_hidden" and bad[0][0].number == "31999"
    first = next(r for r in raws if r.number == "14420")
    assert first.code == "7" and first.price == 10000 and first.listed_at.year == 2025


def test_buyanycar_detail():
    obj = buyanycar.parse_detail(fixture_text("bac_detail.html"), "5556f5065739f91f-571560")
    assert obj and obj["plate_number"] == 14420 and obj["city"] == "Abu Dhabi"
    assert buyanycar.parse_detail(fixture_text("bac_missing.html"), "0000000000000000-1") is None
    assert buyanycar.parse_detail(fixture_text("bac_detail.html"), "someone-else-1") is None


def test_xplate_classic_hidden_prices_and_times():
    cards = xplate.parse_cards(fixture_text("xp_classic.html"), "classic")
    assert len(cards) == 48
    good, bad = _valid(cards)
    assert not bad, bad[:3]
    assert {g["plate_type"] for g in good} == {"classic"}
    hidden = [c for c in cards if c.call_for_price]
    assert hidden and all(c.price is None for c in hidden)
    assert any(c.bumped_at is not None for c in cards)


def test_licenseplate_price_on_request_beats_dummy_price():
    card = (
        '<div wire:key="plate-57119"><a href="https://licenseplate.ae/license-plates/57119-abu-dhabi-11-10156" class="block">'
        '<img alt="UAE License Plate Abu Dhabi 11 10156"></a>'
        '<div class="text-base lg:text-xl font-bold text-red-600"> Price on Request </div>'
        '<div x-data="{ price: \'AED 5\' }">AED 5</div></div>'
    )
    [c] = licenseplate.parse_cards(card)
    assert c.price is None and c.call_for_price is True
    row, reason = validate(c)
    assert reason is None and row["call_for_price"] == 1


# ---------- luxuryplates.ae (fixtures: every seller phone scrubbed to 971500000000) ----------

LX = "https://luxuryplates.ae/"


def test_luxuryplates_list_page():
    page = fixture_text("lx_list.html")
    now = datetime(2026, 11, 25, 6, 0, tzinfo=timezone.utc)
    cards = luxuryplates.parse_cards(page, now=now)
    assert len(cards) == 6 == luxuryplates.plates_on(page)  # the page's CSS also says .plate-number
    c = next(c for c in cards if c.number == "2040")
    assert (c.site_id, c.code, c.price, c.views) == ("abu-dhabi/2-2040", "2", 56000, 823)
    assert c.url == LX + "abu-dhabi/digit-4/2-2040"
    # "1 day ago" is an approximate re-post time (like xplate's), never the listing date
    assert c.bumped_at == now - timedelta(days=1) and c.listed_at is None
    good, bad = _valid(cards)
    assert len(good) == 6 and not bad and {g["plate_type"] for g in good} == {"private"}
    assert next(g for g in good if g["number"] == "56868")["price"] == 37000
    assert luxuryplates.next_page(page) == 2
    assert not any("971500000000" in repr(c) for c in cards)  # the seller's phone is never read


def test_luxuryplates_no_code_and_masked_slugs_are_kept_out():
    page = fixture_text("lx_last.html")
    cards = luxuryplates.parse_cards(page)
    by_id = {c.site_id: c for c in cards}
    good, bad = _valid(cards)
    reasons = {raw.site_id: reason for raw, reason in bad}
    assert reasons == {
        "abu-dhabi/no-code-12333": "category_hidden",
        "abu-dhabi/no-code-69000": "category_hidden",  # no category shown
        "abu-dhabi/7-5x": "bad_number",  # digits masked by the seller
    }
    assert by_id["abu-dhabi/no-code-69000"].price == 350000 and by_id["abu-dhabi/no-code-12333"].price == 400000
    masked = by_id["abu-dhabi/7-5x"]
    assert (masked.code, masked.number, masked.price, masked.call_for_price) == ("7", "5x", None, True)
    assert len(good) == 3
    assert luxuryplates.next_page(page) is None  # the last page has no "›"
    empty = fixture_text("lx_empty.html")
    assert "plate-number" in empty and luxuryplates.parse_cards(empty) == [] and luxuryplates.plates_on(empty) == 0


def test_luxuryplates_classic():
    cards = luxuryplates.parse_cards(fixture_text("lx_classic.html"), "classic")
    assert len(cards) == 5  # six cards: one plate is posted twice under the same link
    good, bad = _valid(cards)
    assert not bad and {g["plate_type"] for g in good} == {"classic"}
    assert {g["number"] for g in good} == {"1234", "700", "6000", "223", "132"}
    assert next(g for g in good if g["number"] == "223")["price"] == 220000
    assert {c.extra["classic_code"] for c in cards} == {"", "NOC"}


class _Pages:
    """Stands in for the Fetcher: answers from saved pages, remembers what was asked."""

    def __init__(self, pages: dict):
        self.pages = pages
        self.asked: list[str] = []
        self.requests = self.bytes = 0
        self.delay = 5

    def get(self, url, *, headers=None):
        self.asked.append(url)
        text = self.pages.get(url)
        return Response(status=200 if text is not None else 404, text=text or "", url=url, seconds=0.0)


def _lx_agent(pages: dict):
    agent = luxuryplates.LuxuryPlatesAgent(SimpleNamespace(bus=EventBus()))
    agent.fetcher = _Pages(pages)
    return agent


def test_luxuryplates_quick_look_and_sweep(fresh_db):
    empty = fixture_text("lx_empty.html")
    agent = _lx_agent({
        LX + "abu-dhabi": fixture_text("lx_list.html"),  # links on to page 2
        LX + "abu-dhabi/page/2": fixture_text("lx_last.html"),  # no "›": the last page
        LX + "abu-dhabi/page/3": empty,
        LX + "abu-dhabi-classic": fixture_text("lx_classic.html").replace('rel="next"', ""),  # a single page
        LX + "abu-dhabi-classic/page/2": empty,
    })
    quick = RunContext(mode="quick")
    agent.quick(quick)
    assert agent.fetcher.asked == [LX + "abu-dhabi", LX + "abu-dhabi-classic"]
    assert quick.seen == 11
    agent.fetcher.asked.clear()
    ctx = RunContext(mode="sweep")
    agent.sweep(ctx)
    assert agent.fetcher.asked == [LX + "abu-dhabi", LX + "abu-dhabi/page/2", LX + "abu-dhabi/page/3",
                                   LX + "abu-dhabi-classic", LX + "abu-dhabi-classic/page/2"]
    assert ctx.complete and ctx.seen == 14 and ctx.rejected == 3
    assert {r["reason"] for r in fresh_db.rejects()} == {"category_hidden", "bad_number"}
    assert fresh_db.summary()["by_site"]["luxuryplates"]["active"] == 14


def test_luxuryplates_sweep_stops_when_the_pages_stop_making_sense(fresh_db):
    # page 1 links to page 2, yet page 2 is empty: something changed, so nothing may be marked gone
    agent = _lx_agent({LX + "abu-dhabi": fixture_text("lx_list.html"), LX + "abu-dhabi/page/2": fixture_text("lx_empty.html")})
    ctx = RunContext(mode="sweep")
    with pytest.raises(NeedsFix):
        agent.sweep(ctx)
    assert not ctx.complete
    # the site ignores the page number and sends page 1 again
    agent = _lx_agent({LX + "abu-dhabi": fixture_text("lx_list.html"), LX + "abu-dhabi/page/2": fixture_text("lx_list.html")})
    with pytest.raises(NeedsFix):
        agent.sweep(RunContext(mode="sweep"))
    # plates on the page but none readable
    broken = fixture_text("lx_list.html").replace("data-url=", "data-link=")
    with pytest.raises(NeedsFix):
        _lx_agent({LX + "abu-dhabi": broken}).quick(RunContext(mode="quick"))
