"""Ownership dashboard: month note beside grants, no duplicate insights. Needs :8766."""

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


def _open_odesk(page, lang: str):
    sess = json.dumps({"name": "Analyst", "role": "evaluator", "method": "demo"})
    page.goto(BASE + "/signin", wait_until="domcontentloaded")
    page.evaluate(
        """([sess, lang]) => {
          localStorage.setItem('plate-session', sess);
          localStorage.setItem('plate-lang', lang);
          localStorage.setItem('plate-own-role', 'evaluator');
        }""",
        [sess, lang],
    )
    page.goto(BASE + "/app", wait_until="domcontentloaded")
    page.locator('[data-tab="odesk"]').click()
    page.wait_for_selector("#odesk-kpis .kpi", timeout=30000)
    page.wait_for_selector("#odesk-month-note strong", timeout=30000)
    page.wait_for_selector("#odesk-months .garea-cell", timeout=30000)


def test_ownership_month_note_not_duplicate_insights():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        _open_odesk(page, "en")
        assert page.locator("#odesk-insights").count() == 0
        assert page.locator("h2", has_text="Key insights").count() == 0
        assert page.locator("#odesk-kpis .kpi").count() == 3
        assert page.locator("#odesk-mix-kpis .kpi").count() == 3
        note = page.locator("#odesk-month-note")
        shown = note.inner_text()
        assert "TOP MONTH" in shown.upper()
        assert "Busiest month" in shown
        peak_title = note.locator("b").inner_text()
        other = page.locator("#odesk-months .garea-cell:not(.is-pin)").last
        other.scroll_into_view_if_needed()
        other.click()
        page.wait_for_function(
            """(peak) => {
              const note = document.querySelector('#odesk-month-note');
              const title = note && note.querySelector('b');
              const kicker = note && note.querySelector('.insight-kicker');
              return Boolean(title && kicker && title.textContent.trim() !== peak && kicker.textContent.includes('This month'));
            }""",
            arg=peak_title,
            timeout=20000,
        )
        body = page.locator("#panel-odesk").inner_text()
        assert body.lower().count("top category") == 1
        _open_odesk(page, "ar")
        ar_note = page.locator("#odesk-month-note").inner_text()
        assert "أكثر شهر" in ar_note
        assert "أبرز الملاحظات" not in page.locator("#panel-odesk").inner_text()
        browser.close()
