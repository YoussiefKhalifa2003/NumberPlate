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
from src.mulkiya.books import lookup
from src.mulkiya.evaluations import (
    EvaluationError,
    create_evaluation,
    decide_evaluation,
    delete_evaluation,
    get_evaluation,
    list_catalog,
    submit_evaluation,
    update_evaluation,
    vote_evaluation,
)
from src.mulkiya.workflow import (
    MulkiyaError,
    attach_letter,
    create_request,
    delete_request,
    letter_path,
    list_feed,
    open_example,
    review_docs,
    submit_request,
    tamm_step,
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


def _pal_stock():
    import pandas as pd

    return pd.DataFrame(
        [
            {"Plate number": 1221, "Category": "Category 4", "Plate type": "Private", "Digit class": "4-digit"},
            {"Plate number": 1881, "Category": "Category 4", "Plate type": "Private", "Digit class": "4-digit"},
            {"Plate number": 3443, "Category": "Category 5", "Plate type": "Private", "Digit class": "4-digit"},
            {"Plate number": 1117, "Category": "Category 4", "Plate type": "Private", "Digit class": "4-digit"},
        ]
    )


def _use_stock():
    import pandas as pd

    from src.mulkiya.books import use_frames

    use_frames(_pal_stock(), pd.DataFrame(), pd.DataFrame())


def _draft_pack(**kwargs):
    body = {
        "pattern": "palindrome",
        "category_from": 4,
        "category_to": 5,
        "years": 5,
        "multiplier_pct": 25,
        "across_categories": False,
        "as_of": "2026-09-16",
    }
    body.update(kwargs)
    return create_evaluation(body, role="evaluator")


def _approved_pack(**kwargs):
    pack = _draft_pack(**kwargs)
    pack = submit_evaluation(pack["id"], role="evaluator")
    for i in (1, 2, 3):
        pack = vote_evaluation(pack["id"], role=f"reviewer-{i}", decision="accept", remark=f"ok {i}")
    return decide_evaluation(pack["id"], role="dg", decision="accept", remark="final yes")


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
    assert suggest_pattern("1881") == "palindrome"
    assert suggest_pattern("2024") == "year"


def test_open_example_skips_a_titled_plate(mkdir):
    import pandas as pd

    from src.mulkiya.books import use_frames

    first = open_example(category_id=4, years=5)
    assert first["category_id"] == 4
    assert first["pattern"] == "palindrome"
    assert suggest_pattern(first["plate"]) == "palindrome"
    assert lookup(first["plate"], 4)["already_titled"] is False
    priced = quote_price(
        plate=first["plate"],
        category_id=4,
        pattern="palindrome",
        years=5,
        as_of="2026-09-16",
    )
    assert priced["empty"] is False

    use_frames(
        pd.DataFrame(
            [
                {
                    "Plate number": int(first["plate"]),
                    "Category": "Category 4",
                    "Plate type": "Private",
                    "Digit class": "4-digit",
                }
            ]
        ),
        pd.DataFrame(),
        pd.DataFrame(),
    )
    second = open_example(category_id=4, years=5)
    assert second["plate"] != first["plate"]
    assert lookup(second["plate"], 4)["already_titled"] is False

    other = open_example(category_id=6, years=5)
    assert other["category_id"] == 4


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
    _use_stock()
    pack = _draft_pack(pattern="run", category_from=4, category_to=4)
    assert pack["lines"]
    assert all(line["empty"] for line in pack["lines"])
    with pytest.raises(EvaluationError, match="no sample sales"):
        submit_evaluation(pack["id"], role="evaluator")


def test_category_10_is_in_the_service(mkdir):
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


def test_category_17_stays_out(mkdir):
    with pytest.raises(QuoteError, match="not in the ownership"):
        quote_price(plate="500", category_id=17, pattern="other", years=5)


def test_pattern_range_returns_every_matching_titled_plate(mkdir):
    _use_stock()
    pack = _draft_pack()
    plates = {(line["plate"], line["category_id"]) for line in pack["lines"]}
    assert plates == {("1221", 4), ("1881", 4), ("3443", 5)}
    priced = [line for line in pack["lines"] if not line["empty"]]
    empty = [line for line in pack["lines"] if line["empty"]]
    assert {line["plate"] for line in priced} == {"1221", "1881"}
    assert empty[0]["plate"] == "3443"
    assert pack["totals"]["n_plates"] == 3
    assert pack["totals"]["n_priced"] == 2


def test_across_categories_changes_the_mean(mkdir):
    write_json(
        "sample_sales.json",
        SALES
        + [
            {
                "plate": "3443",
                "category_id": 5,
                "pattern": "palindrome",
                "plate_type": "private",
                "sale_price": 200000,
                "sale_date": "2024-04-01",
                "source": "sample",
            }
        ],
    )
    _use_stock()
    own = _draft_pack(across_categories=False)
    pooled = _draft_pack(across_categories=True)
    own_line = next(line for line in own["lines"] if line["plate"] == "1221")
    pooled_line = next(line for line in pooled["lines"] if line["plate"] == "1221")
    assert own_line["evaluation_price"] == 132000
    assert own_line["ownership_price"] == 33000
    assert pooled_line["evaluation_price"] == 145600
    assert pooled_line["ownership_price"] == 36400
    assert pooled_line["category_id"] == 4


def test_rejection_returns_to_the_evaluator(mkdir):
    _use_stock()
    pack = _draft_pack()
    pack = submit_evaluation(pack["id"], role="evaluator")
    for i in (1, 2, 3):
        vote_evaluation(pack["id"], role=f"reviewer-{i}", decision="accept", remark=f"ok {i}")
    back = decide_evaluation(pack["id"], role="dg", decision="reject", remark="price is high")
    assert back["status"] == "needs_reeval"
    assert back["rejection"]["flag"] is True
    assert back["rejection"]["remark"] == "price is high"
    with pytest.raises(EvaluationError, match="not in the admin list"):
        update_evaluation(pack["id"], {
            "pattern": "palindrome",
            "category_from": 4,
            "category_to": 5,
            "years": 5,
            "multiplier_pct": 40,
            "across_categories": False,
            "as_of": "2026-09-16",
        }, role="evaluator")
    again = update_evaluation(pack["id"], {
        "pattern": "palindrome",
        "category_from": 4,
        "category_to": 5,
        "years": 5,
        "multiplier_pct": 25,
        "across_categories": False,
        "as_of": "2026-09-16",
    }, role="evaluator")
    assert again["status"] == "needs_reeval"
    assert again["votes"] == {}
    submitted = submit_evaluation(pack["id"], role="evaluator")
    assert submitted["status"] == "in_review"
    assert submitted["previous_totals"]["sum_ownership"] == back["previous_totals"]["sum_ownership"]


def test_company_can_delete_a_draft_and_its_letter(mkdir):
    _use_stock()
    pack = _approved_pack()
    row = create_request(
        {
            "evaluation_id": pack["id"],
            "plate": "1881",
            "category_id": 4,
            "entity_name": "Demo LLC",
        }
    )
    stored = letters_dir() / f"{row['id']}.pdf"
    _pdf(stored)
    attach_letter(row["id"], stored.name)
    gone = delete_request(row["id"], role="company")
    assert gone["ok"] is True
    assert not stored.exists()
    with pytest.raises(MulkiyaError, match="not found"):
        letter_path(row["id"])


def test_evaluator_can_delete_draft_and_ready_packs(mkdir):
    _use_stock()
    draft = _draft_pack()
    gone = delete_evaluation(draft["id"], role="evaluator")
    assert gone["ok"] is True
    with pytest.raises(EvaluationError, match="not found"):
        get_evaluation(draft["id"])

    pack = _approved_pack()
    assert list_catalog("1221")
    delete_evaluation(pack["id"], role="evaluator")
    assert list_catalog("1221") == []

    mid = _draft_pack()
    submit_evaluation(mid["id"], role="evaluator")
    delete_evaluation(mid["id"], role="evaluator")
    with pytest.raises(EvaluationError, match="not found"):
        get_evaluation(mid["id"])

    again = _approved_pack()
    with pytest.raises(EvaluationError, match="only an evaluator"):
        delete_evaluation(again["id"], role="company")
    with pytest.raises(EvaluationError, match="only an evaluator"):
        delete_evaluation(again["id"], role="committee")
    assert delete_evaluation(again["id"], role="admin")["ok"] is True


def test_api_delete_evaluation_and_company_draft(mkdir):
    from app import app

    _use_stock()
    pack = _draft_pack()
    client = TestClient(app)
    eval_h = {"X-Mulkiya-Role": "evaluator"}
    gone = client.delete(f"/api/mulkiya/evaluations/{pack['id']}", headers=eval_h)
    assert gone.status_code == 200
    assert gone.json()["ok"] is True
    missing = client.get(f"/api/mulkiya/evaluations/{pack['id']}", headers=eval_h)
    assert missing.status_code == 404

    ready = _approved_pack()
    company = {"X-Mulkiya-Role": "company"}
    created = client.post(
        "/api/mulkiya/requests",
        headers=company,
        json={
            "evaluation_id": ready["id"],
            "plate": "1221",
            "category_id": 4,
            "entity_name": "Delete Me LLC",
        },
    )
    assert created.status_code == 200
    rid = created.json()["id"]
    dropped = client.delete(f"/api/mulkiya/requests/{rid}", headers=company)
    assert dropped.status_code == 200
    blocked = client.delete(f"/api/mulkiya/evaluations/{ready['id']}", headers=company)
    assert blocked.status_code == 400


def test_only_draft_or_approved_can_be_deleted(mkdir):
    _use_stock()
    pack = _approved_pack()
    row = create_request(
        {"evaluation_id": pack["id"], "plate": "1881", "category_id": 4, "entity_name": "Demo LLC"}
    )
    _pdf(letters_dir() / "letter.pdf")
    attach_letter(row["id"], "letter.pdf", kind="letter")
    attach_letter(row["id"], "letter.pdf", kind="licence")
    submit_request(row["id"])
    with pytest.raises(MulkiyaError, match="only a draft or an approved"):
        delete_request(row["id"], role="company")
    with pytest.raises(MulkiyaError, match="only a company"):
        delete_request(row["id"], role="reviewer-1")


def test_reviewer_and_dg_gates(mkdir):
    _use_stock()
    pack = _draft_pack()
    submitted = submit_evaluation(pack["id"], role="evaluator")
    assert submitted["status"] == "in_review"
    locked = submitted["totals"]["sum_ownership"]

    with pytest.raises(EvaluationError, match="committee has not finished"):
        decide_evaluation(pack["id"], role="dg", decision="accept", remark="too soon")

    vote_evaluation(pack["id"], role="reviewer-1", decision="accept", remark="ok one")
    with pytest.raises(EvaluationError, match="already voted"):
        vote_evaluation(pack["id"], role="reviewer-1", decision="reject", remark="again")
    vote_evaluation(pack["id"], role="reviewer-2", decision="reject", remark="high")
    mid = vote_evaluation(pack["id"], role="reviewer-3", decision="accept", remark="ok three")
    assert mid["status"] == "awaiting_dg"
    assert mid["status"] != "approved"

    done = decide_evaluation(pack["id"], role="dg", decision="accept", remark="final yes")
    assert done["status"] == "approved"
    assert done["totals"]["sum_ownership"] == locked
    feed = list_feed()
    assert feed["adtr"] and feed["adtr"][0]["kind"] == "evaluation"
    assert feed["adtr"][0]["price"] == locked
    assert feed["sms"] and "not yet sent to ADTR" in feed["sms"][0]["message"]


def test_committee_role_fills_three_votes(mkdir):
    _use_stock()
    pack = submit_evaluation(_draft_pack()["id"], role="evaluator")
    pack = vote_evaluation(pack["id"], role="committee", decision="accept", remark="a")
    pack = vote_evaluation(pack["id"], role="committee", decision="accept", remark="b")
    pack = vote_evaluation(pack["id"], role="committee", decision="accept", remark="c")
    assert pack["status"] == "awaiting_dg"
    assert set(pack["votes"]) == {"reviewer-1", "reviewer-2", "reviewer-3"}
    assert all(v["label"] == "Committee" for v in pack["votes"].values())
    with pytest.raises(EvaluationError, match="not with the committee"):
        vote_evaluation(pack["id"], role="committee", decision="accept", remark="extra")


def test_company_cannot_invent_a_plate(mkdir):
    _use_stock()
    with pytest.raises(MulkiyaError, match="approved evaluation"):
        create_request({"plate": "1221", "category_id": 4, "entity_name": "Demo LLC"})
    pack = _approved_pack()
    with pytest.raises(MulkiyaError, match="not on an approved evaluation"):
        create_request(
            {"evaluation_id": pack["id"], "plate": "9999", "category_id": 4, "entity_name": "Demo LLC"}
        )
    with pytest.raises(MulkiyaError, match="no ownership price"):
        create_request(
            {"evaluation_id": pack["id"], "plate": "3443", "category_id": 5, "entity_name": "Demo LLC"}
        )
    row = create_request(
        {"evaluation_id": pack["id"], "plate": "1221", "category_id": 4, "entity_name": "Demo LLC"}
    )
    assert row["snapshot"]["price"] == 33000
    catalog = list_catalog("1221")
    assert any(item["plate"] == "1221" and item["evaluation_id"] == pack["id"] for item in catalog)
    assert all(item["plate"] != "3443" for item in catalog)
    assert list_catalog() == []
    assert list_catalog("12") == []


def test_catalog_keeps_one_row_per_plate_and_category(mkdir):
    _use_stock()
    first = _approved_pack()
    second = _approved_pack()
    catalog = list_catalog("1221")
    keys = [(item["plate"], int(item["category_id"])) for item in catalog]
    assert keys == [("1221", 4)]
    assert catalog[0]["evaluation_id"] == second["id"]
    assert catalog[0]["evaluation_id"] != first["id"]


def test_individual_path_does_not_require_company_documents(mkdir):
    _use_stock()
    pack = _approved_pack()
    person = create_request(
        {
            "evaluation_id": pack["id"],
            "plate": "1221",
            "category_id": 4,
            "entity_name": "Amina",
            "applicant": "individual",
        }
    )
    submitted = submit_request(person["id"])
    assert submitted["status"] == "approved"
    assert submitted["has_letter"] is False
    tamm_step(person["id"], "open", role="company")
    tamm_step(person["id"], "choose", role="company")
    done = tamm_step(person["id"], "pay", role="company")
    assert done["status"] == "completed"

    company = create_request(
        {"evaluation_id": pack["id"], "plate": "1881", "category_id": 4, "entity_name": "Demo LLC"}
    )
    with pytest.raises(MulkiyaError, match="official letter"):
        submit_request(company["id"])
    _pdf(letters_dir() / "letter.pdf")
    attach_letter(company["id"], "letter.pdf", kind="letter")
    attach_letter(company["id"], "letter.pdf", kind="licence")
    waiting = submit_request(company["id"])
    assert waiting["status"] == "submitted"
    with pytest.raises(MulkiyaError, match="only an individual"):
        tamm_step(company["id"], "open", role="company")
    accepted = review_docs(company["id"], role="admin", decision="accept", remark="docs ok")
    assert accepted["status"] == "approved"
    assert accepted["itc"]["decision"] == "accept"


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

    _use_stock()
    pack = _approved_pack()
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
    missing = client.post(
        "/api/mulkiya/requests",
        headers=headers,
        json={"plate": "1221", "category_id": 4, "entity_name": "ITC Demo"},
    )
    assert missing.status_code == 422
    created = client.post(
        "/api/mulkiya/requests",
        headers=headers,
        json={
            "evaluation_id": pack["id"],
            "plate": "1221",
            "category_id": 4,
            "entity_name": "ITC Demo",
        },
    )
    assert created.status_code == 200
    rid = created.json()["id"]
    up = client.post(
        f"/api/mulkiya/requests/{rid}/letter",
        headers=headers,
        files={"file": ("letter.pdf", b"%PDF-1.1\n%%EOF\n", "application/pdf")},
    )
    assert up.status_code == 200
    client.post(
        f"/api/mulkiya/requests/{rid}/letter?kind=licence",
        headers=headers,
        files={"file": ("licence.pdf", b"%PDF-1.1\n%%EOF\n", "application/pdf")},
    )
    sub = client.post(f"/api/mulkiya/requests/{rid}/submit", headers=headers)
    assert sub.status_code == 200
    assert sub.json()["status"] == "submitted"


def test_entry_pages():
    from app import app

    client = TestClient(app)
    home = client.get("/")
    assert home.status_code == 200
    assert b"land-hero" in home.content
    assert b"land-mods" in home.content
    assert b"land-stats" in home.content
    assert b"entry-aurora" not in home.content
    assert b'data-mark="estimate"' in home.content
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
