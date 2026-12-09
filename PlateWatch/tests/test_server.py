import zipfile

from fastapi.testclient import TestClient

from platewatch.manager import Manager
from platewatch.models import RawListing, validate
from platewatch.server import create_app

H = {"X-PlateWatch": "1"}


def _seed(db):
    rows = []
    for i, (code, number, price) in enumerate([("8", "11944", 45000), ("13", "5233", 90000), ("17", "77017", 55000)], start=1):
        row, _ = validate(RawListing(site="buyanycar", site_id=str(i), url=f"https://b/{i}", city="Abu Dhabi",
                                     plate_type="private", code=code, number=number, price=price))
        rows.append(row)
    db.apply_listings("buyanycar", rows)


def test_api_end_to_end(fresh_db, tmp_path):
    app = create_app(Manager(start_agents=False))
    with TestClient(app) as client:
        _seed(fresh_db)
        assert client.get("/").status_code == 200
        s = client.get("/api/summary").json()
        assert s["plates"] == 3
        plates = client.get("/api/plates?sort=price_desc").json()
        assert plates["rows"][0]["number"] == "5233" and plates["desk"] is False
        detail = client.get("/api/plates/private:13:5233").json()
        assert detail["listings"][0]["price"] == 90000
        assert client.get("/api/plates/private:1:1").status_code == 404
        agents = {a["site"]: a for a in client.get("/api/agents").json()}
        assert len(agents) == 5
        assert (agents["luxuryplates"]["label"], agents["luxuryplates"]["monogram"]) == ("luxuryplates.ae", "LX")
        lx_cfg = client.get("/api/settings").json()["agents"]["luxuryplates"]
        assert lx_cfg["enabled"] and lx_cfg["quick_minutes"] == 5 and lx_cfg["sweep_hours"] == 3 and lx_cfg["delay_seconds"] >= 5
        assert client.get("/live/luxuryplates.csv").status_code == 200
        assert client.get("/api/most-watched").json() == []  # buyanycar shows no views
        assert client.get("/api/market").status_code == 404
        csv_text = client.get("/live/plates.csv").text
        assert "13 · 5233" in csv_text
        x = client.get("/export/PlateWatch.xlsx")
        assert x.status_code == 200
        path = tmp_path / "out.xlsx"
        path.write_bytes(x.content)
        names = zipfile.ZipFile(path).read("xl/workbook.xml").decode()
        for tab in ("Summary", "All plates", "licenseplate.ae", "xplate.com", "buyanycar.com", "autotraders.ae", "luxuryplates.ae",
                    "Changes", "Kept out"):
            assert f'name="{tab}"' in names


def test_writes_need_the_header(fresh_db):
    app = create_app(Manager(start_agents=False))
    with TestClient(app) as client:
        assert client.post("/api/desk/show", json={"show": True}).status_code == 403
        assert client.post("/api/desk/show", json={"show": True}, headers={**H, "Origin": "https://evil.example"}).status_code == 403
        r = client.put("/api/settings", json={"agents": {"xplate": {"quick_minutes": 1}}, "theme": "day"}, headers=H)
        assert r.status_code == 200
        cfg = r.json()
        assert cfg["agents"]["xplate"]["quick_minutes"] == 2  # clamped to the minimum
        assert cfg["theme"] == "day"
        assert client.get("/", headers={"Host": "evil.example"}).status_code == 403


def test_desk_toggle_adds_columns(fresh_db):
    app = create_app(Manager(start_agents=False))
    with TestClient(app) as client:
        _seed(fresh_db)
        fresh_db.desk_set("private:8:11944", low=2900, mid=4000, high=6100)
        assert client.post("/api/desk/show", json={"show": True}, headers=H).status_code == 200
        rows = client.get("/api/plates?sort=gap").json()["rows"]
        assert rows[0]["number"] == "11944" and rows[0]["desk_mid"] == 4000
        client.post("/api/desk/show", json={"show": False}, headers=H)
        assert "desk_mid" not in client.get("/api/plates").json()["rows"][0]


