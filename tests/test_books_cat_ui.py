"""Transfers by-category chart labels Red, not 0. Needs the desk on :8766."""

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


def _open_books(page, lang: str):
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
    page.locator('[data-tab="books"]').click()
    page.wait_for_selector("#books-mix-cat .combo-x", timeout=30000)
    page.locator("#books-mix-cat").scroll_into_view_if_needed()


def test_category_zero_axis_says_red():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        _open_books(page, "en")
        page.wait_for_function(
            """() => [...document.querySelectorAll('#books-mix-cat .combo-x')].some((e) => (e.textContent || '').trim() === 'Red')""",
            timeout=20000,
        )
        labels = page.locator("#books-mix-cat .combo-x").evaluate_all("els => els.map((e) => (e.textContent || '').trim())")
        assert "Red" in labels
        assert "0" not in labels
        assert "5" in labels
        assert "Category 5" not in labels
        _open_books(page, "ar")
        page.wait_for_function(
            """() => [...document.querySelectorAll('#books-mix-cat .combo-x')].some((e) => (e.textContent || '').trim() === 'أحمر')""",
            timeout=20000,
        )
        labels = page.locator("#books-mix-cat .combo-x").evaluate_all("els => els.map((e) => (e.textContent || '').trim())")
        assert "أحمر" in labels
        assert "0" not in labels
        assert "الفئة 5" not in labels
        browser.close()
