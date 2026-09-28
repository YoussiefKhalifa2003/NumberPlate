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

