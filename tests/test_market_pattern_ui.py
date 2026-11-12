"""Analysis digit/pattern cards. Needs the desk on :8766."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

import pytest

BASE = "http://127.0.0.1:8766"


def _desk_up() -> bool:
    try:
        with urllib.request.urlopen(BASE + "/app", timeout=2) as res:
            return res.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


pytest.importorskip("playwright")

if not _desk_up():
    pytest.skip("desk is not running on :8766", allow_module_level=True)


def _desk_open() -> bool:
    """These walkthroughs switch roles with X-Mulkiya-Role, so they need a desk started with PLATE_AUTH=off."""
    import json as _json

    try:
        with urllib.request.urlopen(BASE + "/api/auth/status", timeout=2) as res:
            return not _json.load(res).get("enabled", False)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return True


if not _desk_open():
    pytest.skip("desk on :8766 requires sign-in; start it with PLATE_AUTH=off to run UI walkthroughs", allow_module_level=True)


def _open_market(page, lang: str = "en"):
    sess = json.dumps({"name": "Analyst", "role": "evaluator", "method": "demo"})
    page.goto(BASE + "/signin", wait_until="domcontentloaded")
    page.evaluate(
        """([sess, lang]) => {
          localStorage.setItem('plate-session', sess);
          localStorage.setItem('plate-lang', lang);
        }""",
        [sess, lang],
    )
    page.goto(BASE + "/app", wait_until="domcontentloaded")
    page.wait_for_selector('[data-tab="market"]', timeout=20000)
    page.locator('[data-tab="market"]').click()
    page.wait_for_selector("#chart-digits .plate-stat", timeout=30000)
    page.wait_for_selector("#chart-patterns .plate-stat", timeout=30000)


def test_pattern_click_keeps_digit_cards_and_shows_sales():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        _open_market(page, "en")
        before = page.locator("#chart-digits .plate-stat").count()
        assert before >= 2
        page.locator('#chart-patterns [data-pat="round"]').click()
        page.wait_for_function(
            """(n) => document.querySelectorAll('#chart-digits .plate-stat').length === n""",
            arg=before,
            timeout=20000,
        )
        assert page.locator("#chart-digits .plate-stat").count() == before
        sales = page.locator("#chart-patterns .plate-stat em").first.inner_text()
        assert "sales" in sales.lower()
        page.locator("#chart-digits .plate-stat").first.click()
        page.wait_for_selector("#chart-digits .plate-stat.is-on .plate-range", timeout=20000)
        rng = page.locator("#chart-digits .plate-stat.is-on .plate-range").inner_text()
        assert "Highest" in rng and "Lowest" in rng
        sales_line = page.locator("#chart-digits .plate-stat.is-on em").inner_text()
        assert "sales" in sales_line.lower()
        browser.close()


def test_pattern_and_digit_cards_arabic():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        _open_market(page, "ar")
        before = page.locator("#chart-digits .plate-stat").count()
        page.locator('#chart-patterns [data-pat="paired"]').click()
        page.wait_for_function(
            """(n) => document.querySelectorAll('#chart-digits .plate-stat').length === n""",
            arg=before,
            timeout=20000,
        )
        assert page.locator("#chart-digits .plate-stat").count() == before
        page.locator("#chart-digits .plate-stat").first.click()
        page.wait_for_selector("#chart-digits .plate-stat.is-on .plate-range", timeout=20000)
        rng = page.locator("#chart-digits .plate-stat.is-on .plate-range").inner_text()
        assert "الأعلى" in rng and "الأدنى" in rng
        browser.close()


def test_highest_sales_fill_and_pattern_lead_is_plain():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 980})
        _open_market(page, "en")
        page.locator("#top-sales").scroll_into_view_if_needed()
        page.wait_for_function(
            """() => document.querySelectorAll('#top-sales-list .top-row').length === 16""",
            timeout=20000,
        )
        assert page.locator("#top-sales-list .top-row").count() == 16
        lead = page.locator("#pattern-lead").inner_text()
        assert "About how much extra this look sold for" in lead
        assert "The count is how many sales" not in lead
        top = page.locator("#top-sales").bounding_box()
        listing = page.locator("#top-sales-list").bounding_box()
        assert top and listing
        assert top["height"] < listing["height"] + 140
        _open_market(page, "ar")
        page.wait_for_selector("#pattern-lead", timeout=20000)
        ar_lead = page.locator("#pattern-lead").inner_text()
        assert "حوالي كم زيادة" in ar_lead
        assert "العدد هو عدد المبيعات" not in ar_lead
        assert page.locator("#top-sales-list .top-row").count() == 16
        browser.close()


def test_paired_and_alternating_are_separate_cards():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        _open_market(page, "en")
        paired = page.locator('#chart-patterns [data-pat="paired"]')
        alt = page.locator('#chart-patterns [data-pat="alternating"]')
        combo = page.locator('#chart-patterns [data-pat="combination"]')
        paired.wait_for(timeout=20000)
        alt.wait_for(timeout=20000)
        combo.wait_for(timeout=20000)
        paired_label = paired.locator(".plate-kicker").inner_text()
        alt_label = alt.locator(".plate-kicker").inner_text()
        combo_label = combo.locator(".plate-kicker").inner_text()
        assert "Paired (XXYY)" in paired_label
        assert "XYXY" not in paired_label
        assert "Alternating (XYXY)" in alt_label
        assert "XXYY" not in alt_label
        assert "Meaningful numbers" in combo_label
        assert "Combination" not in combo_label
        assert paired.locator(".plate-digits").inner_text().strip() == "XXYY"
        assert alt.locator(".plate-digits").inner_text().strip() == "XYXY"
        assert combo.locator(".plate-digits").inner_text().strip() == "XY"
        assert paired.locator(".plate-cat").inner_text().strip() == "X"
        assert alt.locator(".plate-cat").inner_text().strip() == "X"
        assert combo.locator(".plate-cat").inner_text().strip() == "X"
        _open_market(page, "ar")
        ar_combo = page.locator('#chart-patterns [data-pat="combination"] .plate-kicker')
        ar_combo.wait_for(timeout=20000)
        assert "أرقام ذات معنى" in ar_combo.inner_text()
        assert "تبادل (XYXY)" in page.locator('#chart-patterns [data-pat="alternating"] .plate-kicker').inner_text()
        assert "أزواج (XXYY)" in page.locator('#chart-patterns [data-pat="paired"] .plate-kicker').inner_text()
        browser.close()


def test_digit_and_pattern_cards_use_xy_masks_not_sold_plates():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        _open_market(page, "en")
        four = page.locator('#chart-digits [data-digits="4"]')
        four.wait_for(timeout=20000)
        assert four.locator(".plate-digits").inner_text().strip() == "XXXX"
        assert four.locator(".plate-cat").inner_text().strip() == "X"
        three = page.locator('#chart-digits [data-digits="3"]')
        if three.count():
            assert three.locator(".plate-digits").inner_text().strip() == "XXX"
            assert three.locator(".plate-cat").inner_text().strip() == "X"
        round_card = page.locator('#chart-patterns [data-pat="round"]')
        round_card.wait_for(timeout=20000)
        assert round_card.locator(".plate-digits").inner_text().strip() == "X000"
        assert round_card.locator(".plate-cat").inner_text().strip() == "X"
        pal = page.locator('#chart-patterns [data-pat="palindrome"]')
        pal.wait_for(timeout=20000)
        assert pal.locator(".plate-digits").inner_text().strip() == "XYYX"
        same = page.locator('#chart-patterns [data-pat="repdigit"]')
        same.wait_for(timeout=20000)
        assert same.locator(".plate-digits").inner_text().strip() == "XXX"
        browser.close()