def test_moved_filter_reaches_db(fresh_db):
    app = create_app(Manager(start_agents=False))
    with TestClient(app) as client:
        fresh_db.set_baseline_done("buyanycar")
        _seed(fresh_db)
        # drop one plate's price so it has a change
        row, _ = validate(RawListing(site="buyanycar", site_id="2", url="https://b/2", city="Abu Dhabi",
                                     plate_type="private", code="13", number="5233", price=80000))
        fresh_db.apply_listings("buyanycar", [row])
        assert client.get("/api/plates").json()["total"] == 3
        moved = client.get("/api/plates?moved=1&sort=changed").json()
        assert moved["total"] == 1 and moved["rows"][0]["number"] == "5233"


def test_view_export_follows_the_sheet_filters(fresh_db, tmp_path):
    app = create_app(Manager(start_agents=False))
    with TestClient(app) as client:
        _seed(fresh_db)
        x = client.get("/export/view.xlsx?category=13&sort=price_desc")
        assert x.status_code == 200 and "PlateWatch plates" in x.headers["content-disposition"]
        path = tmp_path / "view.xlsx"
        path.write_bytes(x.content)
        z = zipfile.ZipFile(path)
        assert 'name="Plates"' in z.read("xl/workbook.xml").decode()
        strings = z.read("xl/sharedStrings.xml").decode()
        assert "5233" in strings and "11944" not in strings


def test_kept_out_counts_and_fields(fresh_db):
    import json

    app = create_app(Manager(start_agents=False))
    with TestClient(app) as client:
        fresh_db.add_reject("licenseplate", "1", "https://l/1", "category_hidden",
                            json.dumps({"city": "Abu Dhabi", "code": "@", "number": "90909", "price": 15000}))
        fresh_db.add_reject("autotraders", "2", "https://a/2", "not_abu_dhabi", "city='abu-dhabi' code='P' number='4321'")  # older rows
        fresh_db.add_reject("licenseplate", "3", "https://l/3", "category_hidden", "")
        data = client.get("/api/kept-out").json()
        assert data["total"] == 3
        assert data["by_reason"][0] == {"reason": "category_hidden", "count": 2, "label": "Seller hid the category"}
        by_id = {r["site_id"]: r for r in data["rows"]}
        assert by_id["1"]["code"] == "@" and by_id["1"]["number"] == "90909" and by_id["1"]["price"] == 15000
        assert by_id["2"]["code"] == "P" and by_id["2"]["number"] == "4321" and by_id["2"]["price"] is None
        assert by_id["3"]["code"] is None and "detail" not in by_id["3"]
        only = client.get("/api/kept-out?reason=not_abu_dhabi").json()
        assert [r["site_id"] for r in only["rows"]] == ["2"] and only["total"] == 3


def test_open_in_excel_saves_then_opens(fresh_db, tmp_path, monkeypatch):
    from platewatch import excel

    opened = []
    monkeypatch.setattr(excel, "_open_file", lambda p: opened.append(str(p)))
    app = create_app(Manager(start_agents=False))
    with TestClient(app) as client:
        _seed(fresh_db)
        target = tmp_path / "book" / "PlateWatch.xlsx"
        assert client.put("/api/settings", json={"excel": {"path": str(target)}}, headers=H).status_code == 200
        r = client.post("/api/excel/open", headers=H)
        assert r.status_code == 200 and r.json()["opened"] == str(target)
        assert target.exists() and opened == [str(target)]
        assert client.post("/api/excel/save", headers=H).status_code in (404, 405)


