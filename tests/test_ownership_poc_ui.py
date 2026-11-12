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


def _session(role: str, name: str) -> str:
    return json.dumps({"name": name, "role": role, "method": "demo"})


def _pick_category(page, category_id: str = "4"):
    drop = page.locator("[data-own-checks='categories'] details")
    if not drop.evaluate("el => el.open"):
        page.locator("[data-own-checks='categories'] summary").click()
    all_box = page.locator("[data-own-all='categories']")
    if all_box.is_checked():
        all_box.uncheck()
    page.locator(f"[data-own-check='categories'][value='{category_id}']").check()


def _eval_prices(page) -> list[int]:
    texts = page.locator("table.ledger.own-table tbody tr td.paid").all_inner_texts()
    nums = []
    for raw in texts[0::2]:
        first = (raw or "").split("\n")[0]
        digits = "".join(ch for ch in first if ch.isdigit())
        if digits:
            nums.append(int(digits))
    return nums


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


def _vote_committee(page, notes: list[str], *, decision: str = "accept"):
    row = page.locator("[data-own-open-pack]").first
    row.wait_for(timeout=20000)
    row.locator("td").first.click()
    page.wait_for_selector("[data-own-remark]", timeout=60000)
    for i, note in enumerate(notes):
        page.locator("[data-own-remark]").fill(note)
        page.locator(f"[data-own-vote='{decision}']").click()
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
        assert page.locator("[data-own-checks='patterns']").count() == 1
        assert page.locator("[data-own-checks='categories']").count() == 1
        assert page.locator("[data-own-all='patterns']").count() == 1
        assert page.locator("[data-own-all='categories']").count() == 1
        assert page.locator("[data-own-field='pattern']").count() == 0
        assert page.locator("[data-own-field='category_from']").count() == 0
        assert page.locator("[data-own-field='across_categories']").count() == 1
        _pick_category(page, "4")
        page.locator("[data-own-field='across_categories']").select_option("yes")
        page.locator("[data-own-generate]").click()
        page.wait_for_selector("[data-own-submit-pack]", timeout=180000)
        prices = _eval_prices(page)
        assert len(prices) > 1
        assert len(set(prices)) > 1
        assert "Auction model (across categories)" in page.locator("#own-desk").inner_text()
        page.locator("[data-own-submit-pack]").click()
        page.wait_for_selector("[data-own-new-eval]", timeout=20000)

        _open_own(page, "committee", "Committee")
        _vote_committee(page, ["no one", "no two", "no three"], decision="reject")

        _open_own(page, "evaluator", "Evaluator", "en")
        desk = page.locator("#own-desk").inner_text()
        assert "Returned to the evaluator" not in desk
        assert "With the Director General" in desk

        _open_own(page, "dg", "Director General")
        _vote_first_pack(page, decide=True, note="pack accepted")

        _open_own(page, "company", "Al Ain Motors")
        page.wait_for_selector("[data-own-lookup]", timeout=20000)
        assert page.locator("[data-own-new]").count() == 0
        page.wait_for_selector("[data-own-catalog]", timeout=20000)
        assert page.locator("[data-own-cat-filter='pattern']").count() == 1
        assert page.locator("[data-own-cat-filter='category_id']").count() == 1
        assert page.locator("[data-own-cat-filter='n_digits']").count() == 1
        assert page.locator("[data-own-catalog]").count() > 0
        page.locator("[data-own-cat-filter='n_digits']").select_option("5")
        page.wait_for_function(
            """() => [...document.querySelectorAll('[data-own-catalog]')].length > 0""",
            timeout=20000,
        )
        page.locator("[data-own-cat-filter='n_digits']").select_option("")
        start = page.locator("[data-own-start-req]")
        assert start.count() == 1
        assert "Start request" in start.inner_text()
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
        page.wait_for_function(
            """(p) => {
              const rows = [...document.querySelectorAll('[data-own-catalog]')];
              return rows.length > 0 && rows.length < 50 && rows.every((el) => {
                const parts = (el.getAttribute('data-own-catalog') || '').split('|');
                return parts[1] === p;
              });
            }""",
            arg=plate,
            timeout=20000,
        )
        assert page.locator("[data-own-catalog]").count() > 0
        assert page.locator("[data-own-catalog]").count() < 50
        keys = page.evaluate(
            """() => [...document.querySelectorAll('[data-own-catalog]')].map((el) => {
              const parts = (el.getAttribute('data-own-catalog') || '').split('|');
              return parts.slice(1).join('|');
            })"""
        )
        def _catalog_key(item: str):
            plate, cid = item.split("|", 1)
            return plate, int(cid)

        assert keys == sorted(set(keys), key=_catalog_key)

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
        _pick_category(page, "4")
        page.locator("[data-own-generate]").click()
        page.wait_for_selector("[data-own-delete][data-own-delete-kind='pack']", timeout=180000)
        assert "Delete" in page.locator("[data-own-delete]").first.inner_text()
        pack_id = page.locator("[data-own-delete]").first.get_attribute("data-own-delete")
        page.locator("[data-own-delete]").first.click()
        page.wait_for_selector("[data-own-new-eval]", timeout=20000)
        assert page.locator(f'[data-own-open-pack="{pack_id}"]').count() == 0

        _open_own(page, "evaluator", "Evaluator", "ar")
        page.locator("[data-own-new-eval]").click()
        page.wait_for_selector("[data-own-generate]", timeout=20000)
        _pick_category(page, "4")
        page.locator("[data-own-generate]").click()
        page.wait_for_selector("[data-own-delete][data-own-delete-kind='pack']", timeout=180000)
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
          const draft = (reqs.rows || []).find((r) => r.status === 'draft' && r.evaluation_id);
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
        assert "ابدأ الطلب" in page.locator("[data-own-start-req]").inner_text()
        created_ar = _company_draft(page)
        if created_ar and created_ar.get("id"):
            _open_own(page, "company", "Al Ain Motors", "ar")
            ar_btn = page.locator(f"[data-own-delete='{created_ar['id']}']")
            ar_btn.wait_for(timeout=20000)
            assert "حذف" in ar_btn.inner_text()
            ar_btn.click()
            page.wait_for_selector(f"[data-own-delete='{created_ar['id']}']", state="detached", timeout=20000)
        browser.close()


