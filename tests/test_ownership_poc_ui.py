"""Ownership POC walkthrough in the browser. Needs the desk on :8766."""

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


def _session(role: str, name: str) -> str:
    return json.dumps({"name": name, "role": role, "method": "demo"})


def _open_own(page, role: str, name: str, lang: str = "en"):
    page.goto(BASE + "/signin", wait_until="domcontentloaded")
    page.evaluate(
        """([sess, role, lang]) => {
          localStorage.setItem('plate-session', sess);
          localStorage.setItem('plate-own-role', role);
          localStorage.setItem('plate-lang', lang);
        }""",
        [_session(role, name), role, lang],
    )
    page.goto(BASE + "/app", wait_until="domcontentloaded")
    page.wait_for_selector('[data-tab="own"]', timeout=20000)
    page.locator('[data-tab="own"]').click()
    if role == "evaluator":
        page.wait_for_selector("[data-own-new-eval]", timeout=20000)
    elif role == "company":
        page.wait_for_selector("[data-own-lookup]", timeout=20000)
    else:
        page.wait_for_selector("#own-desk .own-h, #own-desk .own-table, #own-desk .own-empty", timeout=20000)


def _vote_committee(page, notes: list[str]):
    row = page.locator("[data-own-open-pack]").first
    row.wait_for(timeout=20000)
    row.locator("td").first.click()
    page.wait_for_selector("[data-own-remark]", timeout=60000)
    for i, note in enumerate(notes):
        page.locator("[data-own-remark]").fill(note)
        page.locator("[data-own-vote='accept']").click()
        if i < len(notes) - 1:
            page.wait_for_function(
                """(n) => document.querySelectorAll('#own-desk .own-vote:not(.is-empty):not(.own-dg)').length > n""",
                arg=i,
                timeout=30000,
            )
            page.wait_for_selector("[data-own-vote]", timeout=20000)
        else:
            page.wait_for_selector("[data-own-vote]", state="detached", timeout=30000)


def _vote_first_pack(page, *, decide: bool = False, note: str = "committee yes"):
    row = page.locator("[data-own-open-pack]").first
    row.wait_for(timeout=20000)
    row.locator("td").first.click()
    page.wait_for_selector("[data-own-remark]", timeout=60000)
    page.locator("[data-own-remark]").fill(note)
    if decide:
        page.locator("[data-own-decide='accept']").click()
        page.wait_for_selector("[data-own-decide]", state="detached", timeout=30000)
    else:
        page.locator("[data-own-vote='accept']").click()
        page.wait_for_selector("[data-own-vote]", state="detached", timeout=30000)


def test_evaluator_reviewer_dg_company_walkthrough():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        _open_own(page, "evaluator", "Evaluator", "en")
        page.locator("[data-own-new-eval]").click()
        page.wait_for_selector("[data-own-generate]", timeout=20000)
        assert page.locator("[data-own-field='pattern']").count() == 1
        assert page.locator("[data-own-field='across_categories']").count() == 1
        page.locator("[data-own-generate]").click()
        page.wait_for_selector("[data-own-submit-pack]", timeout=60000)
        page.locator("[data-own-submit-pack]").click()
        page.wait_for_selector("[data-own-new-eval]", timeout=20000)

        _open_own(page, "committee", "Committee")
        _vote_committee(page, ["ok one", "ok two", "ok three"])

        _open_own(page, "dg", "Director General")
        _vote_first_pack(page, decide=True, note="pack accepted")

        _open_own(page, "company", "Al Ain Motors")
        page.wait_for_selector("[data-own-lookup]", timeout=20000)
        assert page.locator("[data-own-new]").count() == 0
        assert page.locator("[data-own-catalog]").count() == 0
        plate = page.evaluate(
            """async () => {
              const r = await fetch('/api/mulkiya/evaluations', {headers: {'X-Mulkiya-Role': 'evaluator'}});
              const data = await r.json();
              const pack = (data.rows || []).find((x) => x.status === 'approved');
              const line = ((pack && pack.lines) || []).find((l) => !l.empty && l.ownership_price != null);
              return line ? String(line.plate) : '';
            }"""
        )
        assert plate
        page.locator("[data-own-lookup]").fill(plate)
        page.wait_for_selector("[data-own-catalog]", timeout=20000)
        assert page.locator("[data-own-catalog]").count() > 0
        assert page.locator("[data-own-catalog]").count() < 50
        keys = page.evaluate(
            """() => [...document.querySelectorAll('[data-own-catalog]')].map((el) => {
              const parts = (el.getAttribute('data-own-catalog') || '').split('|');
              return parts.slice(1).join('|');
            })"""
        )
        assert keys == sorted(set(keys))

        _open_own(page, "evaluator", "Evaluator", "ar")
        page.locator("[data-own-new-eval]").click()
        page.wait_for_selector("[data-own-generate]")
        assert "توليد" in page.locator("[data-own-generate]").inner_text()
        browser.close()