def test_autosave_plan_follows_the_data_without_waiting():
    from platewatch.excel import DEBOUNCE_S, FIRST_SAVE_S, LOCKED_RETRY_S, MIN_GAP_S, SavePlan

    every = 15 * 60
    plan = SavePlan(0, 0)
    assert plan.due(FIRST_SAVE_S - 1, every) is None
    assert plan.due(FIRST_SAVE_S, every) == "first"
    plan.done(50, "saved", 0)
    assert plan.due(50 + every - 1, every) is None and plan.due(50 + every, every) == "regular"  # the fallback

    # a burst of changes becomes one save, DEBOUNCE_S after the first unsaved change
    plan.see(3, 100)
    plan.see(8, 130)
    assert plan.due(100 + DEBOUNCE_S - 1, every) is None
    assert plan.due(100 + DEBOUNCE_S, every) == "changes"
    plan.done(100 + DEBOUNCE_S, "saved", 8)
    plan.see(8, 180)
    assert plan.dirty_since is None and plan.due(400, every) is None

    # a steady stream of changes (one a second for ten minutes): a save every 60-90 s, never more often
    plan, saves, count = SavePlan(0, 0), [], 0
    plan.done(0, "saved", 0)
    for second in range(1, 601):
        count += 1
        plan.see(count, second)
        if plan.due(second, every):
            saves.append(second)
            plan.done(second, "saved", count)
    gaps = [b - a for a, b in zip([0, *saves], saves)]
    assert len(saves) >= 6 and min(gaps) >= MIN_GAP_S and max(gaps) <= 90

    # a settings change asks for a save, still at most one a minute
    plan = SavePlan(0, 0)
    plan.done(100, "saved", 0)
    plan.ask()
    assert plan.due(100 + MIN_GAP_S - 1, every) is None and plan.due(100 + MIN_GAP_S, every) == "asked"

    # Excel holds the workbook open: try again every LOCKED_RETRY_S, keep the changes pending
    plan = SavePlan(0, 0)
    plan.done(0, "saved", 0)
    plan.see(1, 10)
    plan.done(10 + DEBOUNCE_S, "locked", 1)
    plan.see(4, 10 + DEBOUNCE_S + 20)
    assert plan.dirty_since == 10
    assert plan.due(10 + DEBOUNCE_S + LOCKED_RETRY_S - 1, every) is None
    assert plan.due(10 + DEBOUNCE_S + LOCKED_RETRY_S, every) == "retry"

    # after an error, no retry on every change: the regular save (or a settings change) tries again
    plan = SavePlan(0, 0)
    plan.done(0, "error", 0)
    plan.see(5, 1)
    assert plan.due(1 + DEBOUNCE_S + MIN_GAP_S, every) is None
    assert plan.due(every, every) == "regular"


def test_excel_saver_follows_changes(fresh_db, tmp_path):
    from types import SimpleNamespace

    from platewatch import excel, settings
    from platewatch.events import EventBus

    target = tmp_path / "book" / "PlateWatch.xlsx"
    settings.update({"excel": {"path": str(target)}})
    clock = [1000.0]
    bus = EventBus()
    saver = excel.ExcelSaver(SimpleNamespace(bus=bus), clock=lambda: clock[0])
    assert saver.due() is None  # let the agents read something first
    clock[0] += excel.FIRST_SAVE_S
    assert saver.due() == "first"
    saver.save_now()
    assert target.exists() and saver.status()["state"] == "saved"
    first = target.stat().st_mtime_ns
    _seed(fresh_db)  # three plates arrive
    clock[0] += 5
    assert saver.due() is None and saver.status()["pending"] is True
    clock[0] += excel.DEBOUNCE_S
    assert saver.due() == "changes"
    saver.save_now()
    assert target.stat().st_mtime_ns >= first and saver.status()["pending"] is False
    clock[0] += 5
    assert saver.due() is None
    assert [e["kind"] for e in bus.recent] == ["excel", "excel"]


def test_open_in_excel_when_the_workbook_is_already_open(fresh_db, tmp_path, monkeypatch):
    from platewatch import excel

    opened = []
    monkeypatch.setattr(excel, "_open_file", lambda p: opened.append(p))

    def locked(*_a, **_k):
        raise PermissionError("in use")

    app = create_app(Manager(start_agents=False))
    with TestClient(app) as client:
        _seed(fresh_db)
        target = tmp_path / "PlateWatch.xlsx"
        client.put("/api/settings", json={"excel": {"path": str(target)}}, headers=H)
        monkeypatch.setattr(excel.os, "replace", locked)  # Excel holds the file
        out = client.post("/api/excel/open", headers=H).json()
        assert out["state"] == "locked" and out["opened"] != str(target)
        assert opened[0].name.startswith("PlateWatch 20") and opened[0].exists()
