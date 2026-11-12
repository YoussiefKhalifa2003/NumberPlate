"""Mulkiya ownership formula and workflow. Isolated from the auction sold book."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.mulkiya.history import matching_sales, reset_sales, use_sales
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
    get_request,
    letter_path,
    list_feed,
    list_requests,
    open_example,
    ownership_counts,
    review_docs,
    submit_request,
    tamm_step,
)

SALES = [
    {"plate": "1441", "category_id": 4, "pattern": "palindrome", "plate_type": "private", "sale_price": 120000, "sale_date": "2022-01-15", "n_digits": 4, "source": "auction"},
    {"plate": "1551", "category_id": 4, "pattern": "palindrome", "plate_type": "private", "sale_price": 128000, "sale_date": "2023-03-10", "n_digits": 4, "source": "auction"},
    {"plate": "1661", "category_id": 4, "pattern": "palindrome", "plate_type": "private", "sale_price": 136000, "sale_date": "2024-06-01", "n_digits": 4, "source": "auction"},
    {"plate": "1771", "category_id": 4, "pattern": "palindrome", "plate_type": "private", "sale_price": 144000, "sale_date": "2025-11-20", "n_digits": 4, "source": "auction"},
    {"plate": "1221", "category_id": 4, "pattern": "palindrome", "plate_type": "private", "sale_price": 80000, "sale_date": "2017-02-01", "n_digits": 4, "source": "auction"},
    {"plate": "1331", "category_id": 4, "pattern": "palindrome", "plate_type": "private", "sale_price": 88000, "sale_date": "2018-08-12", "n_digits": 4, "source": "auction"},
]


@pytest.fixture
def mkdir(tmp_path):
    import pandas as pd

    from src.mulkiya.books import reset_books, use_frames
    from src.mulkiya.model import reset_model, use_model

    reset_dir(tmp_path)
    use_sales(SALES)
    use_model(False)
    mk_settings.save_settings(mk_settings.default_settings())
    empty = pd.DataFrame()
    use_frames(empty, empty, empty)
    yield tmp_path
    reset_books()
    reset_sales()
    reset_model()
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


def test_pack_accepts_several_patterns_and_categories(mkdir):
    _use_stock()
    pack = _draft_pack(patterns=["palindrome", "run"], categories=[4, 5])
    assert pack["patterns"] == ["palindrome", "run"]
    assert pack["categories"] == [4, 5]
    pats = {line["pattern"] for line in pack["lines"]}
    assert "palindrome" in pats
    assert "run" in pats
    cats = {int(line["category_id"]) for line in pack["lines"]}
    assert cats <= {4, 5}


def test_pack_still_accepts_from_to_and_one_pattern(mkdir):
    _use_stock()
    pack = _draft_pack()
    assert pack["patterns"] == ["palindrome"]
    assert pack["categories"] == [4, 5]
    with pytest.raises(EvaluationError, match="pick at least one pattern"):
        create_evaluation(
            {
                "patterns": [],
                "categories": [4],
                "years": 5,
                "multiplier_pct": 25,
                "as_of": "2026-09-16",
            },
            role="evaluator",
        )
    with pytest.raises(EvaluationError, match="pick at least one category"):
        create_evaluation(
            {
                "patterns": ["palindrome"],
                "categories": [],
                "years": 5,
                "multiplier_pct": 25,
                "as_of": "2026-09-16",
            },
            role="evaluator",
        )


def _approved_pack(**kwargs):
    pack = _draft_pack(**kwargs)
    pack = submit_evaluation(pack["id"], role="evaluator")
    for i in (1, 2, 3):
        pack = vote_evaluation(pack["id"], role=f"reviewer-{i}", decision="accept", remark=f"ok {i}")
    return decide_evaluation(pack["id"], role="dg", decision="accept", remark="final yes")


def test_pricing_does_not_import_the_auction_model():
    import src.mulkiya.pricing as pricing

    src = inspect.getsource(pricing)
    assert "load_artifacts" not in src
    assert "sold.parquet" not in src
    assert "predict" not in src


def test_history_loads_auction_sales_from_parquet():
    from src.clean import DATA_DIR
    from src.mulkiya.history import load_sales

    if not (DATA_DIR / "sold.parquet").exists():
        pytest.skip("sold.parquet is not on disk")
    reset_sales()
    try:
        rows = load_sales()
    finally:
        reset_sales()
    assert rows
    assert rows[0]["source"] == "auction"
    assert int(rows[0]["sale_price"]) > 0
    assert rows[0]["pattern"]


def test_formula_average_times_25(mkdir):
    q = quote_price(plate="1221", category_id=4, pattern="palindrome", years=5, as_of="2026-09-16")
    assert q["empty"] is False
    assert q["n"] == 4
    assert q["average"] == 132000
    assert q["multiplier_pct"] == 25
    assert q["price"] == 33000
    assert q["source"] == "auction"
    assert q["remark"] is None
    assert suggest_pattern("1221") == "palindrome"
    assert suggest_pattern("1881") == "palindrome"
    assert suggest_pattern("2024") == "year"


def test_auction_model_prices_each_plate_not_the_group_mean(mkdir):
    from src.mulkiya.model import priced_quote, use_model

    def fake_mid(plate, category_id, plate_type="private"):
        return int(plate) * 100

    use_model(fake_mid)
    _use_stock()
    pack = _draft_pack(across_categories=True)
    a = next(line for line in pack["lines"] if line["plate"] == "1221")
    b = next(line for line in pack["lines"] if line["plate"] == "1881")
    assert a["evaluation_price"] == 122100
    assert b["evaluation_price"] == 188100
    assert a["evaluation_price"] != b["evaluation_price"]
    assert a["ownership_price"] == 30525
    assert a["empty"] is False
    assert a.get("source") == "model"
    assert a.get("remark") == "model"
    q = priced_quote(
        plate="1221",
        category_id=4,
        pattern="palindrome",
        years=5,
        as_of="2026-09-16",
        across_categories=True,
    )
    assert q["source"] == "model"
    assert q["average"] == 122100
    assert q["remark"] == "model"


def test_model_stays_off_when_across_categories_is_no(mkdir):
    from src.mulkiya.model import priced_quote, use_model

    def fake_mid(plate, category_id, plate_type="private"):
        return int(plate) * 100

    use_model(fake_mid)
    _use_stock()
    pack = _draft_pack(across_categories=False)
    own_1221 = next(line for line in pack["lines"] if line["plate"] == "1221")
    own_3443 = next(line for line in pack["lines"] if line["plate"] == "3443")
    assert own_1221["empty"] is False
    assert own_1221["evaluation_price"] == 132000
    assert own_1221.get("source") != "model"
    assert own_1221.get("remark") is None
    assert own_3443["empty"] is True
    assert own_3443["evaluation_price"] is None
    assert own_3443["ownership_price"] is None
    assert own_3443["remark"] == "no_sale"
    q = priced_quote(
        plate="3443",
        category_id=5,
        pattern="palindrome",
        years=5,
        as_of="2026-09-16",
        across_categories=False,
    )
    assert q["empty"] is True
    assert q["price"] is None
    assert q["remark"] == "no_sale"
    filled = priced_quote(
        plate="3443",
        category_id=5,
        pattern="palindrome",
        years=5,
        as_of="2026-09-16",
        across_categories=True,
    )
    assert filled["empty"] is False
    assert filled["source"] == "model"
    assert filled["average"] == 344300
    assert filled["remark"] == "model"


def test_live_auction_model_does_not_stamp_one_price(mkdir):
    from src.clean import DATA_DIR
    from src.mulkiya.model import model_mid, reset_model, use_model

    if not (DATA_DIR / "sold.parquet").exists():
        pytest.skip("sold.parquet is not on disk")
    reset_model()
    try:
        a = model_mid("353", 4, "private")
        b = model_mid("383", 4, "private")
        c = model_mid("10101", 4, "private")
    finally:
        use_model(False)
    if a is None or b is None:
        pytest.skip("auction model could not price these plates")
    assert a != b
    if c is not None:
        assert c != a
        assert c != b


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
    with pytest.raises(EvaluationError, match="no previous sale"):
        submit_evaluation(pack["id"], role="evaluator")


def test_category_10_is_in_the_service(mkdir):
    use_sales(
        SALES
        + [
            {
                "plate": "1010",
                "category_id": 10,
                "pattern": "palindrome",
                "plate_type": "private",
                "sale_price": 200000,
                "sale_date": "2024-01-01",
                "n_digits": 4,
                "source": "auction",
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
    assert empty[0]["remark"] == "no_sale"
    assert pack["totals"]["n_plates"] == 3
    assert pack["totals"]["n_priced"] == 2


def test_across_categories_fills_when_this_category_has_no_sale(mkdir):
    use_sales(
        SALES
        + [
            {
                "plate": "2002",
                "category_id": 6,
                "pattern": "palindrome",
                "plate_type": "private",
                "sale_price": 200000,
                "sale_date": "2024-04-01",
                "n_digits": 4,
                "source": "auction",
            }
        ],
    )
    _use_stock()
    own = _draft_pack(across_categories=False)
    pooled = _draft_pack(across_categories=True)
    own_1221 = next(line for line in own["lines"] if line["plate"] == "1221")
    own_3443 = next(line for line in own["lines"] if line["plate"] == "3443")
    pooled_1221 = next(line for line in pooled["lines"] if line["plate"] == "1221")
    pooled_3443 = next(line for line in pooled["lines"] if line["plate"] == "3443")
    assert own_1221["evaluation_price"] == 132000
    assert own_1221["remark"] is None
    assert own_3443["empty"] is True
    assert own_3443["remark"] == "no_sale"
    assert pooled_1221["evaluation_price"] == 132000
    assert pooled_1221["remark"] is None
    assert pooled_3443["empty"] is False
    assert pooled_3443["remark"] == "across"
    assert pooled_3443["evaluation_price"] == 145600
    assert pooled_3443["ownership_price"] == 36400
    assert pooled_3443["category_id"] == 5


def test_chairman_accepts_even_if_the_committee_declines(mkdir):
    _use_stock()
    pack = submit_evaluation(_draft_pack()["id"], role="evaluator")
    for i in (1, 2, 3):
        pack = vote_evaluation(pack["id"], role=f"reviewer-{i}", decision="reject", remark=f"no {i}")
    assert pack["status"] == "awaiting_dg"
    assert all(v["decision"] == "reject" for v in pack["votes"].values())
    with pytest.raises(EvaluationError, match="this evaluation is locked"):
        update_evaluation(
            pack["id"],
            {
                "pattern": "palindrome",
                "category_from": 4,
                "category_to": 5,
                "years": 5,
                "multiplier_pct": 25,
                "across_categories": False,
                "as_of": "2026-09-16",
            },
            role="evaluator",
        )
    done = decide_evaluation(pack["id"], role="dg", decision="accept", remark="chairman yes")
    assert done["status"] == "approved"
    assert list_catalog("1221")
    row = create_request(
        {"evaluation_id": pack["id"], "plate": "1221", "category_id": 4, "entity_name": "Demo LLC"}
    )
    assert row["snapshot"]["price"] == 33000


def test_chairman_decline_does_not_return_to_the_evaluator(mkdir):
    _use_stock()
    pack = _draft_pack()
    pack = submit_evaluation(pack["id"], role="evaluator")
    for i in (1, 2, 3):
        vote_evaluation(pack["id"], role=f"reviewer-{i}", decision="accept", remark=f"ok {i}")
    back = decide_evaluation(pack["id"], role="dg", decision="reject", remark="price is high")
    assert back["status"] == "rejected"
    assert back["rejection"]["flag"] is True
    assert back["rejection"]["remark"] == "price is high"
    assert list_catalog("1221") == []
    with pytest.raises(EvaluationError, match="this evaluation is locked"):
        update_evaluation(
            pack["id"],
            {
                "pattern": "palindrome",
                "category_from": 4,
                "category_to": 5,
                "years": 5,
                "multiplier_pct": 25,
                "across_categories": False,
                "as_of": "2026-09-16",
            },
            role="evaluator",
        )
    with pytest.raises(EvaluationError, match="only a draft can be submitted"):
        submit_evaluation(pack["id"], role="evaluator")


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


def test_deleting_a_pack_clears_company_requests_for_admin(mkdir):
    _use_stock()
    pack = _approved_pack()
    row = create_request(
        {"evaluation_id": pack["id"], "plate": "1881", "category_id": 4, "entity_name": "Demo LLC"}
    )
    _pdf(letters_dir() / "letter.pdf")
    attach_letter(row["id"], "letter.pdf", kind="letter")
    attach_letter(row["id"], "letter.pdf", kind="licence")
    submit_request(row["id"])
    assert any(r["id"] == row["id"] for r in list_requests("admin"))
    assert ownership_counts()["submitted"] == 1
    delete_evaluation(pack["id"], role="evaluator")
    assert list_requests("admin") == []
    assert ownership_counts()["submitted"] == 0
    assert ownership_counts()["approved"] == 0
    with pytest.raises(MulkiyaError, match="not found"):
        get_request(row["id"])


def test_admin_list_hides_requests_whose_pack_is_already_gone(mkdir):
    _use_stock()
    pack = _approved_pack()
    row = create_request(
        {"evaluation_id": pack["id"], "plate": "1881", "category_id": 4, "entity_name": "Orphan LLC"}
    )
    from src.mulkiya.store import EVALUATIONS_NAME, read_json, write_json

    kept = [p for p in read_json(EVALUATIONS_NAME, []) if p.get("id") != pack["id"]]
    write_json(EVALUATIONS_NAME, kept)
    assert list_requests("admin") == []
    assert list_requests("company") == []
    assert ownership_counts()["submitted"] == 0
    with pytest.raises(MulkiyaError, match="not found"):
        get_request(row["id"])


def test_admin_can_delete_a_submitted_request(mkdir):
    _use_stock()
    pack = _approved_pack()
    row = create_request(
        {"evaluation_id": pack["id"], "plate": "1881", "category_id": 4, "entity_name": "Demo LLC"}
    )
    _pdf(letters_dir() / "letter.pdf")
    attach_letter(row["id"], "letter.pdf", kind="letter")
    attach_letter(row["id"], "letter.pdf", kind="licence")
    submit_request(row["id"])
    gone = delete_request(row["id"], role="admin")
    assert gone["ok"] is True
    with pytest.raises(MulkiyaError, match="not found"):
        get_request(row["id"])
    assert ownership_counts()["submitted"] == 0


def test_company_deleting_approved_clears_admin_count(mkdir):
    _use_stock()
    pack = _approved_pack()
    row = create_request(
        {"evaluation_id": pack["id"], "plate": "1881", "category_id": 4, "entity_name": "Demo LLC"}
    )
    _pdf(letters_dir() / "letter.pdf")
    attach_letter(row["id"], "letter.pdf", kind="letter")
    attach_letter(row["id"], "letter.pdf", kind="licence")
    submit_request(row["id"])
    review_docs(row["id"], role="admin", decision="accept", remark="docs ok")
    assert ownership_counts()["approved"] == 1
    assert any(r["id"] == row["id"] for r in list_requests("admin"))
    delete_request(row["id"], role="company")
    assert list_requests("admin") == []
    assert ownership_counts()["approved"] == 0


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
    listed = list_catalog()
    assert {item["plate"] for item in listed} == {"1221", "1881"}
    assert {item["plate"] for item in list_catalog("12")} == {"1221"}
    assert list_catalog(category_id=5) == []
    assert list_catalog(pattern="palindrome")
    assert list_catalog(n_digits=4)


def test_catalog_keeps_one_row_per_plate_and_category(mkdir):
    _use_stock()
    first = _approved_pack()
    second = _approved_pack()
    catalog = list_catalog("1221")
    keys = [(item["plate"], int(item["category_id"])) for item in catalog]
    assert keys == [("1221", 4)]
    assert catalog[0]["evaluation_id"] == second["id"]
    assert catalog[0]["evaluation_id"] != first["id"]


def test_api_catalog_lists_all_approved_and_filters(mkdir):
    from app import app

    _use_stock()
    pack = _approved_pack()
    client = TestClient(app)
    company = {"X-Mulkiya-Role": "company"}
    listed = client.get("/api/mulkiya/catalog", headers=company)
    assert listed.status_code == 200
    plates = {row["plate"] for row in listed.json()["rows"]}
    assert plates == {"1221", "1881"}
    assert listed.json()["n"] == 2
    pal = client.get("/api/mulkiya/catalog?pattern=palindrome&n_digits=4", headers=company)
    assert {row["plate"] for row in pal.json()["rows"]} == {"1221", "1881"}
    empty = client.get("/api/mulkiya/catalog?category_id=5", headers=company)
    assert empty.json()["rows"] == []
    prefix = client.get("/api/mulkiya/catalog?q=12", headers=company)
    assert {row["plate"] for row in prefix.json()["rows"]} == {"1221"}
    assert prefix.json()["rows"][0]["evaluation_id"] == pack["id"]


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
    assert b"entry-aurora" in signin.content
    for form in (b'data-form="signin"', b'data-form="signup"', b'data-form="forgot"', b'data-form="reset"'):
        assert form in signin.content
    # No ready-made seats and no simulated UAE Pass any more.
    assert b"in-uae" not in signin.content
    assert b"data-demo-role" not in signin.content
    desk = client.get("/app")
    assert desk.status_code == 200
    assert b'id="panel-own"' in desk.content
    assert b"/static/brand/tatweer-logo.png" in desk.content
    assert b"own-role" not in desk.content
    assert b"user-menu" in desk.content


# ---------------------------------------------------------------- accounts own their requests


def test_company_only_sees_and_touches_its_own_requests(mkdir):
    _use_stock()
    pack = _approved_pack()
    mine = create_request(
        {"evaluation_id": pack["id"], "plate": "1881", "category_id": 4, "entity_name": "Alpha LLC"}, owner="u-alpha"
    )
    theirs = create_request(
        {"evaluation_id": pack["id"], "plate": "1881", "category_id": 4, "entity_name": "Beta LLC"}, owner="u-beta"
    )
    assert mine["id"] != theirs["id"], "the same plate opened by another company is a separate request"
    assert [r["id"] for r in list_requests("company", "u-alpha")] == [mine["id"]]
    assert {r["id"] for r in list_requests("admin")} == {mine["id"], theirs["id"]}
    with pytest.raises(MulkiyaError, match="not found"):
        get_request(theirs["id"], role="company", owner="u-alpha")
    with pytest.raises(MulkiyaError, match="not found"):
        delete_request(theirs["id"], role="company", owner="u-alpha")
    with pytest.raises(MulkiyaError, match="not found"):
        attach_letter(theirs["id"], "x.pdf", role="company", kind="letter", owner="u-alpha")
    assert get_request(mine["id"], role="company", owner="u-alpha")["entity_name"] == "Alpha LLC"


def test_reading_requests_never_deletes_rows_or_files(mkdir):
    from src.mulkiya.store import EVALUATIONS_NAME, REQUESTS_NAME, read_json, write_json

    _use_stock()
    pack = _approved_pack()
    row = create_request({"evaluation_id": pack["id"], "plate": "1881", "category_id": 4, "entity_name": "Keep LLC"})
    letter = f"{row['id']}-letter.pdf"
    _pdf(letters_dir() / letter)
    attach_letter(row["id"], letter, kind="letter")
    write_json(EVALUATIONS_NAME, [p for p in read_json(EVALUATIONS_NAME, []) if p.get("id") != pack["id"]])
    assert list_requests("admin") == []
    ownership_counts()
    assert [r["id"] for r in read_json(REQUESTS_NAME, [])] == [row["id"]]
    assert (letters_dir() / letter).exists()


def test_recalculated_request_stays_on_the_list(mkdir):
    from src.mulkiya.workflow import recalculate

    _use_stock()
    pack = _approved_pack()
    row = create_request(
        {"evaluation_id": pack["id"], "plate": "1881", "category_id": 4, "entity_name": "Recalc LLC"}, owner="u-r"
    )
    for kind in ("letter", "licence"):
        name = f"{row['id']}-{kind}.pdf"
        _pdf(letters_dir() / name)
        attach_letter(row["id"], name, kind=kind, owner="u-r")
    submit_request(row["id"], owner="u-r")
    review_docs(row["id"], role="admin", decision="accept", remark="papers fine")
    child = recalculate(row["id"], role="admin")
    assert child["evaluation_id"] == pack["id"]
    assert child["owner_id"] == "u-r"
    assert {row["id"], child["id"]} <= {r["id"] for r in list_requests("admin")}
    assert child["id"] in {r["id"] for r in list_requests("company", "u-r")}


def test_extra_documents_get_their_own_files(mkdir):
    from app import app
    from src.mulkiya.store import REQUESTS_NAME, read_json

    _use_stock()
    pack = _approved_pack()
    extras = [{"entity_type": "all", "label": "Board resolution"}, {"entity_type": "all", "label": "Power of attorney"}]
    mk_settings.save_settings({**mk_settings.default_settings(), "extra_docs": extras})
    client = TestClient(app)
    h = {"X-Mulkiya-Role": "company"}
    row = client.post(
        "/api/mulkiya/requests",
        json={"evaluation_id": pack["id"], "plate": "1881", "category_id": 4, "entity_name": "Docs LLC"},
        headers=h,
    ).json()
    pdf = b"%PDF-1.1\n%%EOF\n"
    for label in ("Board resolution", "Power of attorney"):
        res = client.post(
            f"/api/mulkiya/requests/{row['id']}/letter",
            params={"kind": "extra", "label": label},
            files={"file": ("doc.pdf", pdf, "application/pdf")},
            headers=h,
        )
        assert res.status_code == 200, res.text
    saved = next(r for r in read_json(REQUESTS_NAME, []) if r["id"] == row["id"])
    names = [x["name"] for x in saved["extra_files"]]
    assert len(names) == 2 and len(set(names)) == 2
    assert all((letters_dir() / n).exists() for n in names)
    fake = client.post(
        f"/api/mulkiya/requests/{row['id']}/letter",
        params={"kind": "letter"},
        files={"file": ("doc.pdf", b"not a pdf", "application/pdf")},
        headers=h,
    )
    assert fake.status_code == 400
    ghost = client.post(
        "/api/mulkiya/requests/mk-nothere/letter",
        params={"kind": "letter"},
        files={"file": ("doc.pdf", pdf, "application/pdf")},
        headers=h,
    )
    assert ghost.status_code == 404
    assert not (letters_dir() / "mk-nothere-letter.pdf").exists()