def test_evaluator_can_delete_a_draft_pack():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("dialog", lambda d: d.accept())
        _open_own(page, "evaluator", "Evaluator", "en")
        page.locator("[data-own-new-eval]").click()
        page.wait_for_selector("[data-own-generate]", timeout=20000)
        page.locator("[data-own-generate]").click()
        page.wait_for_selector("[data-own-delete][data-own-delete-kind='pack']", timeout=60000)
        assert "Delete" in page.locator("[data-own-delete]").first.inner_text()
        pack_id = page.locator("[data-own-delete]").first.get_attribute("data-own-delete")
        page.locator("[data-own-delete]").first.click()
        page.wait_for_selector("[data-own-new-eval]", timeout=20000)
        assert page.locator(f'[data-own-open-pack="{pack_id}"]').count() == 0

        _open_own(page, "evaluator", "Evaluator", "ar")
        page.locator("[data-own-new-eval]").click()
        page.wait_for_selector("[data-own-generate]", timeout=20000)
        page.locator("[data-own-generate]").click()
        page.wait_for_selector("[data-own-delete][data-own-delete-kind='pack']", timeout=60000)
        assert "حذف" in page.locator("[data-own-delete]").first.inner_text()
        pack_id = page.locator("[data-own-delete]").first.get_attribute("data-own-delete")
        page.locator("[data-own-delete]").first.click()
        page.wait_for_selector("[data-own-new-eval]", timeout=20000)
        assert page.locator(f'[data-own-open-pack="{pack_id}"]').count() == 0
        browser.close()


def _company_draft(page):
    return page.evaluate(
        """async () => {
          const reqs = await (await fetch('/api/mulkiya/requests', {headers: {'X-Mulkiya-Role': 'company'}})).json();
          const draft = (reqs.rows || []).find((r) => r.status === 'draft');
          if (draft) return draft;
          const ev = await (await fetch('/api/mulkiya/evaluations', {headers: {'X-Mulkiya-Role': 'evaluator'}})).json();
          const packs = (ev.rows || []).filter((x) => x.status === 'approved');
          const taken = new Set((reqs.rows || []).map((r) => `${r.evaluation_id}|${r.plate}|${r.category_id}`));
          for (const pack of packs) {
            for (const line of pack.lines || []) {
              if (line.empty || line.ownership_price == null) continue;
              const key = `${pack.id}|${line.plate}|${line.category_id}`;
              if (taken.has(key)) continue;
              const r = await fetch('/api/mulkiya/requests', {
                method: 'POST',
                headers: {'Content-Type': 'application/json', 'X-Mulkiya-Role': 'company'},
                body: JSON.stringify({
                  evaluation_id: pack.id,
                  plate: line.plate,
                  category_id: line.category_id,
                  entity_name: 'Delete Me LLC',
                }),
              });
              const created = await r.json();
              if (created && created.id && created.status === 'draft') return created;
            }
          }
          return null;
        }"""
    )


def test_company_can_delete_a_draft_request():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("dialog", lambda d: d.accept())
        _open_own(page, "company", "Al Ain Motors", "en")
        created = _company_draft(page)
        if not created or not created.get("id"):
            browser.close()
            pytest.skip("no approved pack to start a company draft")
        _open_own(page, "company", "Al Ain Motors", "en")
        btn = page.locator(f"[data-own-delete='{created['id']}']")
        btn.wait_for(timeout=20000)
        assert "Delete" in btn.inner_text()
        btn.click()
        page.wait_for_selector(f"[data-own-delete='{created['id']}']", state="detached", timeout=20000)
        assert page.locator(f"[data-own-open-req='{created['id']}']").count() == 0

        _open_own(page, "company", "Al Ain Motors", "ar")
        created_ar = _company_draft(page)
        if created_ar and created_ar.get("id"):
            _open_own(page, "company", "Al Ain Motors", "ar")
            ar_btn = page.locator(f"[data-own-delete='{created_ar['id']}']")
            ar_btn.wait_for(timeout=20000)
            assert "حذف" in ar_btn.inner_text()
            ar_btn.click()
            page.wait_for_selector(f"[data-own-delete='{created_ar['id']}']", state="detached", timeout=20000)
        browser.close()