def test_company_start_request_opens_the_plate():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        _open_own(page, "company", "Al Ain Motors", "en")
        plate = page.evaluate(
            """async () => {
              const r = await fetch('/api/mulkiya/evaluations', {headers: {'X-Mulkiya-Role': 'evaluator'}});
              const data = await r.json();
              const pack = (data.rows || []).find((x) => x.status === 'approved');
              const line = ((pack && pack.lines) || []).find((l) => !l.empty && l.ownership_price != null);
              return line ? String(line.plate) : '';
            }"""
        )
        if not plate:
            browser.close()
            pytest.skip("no approved priced plate")
        page.locator("[data-own-lookup]").fill(plate)
        page.wait_for_function(
            """(p) => {
              const rows = [...document.querySelectorAll('[data-own-catalog]')];
              return rows.length > 0 && rows.length < 50 && rows.every((el) => {
                const parts = (el.getAttribute('data-own-catalog') || '').split('|');
                return parts[1] === p;
              });
            }""",
            arg=plate,
            timeout=20000,
        )
        n = page.locator("[data-own-catalog]").count()
        page.locator("[data-own-start-req]").click()
        if n == 1:
            page.wait_for_selector("[data-own-home]", timeout=20000)
        else:
            page.wait_for_function(
                """() => (document.body.innerText || '').includes('More than one plate')""",
                timeout=20000,
            )
            page.locator("[data-own-catalog]").first.click()
            page.wait_for_selector("[data-own-home]", timeout=20000)
        assert page.locator("[data-own-lookup]").count() == 0
        browser.close()


