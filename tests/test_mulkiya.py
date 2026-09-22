"""Mulkiya ownership formula and workflow. Isolated from the auction sold book."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.mulkiya.history import matching_sales
from src.mulkiya.patterns import suggest_pattern
from src.mulkiya.pricing import QuoteError, quote_price
from src.mulkiya import settings as mk_settings
from src.mulkiya.store import letters_dir, reset_dir, write_json
from src.mulkiya.workflow import (
    MulkiyaError,
    attach_letter,
    create_request,
    decide,
    letter_path,
    list_feed,
    recalculate,
    submit_request,
    vote,
)

SALES = [
    {"plate": "1441", "category_id": 4, "pattern": "palindrome", "plate_type": "private", "sale_price": 120000, "sale_date": "2022-01-15", "source": "sample"},
    {"plate": "1551", "category_id": 4, "pattern": "palindrome", "plate_type": "private", "sale_price": 128000, "sale_date": "2023-03-10", "source": "sample"},
    {"plate": "1661", "category_id": 4, "pattern": "palindrome", "plate_type": "private", "sale_price": 136000, "sale_date": "2024-06-01", "source": "sample"},
    {"plate": "1771", "category_id": 4, "pattern": "palindrome", "plate_type": "private", "sale_price": 144000, "sale_date": "2025-11-20", "source": "sample"},
    {"plate": "1221", "category_id": 4, "pattern": "palindrome", "plate_type": "private", "sale_price": 80000, "sale_date": "2017-02-01", "source": "sample"},
    {"plate": "1331", "category_id": 4, "pattern": "palindrome", "plate_type": "private", "sale_price": 88000, "sale_date": "2018-08-12", "source": "sample"},
]


@pytest.fixture
def mkdir(tmp_path):
    import pandas as pd

    from src.mulkiya.books import reset_books, use_frames

    reset_dir(tmp_path)
    write_json("sample_sales.json", SALES)
    mk_settings.save_settings(mk_settings.default_settings())
    empty = pd.DataFrame()
    use_frames(empty, empty, empty)
    yield tmp_path
    reset_books()
    reset_dir(None)


def _pdf(path: Path) -> Path:
    path.write_bytes(b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n")
    return path


def test_pricing_does_not_import_sold_book():
    import src.mulkiya.pricing as pricing

    src = inspect.getsource(pricing)
    assert "load_artifacts" not in src
    assert "sold.parquet" not in src
    assert "predict" not in src


def test_formula_average_times_25(mkdir):
    q = quote_price(plate="1221", category_id=4, pattern="palindrome", years=5, as_of="2026-09-16")
    assert q["empty"] is False
    assert q["n"] == 4
    assert q["average"] == 132000
    assert q["multiplier_pct"] == 25
    assert q["price"] == 33000
    assert q["source"] == "sample"
    assert suggest_pattern("1221") == "palindrome"


def test_year_window_changes_average(mkdir):
    five = quote_price(plate="1221", category_id=4, pattern="palindrome", years=5, as_of="2026-09-16")
    ten = quote_price(plate="1221", category_id=4, pattern="palindrome", years=10, as_of="2026-09-16")
    assert ten["n"] > five["n"]
    assert ten["average"] == 116000
    assert ten["price"] == 29000
    assert five["price"] == 33000


def test_empty_window_cannot_submit(mkdir):
    q = quote_price(plate="1117", category_id=4, pattern="run", years=5, as_of="2026-09-16")
    assert q["empty"] is True
    assert q["price"] is None
    assert matching_sales(category_id=4, pattern="run", years=5) == []
    row = create_request(
        {
            "plate": "1117",
            "category_id": 4,
            "pattern": "run",
            "years": 5,
            "entity_name": "Demo LLC",
        }
    )
    _pdf(letters_dir() / "x.pdf")
    attach_letter(row["id"], "x.pdf")
    with pytest.raises(MulkiyaError, match="no sample sales"):
        submit_request(row["id"])


def test_category_10_blocked_until_flag(mkdir):
    with pytest.raises(QuoteError, match="not in the ownership"):
        quote_price(plate="1010", category_id=10, pattern="palindrome", years=5)
    with pytest.raises(QuoteError, match="not in the ownership"):
        quote_price(plate="500", category_id=17, pattern="other", years=5)
    mk_settings.save_settings({**mk_settings.load_settings(), "include_category_10": True})
    write_json(
        "sample_sales.json",
        SALES
        + [
            {
                "plate": "1010",
                "category_id": 10,
                "pattern": "palindrome",
                "plate_type": "private",
                "sale_price": 200000,
                "sale_date": "2024-01-01",
                "source": "sample",
            }
        ],
    )
    q = quote_price(plate="1010", category_id=10, pattern="palindrome", years=5, as_of="2026-09-16")
    assert q["price"] == 50000


def test_reviewer_and_dg_gates(mkdir):
    row = create_request(
        {
            "plate": "1221",
            "category_id": 4,
            "pattern": "palindrome",
            "years": 5,
            "entity_name": "Demo LLC",
        }
    )
    _pdf(letters_dir() / "letter.pdf")
    attach_letter(row["id"], "letter.pdf")
    submitted = submit_request(row["id"])
    assert submitted["status"] == "in_review"
    assert submitted["snapshot"]["price"] == submitted["quote"]["price"]
    locked = submitted["snapshot"]["price"]

    with pytest.raises(MulkiyaError, match="committee has not finished"):
        decide(row["id"], role="dg", decision="accept", remark="too soon")

    vote(row["id"], role="reviewer-1", decision="accept", remark="ok one")
    with pytest.raises(MulkiyaError, match="already voted"):
        vote(row["id"], role="reviewer-1", decision="reject", remark="again")
    vote(row["id"], role="reviewer-2", decision="reject", remark="high")
    mid = vote(row["id"], role="reviewer-3", decision="accept", remark="ok three")
    assert mid["status"] == "awaiting_dg"

    mk_settings.save_settings({**mk_settings.load_settings(), "multiplier_pct": 50})
    done = decide(row["id"], role="dg", decision="accept", remark="final yes")
    assert done["status"] == "approved"
    assert done["snapshot"]["price"] == locked
    feed = list_feed()
    assert feed["adtr"] and feed["adtr"][0]["price"] == locked
    assert feed["sms"] and "POC SMS stub" in feed["sms"][0]["message"]
    assert letter_path(row["id"]).exists()

    child = recalculate(row["id"], role="admin")
    assert child["id"] != row["id"]
    assert child["parent_id"] == row["id"]
    assert child["status"] == "in_review"
    assert child["snapshot"]["multiplier_pct"] == 50
    assert child["snapshot"]["price"] != locked


def test_assistant_cannot_vote_or_touch_sold_book(mkdir):
    from src.assistant.llm import FakeLLM
    from src.assistant.prompt import ack_text
    from src.assistant.schema import ChatIn
    from src.assistant.service import chat

    plan = chat(
        ChatIn(
            messages=[{"role": "user", "content": "open ownership"}],
            ui_state={"tab": "market"},
            lang="en",
        ),
        llm=FakeLLM([]),
    )
    assert any(a.name == "navigate" and a.tab == "own" for a in plan.actions)
    assert plan.reply == ack_text("en", "own")
    vote = chat(
        ChatIn(
            messages=[{"role": "user", "content": "vote accept on this request"}],
            ui_state={"tab": "own"},
            lang="en",
        ),
        llm=FakeLLM([]),
    )
    assert not any("vote" in a.name or a.name.endswith("decide") for a in vote.actions)


def test_api_quote_and_submit(mkdir):
    from app import app

    client = TestClient(app)
    headers = {"X-Mulkiya-Role": "company"}
    q = client.post(
        "/api/mulkiya/quote",
        json={"plate": "1221", "category_id": 4, "pattern": "palindrome", "years": 5, "as_of": "2026-09-16"},
    )
    assert q.status_code == 200
    assert q.json()["price"] == 33000
    bad = client.post("/api/mulkiya/quote", json={"plate": "1221", "category_id": 17, "pattern": "other"})
    assert bad.status_code == 400
    created = client.post(
        "/api/mulkiya/requests",
        headers=headers,
        json={"plate": "1221", "category_id": 4, "pattern": "palindrome", "years": 5, "entity_name": "ITC Demo"},
    )
    assert created.status_code == 200
    rid = created.json()["id"]
    up = client.post(
        f"/api/mulkiya/requests/{rid}/letter",
        headers=headers,
        files={"file": ("letter.pdf", b"%PDF-1.1\n%%EOF\n", "application/pdf")},
    )
    assert up.status_code == 200
    sub = client.post(f"/api/mulkiya/requests/{rid}/submit", headers=headers)
    assert sub.status_code == 200
    assert sub.json()["status"] == "in_review"


def test_entry_pages():
    from app import app

    client = TestClient(app)
    home = client.get("/")
    assert home.status_code == 200
    assert b"land-hero" in home.content
    assert b"land-feats" in home.content
    assert b"entry-aurora" not in home.content
    assert b'data-mark="price"' in home.content
    signin = client.get("/signin")
    assert signin.status_code == 200
    assert b"in-uae" in signin.content
    assert b"entry-aurora" in signin.content
    assert b'data-mark="company"' in signin.content
    desk = client.get("/app")
    assert desk.status_code == 200
    assert b'id="panel-own"' in desk.content
    assert b"own-role" not in desk.content
    assert b"user-menu" in desk.content
