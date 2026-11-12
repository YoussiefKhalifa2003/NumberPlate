"""A sale typed in by the admin shows up on every page without breaking the desk."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src import predict


@pytest.fixture()
def manual(tmp_path, monkeypatch):
    monkeypatch.setattr(predict, "MANUAL_PATH", tmp_path / "manual_sales.json")
    predict.reload_sales()
    yield
    predict.reload_sales()


def _book_on_disk():
    if not (predict.DATA_DIR / "sold.parquet").exists():
        pytest.skip("sold.parquet is not on disk")


def test_manual_sale_reaches_sales_estimate_and_charts(manual):
    from app import app

    _book_on_disk()
    client = TestClient(app)
    admin = {"X-Mulkiya-Role": "admin"}
    before = client.get("/api/market/overview?plate_type=all").json()["n_sales"]
    res = client.post(
        "/api/admin/sales",
        json={
            "plate": "40404",
            "category_id": 17,
            "sale_date": "2026-08-01",
            "sale_value": 765432,
            "channel": "electronic",
            "auction_number": 87,
        },
        headers=admin,
    )
    assert res.status_code == 200, res.text

    sold = client.get("/api/sold", params={"q": "40404", "plate_type": "private"}).json()
    hit = [r for r in sold["rows"] if r["sale_value"] == 765432]
    assert hit and hit[0]["auction_number"] == 87 and hit[0]["auction_type"] == "Electronic"

    est = client.post("/api/predict", json={"number": "40404", "plate_type": "private", "category_id": 17}).json()
    assert est["sold_history"][0]["sale_value"] == 765432

    assert client.get("/api/market/overview?plate_type=all").json()["n_sales"] == before + 1
    assert client.get("/api/market/series?plate_type=all&group_by=pattern").status_code == 200
    assert client.get("/api/strategy/hint?auction_date=2026-08-15").status_code == 200


def test_manual_sale_rejects_bad_input(manual):
    from app import app

    client = TestClient(app)
    admin = {"X-Mulkiya-Role": "admin"}
    base = {"plate": "123", "category_id": 17, "sale_date": "2026-08-01", "sale_value": 1000}
    assert client.post("/api/admin/sales", json={**base, "sale_date": "2999-01-01"}, headers=admin).status_code == 400
    assert client.post("/api/admin/sales", json={**base, "plate": "12a"}, headers=admin).status_code == 400
    assert client.post("/api/admin/sales", json={**base, "sale_value": 0}, headers=admin).status_code == 400
    assert client.post("/api/admin/sales", json={**base, "category_id": 99}, headers=admin).status_code == 400
    assert client.post("/api/admin/sales", json=base, headers={"X-Mulkiya-Role": "company"}).status_code == 403
    assert not predict.MANUAL_PATH.exists()


def test_price_filter_reaches_the_monthly_chart():
    from app import app

    _book_on_disk()
    client = TestClient(app)
    every = client.get("/api/market/series?plate_type=all&group_by=kind").json()
    rich = client.get("/api/market/series?plate_type=all&group_by=kind&price_min=1000000").json()

    def total(d):
        return sum(k["n"] for k in d["keys"])

    assert 0 < total(rich) < total(every)
    years = client.get("/api/market/timeline?plate_type=all&price_min=1000000").json()["years"]
    assert sum(y["n_sales"] for y in years) == total(rich)