def test_across_off_leaves_unpriced_rows_honest():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("dialog", lambda d: d.accept())
        _open_own(page, "evaluator", "Evaluator", "en")
        page.locator("[data-own-new-eval]").click()
        page.wait_for_selector("[data-own-generate]", timeout=20000)
        _pick_category(page, "4")
        page.locator("[data-own-generate]").click()
        page.wait_for_selector("table.ledger.own-table tbody tr", timeout=180000)
        desk = page.locator("#own-desk").inner_text()
        assert "No previous sale in that window" in desk or "No previous sale in this category" in desk
        assert "Auction model (across categories)" not in desk
        assert page.locator("[data-own-submit-pack]").count() == 0
        pack_id = page.locator("[data-own-delete]").first.get_attribute("data-own-delete")
        page.locator("[data-own-delete]").first.click()
        page.wait_for_selector("[data-own-new-eval]", timeout=20000)
        assert page.locator(f'[data-own-open-pack="{pack_id}"]').count() == 0

        _open_own(page, "evaluator", "Evaluator", "ar")
        page.locator("[data-own-new-eval]").click()
        page.wait_for_selector("[data-own-generate]", timeout=20000)
        _pick_category(page, "4")
        page.locator("[data-own-generate]").click()
        page.wait_for_selector("table.ledger.own-table tbody tr", timeout=180000)
        ar = page.locator("#own-desk").inner_text()
        assert "لا بيع سابق" in ar
        assert "نموذج المزاد (عبر الفئات)" not in ar
        pack_id = page.locator("[data-own-delete]").first.get_attribute("data-own-delete")
        page.locator("[data-own-delete]").first.click()
        page.wait_for_selector("[data-own-new-eval]", timeout=20000)
        browser.close()


def test_across_categories_shows_from_other_categories_note():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("dialog", lambda d: d.accept())
        _open_own(page, "evaluator", "Evaluator", "en")
        page.locator("[data-own-new-eval]").click()
        page.wait_for_selector("[data-own-generate]", timeout=20000)
        _pick_category(page, "4")
        page.locator("[data-own-field='across_categories']").select_option("yes")
        page.locator("[data-own-generate]").click()
        page.wait_for_selector("table.ledger.own-table tbody tr", timeout=180000)
        prices = _eval_prices(page)
        assert len(prices) > 1
        assert len(set(prices)) > 1
        notes = " ".join(page.locator(".own-note").all_inner_texts())
        assert "Auction model" in notes or "From other categories" in notes
        pack_id = page.locator("[data-own-delete]").first.get_attribute("data-own-delete")
        page.locator("[data-own-delete]").first.click()
        page.wait_for_selector("[data-own-new-eval]", timeout=20000)
        assert page.locator(f'[data-own-open-pack="{pack_id}"]').count() == 0
        browser.close()


def test_itc_admin_kpis_ignore_deleted_packs():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        _open_own(page, "admin", "ITC Admin", "en")
        counts = page.evaluate(
            """async () => {
              const reqs = await (await fetch('/api/mulkiya/requests', {headers: {'X-Mulkiya-Role': 'admin'}})).json();
              const packs = await (await fetch('/api/mulkiya/evaluations', {headers: {'X-Mulkiya-Role': 'admin'}})).json();
              const live = new Set((packs.rows || []).map((p) => p.id));
              const rows = reqs.rows || [];
              return {
                orphan: rows.some((r) => !r.evaluation_id || !live.has(r.evaluation_id)),
                waiting: rows.filter((r) => r.status === 'submitted' && r.applicant !== 'individual').length,
                review: rows.filter((r) => r.status === 'in_review' || r.status === 'awaiting_dg').length,
                approved: rows.filter((r) => r.status === 'approved').length,
              };
            }"""
        )
        assert counts["orphan"] is False
        kpis = page.locator(".own-kpis .kpi-value").all_inner_texts()
        assert kpis[:3] == [str(counts["waiting"]), str(counts["review"]), str(counts["approved"])]
        assert page.locator("#own-desk .own-table tbody tr[data-own-open-req]").count() == counts["waiting"]
        _open_own(page, "admin", "ITC Admin", "ar")
        body = page.locator("#own-desk").inner_text()
        assert "مراجعة المستندات" in body
        browser.close()


