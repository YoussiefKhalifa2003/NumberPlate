"""Estimate a plate price and list sold plates."""

from __future__ import annotations

import json
import mimetypes
from pathlib import Path
from queue import Queue
from threading import Thread

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import pandas as pd

from src.clean import CATEGORY_TITLES, DATA_DIR
from src.inventory import EXAMPLES_PATH
from src.dashboard import (
    CompareError,
    FILTER_PATTERNS,
    auction_pattern_prices,
    auction_catalog,
    auction_event,
    compare as market_compare,
    overview as market_overview,
    series as market_series,
    timeline as market_timeline,
)
from src.predict import (
    estimate_price,
    load_artifacts,
    parse_iso_date,
    predict_plate,
    _auction_label,
    _safe_auction_no,
    _safe_str,
)
from src.queries import QueryError, available_query, sold_query
from src.strategy import StrategyError, export_csv, historic_hint, plan_lots
from src.mulkiya.patterns import PATTERNS as MULKIYA_PATTERNS, suggest_pattern as mulkiya_suggest_pattern
from src.mulkiya.pricing import QuoteError
from src.mulkiya.model import priced_quote as mulkiya_quote
from src.mulkiya.settings import (
    ENTITY_TYPES,
    KINDS as MULKIYA_KINDS,
    allowed_categories,
    load_settings as mulkiya_load_settings,
    reviewer_ids,
    save_settings as mulkiya_save_settings,
)
from src.mulkiya.store import letters_dir
from src.mulkiya.books import activity as mulkiya_activity
from src.mulkiya.books import combination_sales
from src.mulkiya.books import lookup as mulkiya_lookup
from src.mulkiya.books import mover_facets as mulkiya_mover_facets
from src.mulkiya.books import move_line as mulkiya_move_line
from src.mulkiya.books import move_story as mulkiya_move_story
from src.mulkiya.books import movers as mulkiya_movers
from src.mulkiya.books import ownership_desk as mulkiya_ownership_desk
from src.mulkiya.evaluations import (
    EvaluationError,
    create_evaluation as mulkiya_create_eval,
    decide_evaluation as mulkiya_decide_eval,
    delete_evaluation as mulkiya_delete_eval,
    get_evaluation as mulkiya_get_eval,
    list_catalog as mulkiya_catalog,
    list_evaluations as mulkiya_list_evals,
    submit_evaluation as mulkiya_submit_eval,
    update_evaluation as mulkiya_update_eval,
    vote_evaluation as mulkiya_vote_eval,
)
from src.mulkiya.workflow import (
    MulkiyaError,
    attach_letter,
    create_request as mulkiya_create,
    decide as mulkiya_decide,
    evaluate_request as mulkiya_evaluate,
    mark_itc as mulkiya_mark_itc,
    tamm_step as mulkiya_tamm,
    ownership_counts as mulkiya_ownership_counts,
    get_request as mulkiya_get,
    letter_path as mulkiya_letter_path,
    list_feed as mulkiya_feed,
    delete_request as mulkiya_delete,
    list_requests as mulkiya_list,
    recalculate as mulkiya_recalculate,
    refresh_quote as mulkiya_refresh_quote,
    open_example as mulkiya_open_example,
    review_docs as mulkiya_review_docs,
    submit_request as mulkiya_submit,
    update_draft as mulkiya_update,
    vote as mulkiya_vote,
)

mimetypes.add_type("font/ttf", ".ttf")

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"

app = FastAPI(title="Plate price")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class PredictIn(BaseModel):
    number: str = Field(min_length=1, max_length=6)
    plate_type: str = "private"
    category_id: int = 17
    target_date: str | None = None


class CompareSideIn(BaseModel):
    year: int | None = None
    auction: int | None = None
    channel: str | None = None


class CompareIn(BaseModel):
    plate_type: str = "all"
    digits: int | None = None
    pattern: str | None = None
    a: CompareSideIn
    b: CompareSideIn


class StrategyIn(BaseModel):
    plate_type: str = "all"
    auction_date: str
    target_aed: int
    n_lots: int
    seed: int | None = None
    lang: str = "en"
    kind_mix: dict[str, int] | None = None
    prefer_patterns: list[str] | None = None


_NO_STORE = {"Cache-Control": "no-store, max-age=0"}


@app.get("/")
def landing():
    return FileResponse(STATIC / "landing.html", headers=_NO_STORE)


@app.get("/signin")
def signin():
    return FileResponse(STATIC / "signin.html", headers=_NO_STORE)


@app.get("/app")
def index():
    return FileResponse(STATIC / "index.html", headers=_NO_STORE)


@app.get("/api/meta")
def meta():
    art, _, inv = load_artifacts()
    market = json.loads((DATA_DIR / "market.json").read_text(encoding="utf-8"))
    inv_cats = (
        inv[inv["plate_type"] == "private"][["category_id"]]
        .drop_duplicates()
        .sort_values("category_id")
    )
    cat_map = {int(c["category_id"]): c["category_title"] for c in art["categories"]}
    for cid in inv_cats["category_id"].tolist():
        cat_map.setdefault(int(cid), CATEGORY_TITLES.get(int(cid), f"Category {int(cid)}"))
    categories = [{"category_id": k, "category_title": v} for k, v in sorted(cat_map.items())]
    examples = []
    if EXAMPLES_PATH.exists():
        examples = json.loads(EXAMPLES_PATH.read_text(encoding="utf-8"))
    return {
        "categories": categories,
        "types": [
            {"id": "private", "label": "Private"},
            {"id": "classic", "label": "Classic"},
            {"id": "motorcycle", "label": "Motorcycle"},
        ],
        "holdout": market.get("holdout", {}),
        "date_min": market["date_min"],
        "date_max": market["date_max"],
        "n_sales": market["n_sales"],
        "n_unsold": int(len(inv)),
        "examples": examples,
        "sources": [
            {
                "id": "sold_book",
                "n": int(market["n_sales"]),
                "date_min": market["date_min"],
                "date_max": market["date_max"],
            },
            {"id": "inventory", "n": int(len(inv))},
        ],
    }


@app.get("/api/market")
def market():
    return json.loads((DATA_DIR / "market.json").read_text(encoding="utf-8"))


def _market_channel(channel: str | None) -> str | None:
    if not channel:
        return None
    if channel not in ("live", "electronic"):
        raise HTTPException(400, "Unknown channel")
    return channel


def _market_pattern(pattern: str | None) -> str | None:
    if not pattern:
        return None
    if pattern not in FILTER_PATTERNS:
        raise HTTPException(400, "Unknown pattern")
    return pattern


@app.get("/api/market/pattern-prices")
def market_pattern_prices():
    return {"rows": auction_pattern_prices()}


@app.get("/api/market/combinations")
def market_combinations():
    return {"rows": combination_sales()}


@app.get("/api/market/overview")
def market_overview_route(
    plate_type: str = "private",
    digits: int | None = None,
    year: str | None = None,
    channel: str | None = None,
    pattern: str | None = None,
    price_min: int | None = None,
    price_max: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    category_id: int | None = None,
):
    if plate_type not in ("private", "classic", "motorcycle", "all"):
        raise HTTPException(400, "Unknown plate kind")
    if year not in (None, "", "all"):
        if not str(year).isdigit():
            raise HTTPException(400, "Year must be a number or 'all'")
        year = int(year)
    return market_overview(
        plate_type,
        digits,
        year,
        _market_channel(channel),
        _market_pattern(pattern),
        price_min=price_min,
        price_max=price_max,
        date_from=date_from or None,
        date_to=date_to or None,
        category_id=category_id,
    )


@app.get("/api/market/timeline")
def market_timeline_route(
    plate_type: str = "private",
    digits: int | None = None,
    channel: str | None = None,
    pattern: str | None = None,
    category_id: int | None = None,
):
    if plate_type not in ("private", "classic", "motorcycle", "all"):
        raise HTTPException(400, "Unknown plate kind")
    return market_timeline(plate_type, digits, _market_channel(channel), _market_pattern(pattern), category_id)


@app.get("/api/market/series")
def market_series_route(
    plate_type: str = "private",
    digits: int | None = None,
    year: str | None = None,
    month: int | None = None,
    group_by: str = "digits",
    channel: str | None = None,
    pattern: str | None = None,
    category_id: int | None = None,
):
    if plate_type not in ("private", "classic", "motorcycle", "all"):
        raise HTTPException(400, "Unknown plate kind")
    if group_by not in ("digits", "category", "channel", "pattern", "kind"):
        raise HTTPException(400, "Unknown group")
    if month is not None and not (1 <= month <= 12):
        raise HTTPException(400, "Month must be 1 to 12")
    if year not in (None, "", "all"):
        if not str(year).isdigit():
            raise HTTPException(400, "Year must be a number or 'all'")
        year = int(year)
    return market_series(
        plate_type,
        digits,
        year,
        month,
        group_by,
        _market_channel(channel),
        _market_pattern(pattern),
        category_id,
    )


@app.get("/api/market/auction")
def market_auction_route(
    year: int,
    auction: int,
    plate_type: str = "private",
    digits: int | None = None,
    channel: str | None = None,
    pattern: str | None = None,
    category_id: int | None = None,
):
    if plate_type not in ("private", "classic", "motorcycle", "all"):
        raise HTTPException(400, "Unknown plate kind")
    data = auction_event(
        year,
        auction,
        plate_type,
        digits,
        _market_channel(channel),
        _market_pattern(pattern),
        category_id,
    )
    if not data.get("n"):
        raise HTTPException(404, "No sales for that auction")
    return data


@app.get("/api/market/auctions")
def market_auctions_route(plate_type: str = "all"):
    if plate_type not in ("private", "classic", "motorcycle", "all"):
        raise HTTPException(400, "Unknown plate kind")
    return {"auctions": auction_catalog(plate_type)}


def _compare_side(side: CompareSideIn) -> dict:
    out: dict = {}
    if side.year is not None:
        out["year"] = int(side.year)
    if side.auction is not None:
        if side.year is None:
            raise HTTPException(400, "An auction needs its year")
        out["auction"] = int(side.auction)
    if side.channel:
        out["channel"] = _market_channel(side.channel)
    if not out:
        raise HTTPException(400, "Each side needs a year, an auction, or a channel")
    return out


@app.post("/api/market/compare")
def market_compare_route(body: CompareIn):
    if body.plate_type not in ("private", "classic", "motorcycle", "all"):
        raise HTTPException(400, "Unknown plate kind")
    if body.digits is not None and not (1 <= body.digits <= 5):
        raise HTTPException(400, "Digits must be 1 to 5")
    try:
        return market_compare(
            _compare_side(body.a),
            _compare_side(body.b),
            body.plate_type,
            body.digits,
            _market_pattern(body.pattern),
        )
    except CompareError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/predict")
def predict(body: PredictIn):
    raw = body.number.strip().replace(" ", "")
    if not raw.isdigit():
        raise HTTPException(400, "Enter digits only")
    n = int(raw)
    if n < 1 or n > 99999:
        raise HTTPException(400, "Plates here are 1 to 5 digits")
    target = (body.target_date or "").strip() or None
    if target:
        try:
            parse_iso_date(target)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    try:
        return predict_plate(n, body.plate_type, body.category_id, target_date=target)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/sold")
def sold(
    plate_type: str = "all",
    digits: int | None = None,
    category_id: int | None = None,
    channel: str = "",
    pattern: str = "",
    q: str = "",
    auction: str = "",
    year: str = "",
    sort: str = "date",
    mix: bool = True,
    offset: int = 0,
    limit: int = Query(default=40, le=100),
):
    _, df, _ = load_artifacts()
    try:
        view = sold_query(
            df,
            plate_type=plate_type,
            digits=digits,
            category_id=category_id,
            channel=channel,
            pattern=pattern,
            q=q,
            auction=auction,
            year=year,
            sort=sort,
            mix=mix,
        )
    except QueryError as exc:
        raise HTTPException(400, str(exc)) from exc
    total = int(len(view))
    page = view.iloc[offset : offset + limit]
    rows = []
    for r in page.itertuples():
        rows.append(
            {
                "plate_number": str(int(r.plate_number)),
                "plate_type": str(r.plate_type),
                "category_title": r.category_title,
                "category_id": int(r.category_id),
                "sale_value": int(r.sale_value),
                "sale_date": str(r.sale_date.date()),
                "n_digits": int(r.n_digits),
                "auction_number": _safe_auction_no(getattr(r, "auction_number", 0)),
                "auction_type": _auction_label(getattr(r, "auction_type", "")),
                "plate_source": _safe_str(getattr(r, "plate_source", ""), "Abu Dhabi"),
                "color_in_file": _safe_str(getattr(r, "color_raw", "")),
                "source": "Premium numbers sold at auction.xlsx",
            }
        )
    return {"total": total, "rows": rows}


@app.get("/api/strategy/hint")
def strategy_hint(auction_date: str | None = None, month: int | None = None, plate_type: str = "all"):
    try:
        return historic_hint(month, plate_type, auction_date)
    except StrategyError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/strategy")
def strategy_plan(body: StrategyIn):
    try:
        return plan_lots(
            body.plate_type,
            None,
            body.target_aed,
            body.n_lots,
            body.seed,
            body.lang,
            auction_date=body.auction_date,
            kind_mix=body.kind_mix,
            prefer_patterns=body.prefer_patterns,
        )
    except StrategyError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/strategy/progress")
def strategy_progress(body: StrategyIn):
    q: Queue = Queue()

    def worker() -> None:
        try:
            def on_stage(ev: dict) -> None:
                q.put(ev)

            plan = plan_lots(
                body.plate_type,
                None,
                body.target_aed,
                body.n_lots,
                body.seed,
                body.lang,
                auction_date=body.auction_date,
                kind_mix=body.kind_mix,
                prefer_patterns=body.prefer_patterns,
                on_stage=on_stage,
            )
            q.put({"stage": "done", "plan": plan})
        except StrategyError as exc:
            q.put({"stage": "error", "detail": str(exc)})
        except Exception as exc:
            q.put({"stage": "error", "detail": str(exc)})
        finally:
            q.put(None)

    Thread(target=worker, daemon=True).start()

    def lines():
        while True:
            ev = q.get()
            if ev is None:
                break
            yield json.dumps(ev, ensure_ascii=False, default=str) + "\n"

    return StreamingResponse(
        lines(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/strategy/export")
def strategy_export_saved(body: dict):
    csv_body, filename = export_csv(body)
    return Response(
        content=csv_body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/strategy/export")
def strategy_export(
    auction_date: str,
    target_aed: int,
    n_lots: int,
    plate_type: str = "all",
    seed: int | None = None,
    lang: str = "en",
    n_private: int | None = None,
    n_classic: int | None = None,
    n_motorcycle: int | None = None,
    prefer_patterns: str = "",
):
    mix = None
    if n_private is not None or n_classic is not None or n_motorcycle is not None:
        mix = {
            "private": int(n_private or 0),
            "classic": int(n_classic or 0),
            "motorcycle": int(n_motorcycle or 0),
        }
        if sum(mix.values()) != int(n_lots):
            mix = None
    prefer = [p.strip() for p in prefer_patterns.split(",") if p.strip()]
    try:
        payload = plan_lots(
            plate_type,
            None,
            target_aed,
            n_lots,
            seed,
            lang,
            auction_date=auction_date,
            kind_mix=mix,
            prefer_patterns=prefer or None,
        )
    except StrategyError as exc:
        raise HTTPException(400, str(exc)) from exc
    csv_body, filename = export_csv(payload)
    return Response(
        content=csv_body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/available")
def available(
    plate_type: str = "all",
    digits: int | None = None,
    category_id: int | None = None,
    pattern: str = "",
    q: str = "",
    offset: int = 0,
    limit: int = Query(default=40, le=100),
):
    art, sold, inv = load_artifacts()
    try:
        view = available_query(
            inv,
            plate_type=plate_type,
            digits=digits,
            category_id=category_id,
            pattern=pattern,
            q=q,
        )
    except QueryError as exc:
        raise HTTPException(400, str(exc)) from exc
    total = int(len(view))
    page = view.iloc[offset : offset + limit]
    rows = []
    for r in page.itertuples():
        priced = estimate_price(
            int(r.plate_number),
            str(r.plate_type),
            int(r.category_id),
            art=art,
            sold=sold,
            inv=inv,
        )
        rows.append(
            {
                "plate_number": str(int(r.plate_number)),
                "plate_type": str(r.plate_type),
                "category_title": r.category_title,
                "category_id": int(r.category_id),
                "n_digits": int(r.n_digits),
                "distinction_grade": str(r.distinction_grade),
                "transferable": bool(int(r.transferable)),
                "estimated_price": priced["mid"],
            }
        )
    return {"total": total, "rows": rows}


def _mulkiya_http(exc: Exception) -> HTTPException:
    return HTTPException(400, str(exc))


def _mulkiya_role(request: Request) -> str:
    role = (request.headers.get("x-mulkiya-role") or request.query_params.get("role") or "company").strip()
    cfg = mulkiya_load_settings()
    allowed = {"company", "evaluator", "dg", "admin", "committee", *reviewer_ids(cfg)}
    if role not in allowed:
        raise HTTPException(400, "unknown role")
    return role


class MulkiyaQuoteIn(BaseModel):
    plate: str = Field(min_length=1, max_length=6)
    category_id: int
    pattern: str | None = None
    years: int | None = None
    multiplier_pct: int | None = None
    as_of: str | None = None
    across_categories: bool = False


class MulkiyaRequestIn(BaseModel):
    evaluation_id: str = Field(min_length=1, max_length=40)
    plate: str = Field(min_length=1, max_length=6)
    category_id: int
    plate_type: str = "private"
    pattern: str | None = None
    years: int | None = None
    entity_type: str = "private"
    entity_name: str = Field(min_length=1, max_length=120)
    applicant: str = "company"


class MulkiyaEvaluationIn(BaseModel):
    pattern: str | None = None
    patterns: list[str] | None = None
    category_from: int | None = None
    category_to: int | None = None
    categories: list[int] | None = None
    years: int
    multiplier_pct: int
    across_categories: bool = False
    as_of: str | None = None


class MulkiyaDraftIn(BaseModel):
    plate: str | None = None
    category_id: int | None = None
    plate_type: str | None = None
    pattern: str | None = None
    years: int | None = None
    entity_type: str | None = None
    entity_name: str | None = None
    applicant: str | None = None


class MulkiyaVoteIn(BaseModel):
    decision: str
    remark: str = Field(min_length=1, max_length=500)


class MulkiyaSettingsIn(BaseModel):
    multiplier_pct: int | None = None
    default_years: int | None = None
    year_options: list[int] | None = None
    percent_options: list[int] | None = None
    include_category_10: bool | None = None
    reviewer_count: int | None = None
    reviewer_names: list[str] | None = None
    support_contact: str | None = None
    extra_docs: list[dict] | None = None
    users: list[dict] | None = None


@app.get("/api/mulkiya/lookup")
def mulkiya_lookup_route(plate: str, category_id: int, request: Request):
    _mulkiya_role(request)
    try:
        return mulkiya_lookup(plate, category_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/mulkiya/ownership")
def mulkiya_ownership_route(request: Request):
    _mulkiya_role(request)
    return mulkiya_ownership_desk()


@app.get("/api/mulkiya/activity")
def mulkiya_activity_route(request: Request):
    _mulkiya_role(request)
    return mulkiya_activity()


@app.get("/api/mulkiya/movers")
def mulkiya_movers_route(
    request: Request,
    min_moves: int = 2,
    moves: int | None = None,
    plate_type: str = "all",
    digit_class: str = "",
    category_id: int | None = None,
    categories: str = "",
    digits: str = "",
    patterns: str = "",
    q: str = "",
    sort: str = "moves",
    offset: int = 0,
    limit: int = 50,
):
    _mulkiya_role(request)
    if plate_type not in ("private", "classic", "motorcycle", "all", ""):
        raise HTTPException(400, "Unknown plate kind")
    if sort not in ("moves", "recent", "plate"):
        raise HTTPException(400, "Unknown sort")
    try:
        return mulkiya_movers(
            min_moves=min_moves,
            moves=moves,
            plate_type=plate_type,
            digit_class=digit_class,
            category_id=category_id,
            categories=_csv_ints(categories),
            digits=_csv_ints(digits),
            patterns=_csv_text(patterns),
            q=q,
            sort=sort,
            offset=offset,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _csv_ints(raw: str) -> list[int] | None:
    text = str(raw or "").strip()
    if not text:
        return None
    return [int(part) for part in text.split(",") if part.strip()]


def _csv_text(raw: str) -> list[str] | None:
    text = str(raw or "").strip()
    if not text:
        return None
    return [part.strip() for part in text.split(",") if part.strip()]


@app.get("/api/mulkiya/moves/story")
def mulkiya_move_story_route(
    request: Request,
    months: str = "",
    year_a: int | None = None,
    year_b: int | None = None,
    digits: str = "",
    categories: str = "",
    patterns: str = "",
    plate_type: str = "",
):
    _mulkiya_role(request)
    try:
        return mulkiya_move_story(
            months=_csv_ints(months),
            year_a=year_a,
            year_b=year_b,
            digits=_csv_ints(digits),
            categories=_csv_ints(categories),
            patterns=_csv_text(patterns),
            plate_type=plate_type or None,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/mulkiya/moves/line")
def mulkiya_move_line_route(request: Request, year: int | None = None, month: int | None = None):
    _mulkiya_role(request)
    if year is not None and not (2000 <= int(year) <= 2100):
        raise HTTPException(400, "Unknown year")
    try:
        return mulkiya_move_line(year=year, month=month)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/mulkiya/movers/facets")
def mulkiya_mover_facets_route(request: Request):
    _mulkiya_role(request)
    return mulkiya_mover_facets()


@app.get("/api/mulkiya/meta")
def mulkiya_meta(request: Request):
    role = _mulkiya_role(request)
    cfg = mulkiya_load_settings()
    cats = allowed_categories(cfg)
    return {
        "role": role,
        "settings": cfg,
        "categories": [{"category_id": c, "category_title": f"Category {c}"} for c in cats],
        "patterns": list(MULKIYA_PATTERNS),
        "kinds": list(MULKIYA_KINDS),
        "entity_types": list(ENTITY_TYPES),
        "reviewer_ids": reviewer_ids(cfg),
        "source": "auction",
        "payment": "out_of_poc",
    }


@app.get("/api/mulkiya/settings")
def mulkiya_settings_get(request: Request):
    _mulkiya_role(request)
    return mulkiya_load_settings()


@app.put("/api/mulkiya/settings")
def mulkiya_settings_put(body: MulkiyaSettingsIn, request: Request):
    role = _mulkiya_role(request)
    if role != "admin":
        raise HTTPException(403, "only admin can change settings")
    current = mulkiya_load_settings()
    patch = body.model_dump(exclude_none=True)
    current.update(patch)
    return mulkiya_save_settings(current)


@app.post("/api/mulkiya/quote")
def mulkiya_quote_route(body: MulkiyaQuoteIn):
    try:
        return mulkiya_quote(
            plate=body.plate,
            category_id=body.category_id,
            pattern=body.pattern,
            years=body.years,
            multiplier_pct=body.multiplier_pct,
            as_of=body.as_of,
            across_categories=body.across_categories,
        )
    except QuoteError as exc:
        raise _mulkiya_http(exc) from exc


@app.get("/api/mulkiya/example")
def mulkiya_example(category_id: int | None = None, years: int | None = None):
    try:
        return mulkiya_open_example(category_id=category_id, years=years)
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.get("/api/mulkiya/suggest")
def mulkiya_suggest(plate: str):
    n = str(plate or "").strip()
    if not n.isdigit() or not (1 <= len(n) <= 6):
        raise HTTPException(400, "plate must be 1 to 6 digits")
    return {"plate": n, "pattern": mulkiya_suggest_pattern(n)}


@app.get("/api/mulkiya/requests")
def mulkiya_requests_list(request: Request):
    role = _mulkiya_role(request)
    return {"rows": mulkiya_list(role)}


@app.post("/api/mulkiya/requests")
def mulkiya_requests_create(body: MulkiyaRequestIn, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_create(body.model_dump(), role=role)
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.delete("/api/mulkiya/requests/{request_id}")
def mulkiya_requests_delete(request_id: str, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_delete(request_id, role=role)
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.get("/api/mulkiya/requests/{request_id}")
def mulkiya_requests_get(request_id: str, request: Request):
    _mulkiya_role(request)
    try:
        return mulkiya_get(request_id)
    except MulkiyaError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.patch("/api/mulkiya/requests/{request_id}")
def mulkiya_requests_patch(request_id: str, body: MulkiyaDraftIn, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_update(request_id, body.model_dump(exclude_none=True), role=role)
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.post("/api/mulkiya/requests/{request_id}/quote")
def mulkiya_requests_quote(request_id: str, request: Request):
    _mulkiya_role(request)
    try:
        return mulkiya_refresh_quote(request_id)
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.post("/api/mulkiya/requests/{request_id}/letter")
async def mulkiya_requests_letter(
    request_id: str,
    request: Request,
    file: UploadFile = File(...),
    kind: str = "letter",
    label: str = "",
):
    role = _mulkiya_role(request)
    name = (file.filename or "letter.pdf").lower()
    if not name.endswith(".pdf"):
        raise HTTPException(400, "the official letter must be a PDF")
    data = await file.read()
    if not data:
        raise HTTPException(400, "empty file")
    if len(data) > 8 * 1024 * 1024:
        raise HTTPException(400, "file is too large")
    safe_kind = kind if kind in ("letter", "licence", "rep_card", "extra") else "letter"
    stored = f"{request_id}-{safe_kind}.pdf"
    dest = letters_dir() / stored
    dest.write_bytes(data)
    try:
        return attach_letter(request_id, stored, role=role, kind=safe_kind, label=label)
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.get("/api/mulkiya/requests/{request_id}/letter")
def mulkiya_requests_letter_get(
    request_id: str,
    request: Request,
    kind: str = "letter",
    label: str = "",
):
    _mulkiya_role(request)
    try:
        path = mulkiya_letter_path(request_id, kind=kind, label=label)
    except MulkiyaError as exc:
        raise HTTPException(404, str(exc)) from exc
    return FileResponse(path, media_type="application/pdf", filename="official-letter.pdf")


class MulkiyaEvalIn(BaseModel):
    years: int
    multiplier_pct: int
    category_id: int | None = None
    pattern: str | None = None


class MulkiyaItcIn(BaseModel):
    signed: bool = False
    paid: bool = False


@app.post("/api/mulkiya/requests/{request_id}/evaluate")
def mulkiya_requests_evaluate(request_id: str, body: MulkiyaEvalIn, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_evaluate(request_id, body.model_dump(exclude_none=True), role=role)
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.post("/api/mulkiya/requests/{request_id}/tamm")
def mulkiya_requests_tamm(request_id: str, request: Request, step: str = "open"):
    role = _mulkiya_role(request)
    try:
        return mulkiya_tamm(request_id, step, role=role)
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.post("/api/mulkiya/requests/{request_id}/itc")
def mulkiya_requests_itc(request_id: str, body: MulkiyaItcIn, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_mark_itc(request_id, role=role, signed=body.signed, paid=body.paid)
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.post("/api/mulkiya/requests/{request_id}/review")
def mulkiya_requests_review(request_id: str, body: MulkiyaVoteIn, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_review_docs(request_id, role=role, decision=body.decision, remark=body.remark)
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.get("/api/mulkiya/evaluations")
def mulkiya_evaluations_list(request: Request):
    role = _mulkiya_role(request)
    return {"rows": mulkiya_list_evals(role)}


@app.post("/api/mulkiya/evaluations")
def mulkiya_evaluations_create(body: MulkiyaEvaluationIn, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_create_eval(body.model_dump(), role=role)
    except EvaluationError as exc:
        raise _mulkiya_http(exc) from exc


@app.get("/api/mulkiya/evaluations/{evaluation_id}")
def mulkiya_evaluations_get(evaluation_id: str, request: Request):
    _mulkiya_role(request)
    try:
        return mulkiya_get_eval(evaluation_id)
    except EvaluationError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.delete("/api/mulkiya/evaluations/{evaluation_id}")
def mulkiya_evaluations_delete(evaluation_id: str, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_delete_eval(evaluation_id, role=role)
    except EvaluationError as exc:
        raise _mulkiya_http(exc) from exc


@app.patch("/api/mulkiya/evaluations/{evaluation_id}")
def mulkiya_evaluations_patch(evaluation_id: str, body: MulkiyaEvaluationIn, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_update_eval(evaluation_id, body.model_dump(), role=role)
    except EvaluationError as exc:
        raise _mulkiya_http(exc) from exc


@app.post("/api/mulkiya/evaluations/{evaluation_id}/submit")
def mulkiya_evaluations_submit(evaluation_id: str, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_submit_eval(evaluation_id, role=role)
    except EvaluationError as exc:
        raise _mulkiya_http(exc) from exc


@app.post("/api/mulkiya/evaluations/{evaluation_id}/vote")
def mulkiya_evaluations_vote(evaluation_id: str, body: MulkiyaVoteIn, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_vote_eval(evaluation_id, role=role, decision=body.decision, remark=body.remark)
    except EvaluationError as exc:
        raise _mulkiya_http(exc) from exc


@app.post("/api/mulkiya/evaluations/{evaluation_id}/decide")
def mulkiya_evaluations_decide(evaluation_id: str, body: MulkiyaVoteIn, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_decide_eval(evaluation_id, role=role, decision=body.decision, remark=body.remark)
    except EvaluationError as exc:
        raise _mulkiya_http(exc) from exc


@app.get("/api/mulkiya/catalog")
def mulkiya_catalog_route(
    request: Request,
    q: str = "",
    pattern: str | None = None,
    category_id: str | None = None,
    n_digits: str | None = None,
    plate_type: str | None = None,
):
    _mulkiya_role(request)
    try:
        cid = int(category_id) if category_id not in (None, "") else None
    except (TypeError, ValueError):
        raise HTTPException(400, "category is required") from None
    try:
        length = int(n_digits) if n_digits not in (None, "") else None
    except (TypeError, ValueError):
        raise HTTPException(400, "digits must be a number") from None
    rows = mulkiya_catalog(
        q=q,
        pattern=pattern,
        category_id=cid,
        n_digits=length,
        plate_type=plate_type,
    )
    return {"rows": rows, "more": 0, "n": len(rows)}


class ManualSaleIn(BaseModel):
    plate: str
    category_id: int
    plate_type: str = "private"
    sale_date: str
    channel: str = "live"
    sale_value: int


@app.post("/api/admin/sales")
def admin_add_sale(body: ManualSaleIn, request: Request):
    if _mulkiya_role(request) != "admin":
        raise HTTPException(403, "only admin can add a sale")
    from src.predict import remember_manual_sale

    remember_manual_sale(
        {
            "plate_number": int(str(body.plate).strip()),
            "category_id": int(body.category_id),
            "plate_type": body.plate_type if body.plate_type in ("private", "classic", "motorcycle") else "private",
            "sale_date": body.sale_date,
            "sale_value": int(body.sale_value),
            "auction_type": "Electronic" if body.channel == "electronic" else "Live",
            "manual": True,
        }
    )
    return {"ok": True}


@app.get("/api/mulkiya/counts")
def mulkiya_counts():
    return mulkiya_ownership_counts()


@app.post("/api/mulkiya/requests/{request_id}/submit")
def mulkiya_requests_submit(request_id: str, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_submit(request_id, role=role)
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.post("/api/mulkiya/requests/{request_id}/vote")
def mulkiya_requests_vote(request_id: str, body: MulkiyaVoteIn, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_vote(request_id, role=role, decision=body.decision, remark=body.remark)
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.post("/api/mulkiya/requests/{request_id}/decide")
def mulkiya_requests_decide(request_id: str, body: MulkiyaVoteIn, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_decide(request_id, role=role, decision=body.decision, remark=body.remark)
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.post("/api/mulkiya/requests/{request_id}/recalculate")
def mulkiya_requests_recalculate(request_id: str, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_recalculate(request_id, role=role)
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.get("/api/mulkiya/feed")
def mulkiya_feed_route(request: Request):
    role = _mulkiya_role(request)
    if role not in ("admin", "dg"):
        raise HTTPException(403, "feed is for admin")
    return mulkiya_feed()


@app.get("/api/assistant/health")
def assistant_health():
    from src.assistant.llm import assistant_mode, default_llm

    status = default_llm().health()
    status.setdefault("mode", assistant_mode())
    if not status.get("ok"):
        raise HTTPException(503, "assistant_offline")
    return status


@app.get("/api/assistant/tools")
def assistant_tools():
    from src.assistant.registry import public_tools

    return {"tools": public_tools()}


@app.post("/api/assistant/chat")
def assistant_chat(body: dict):
    from src.assistant.llm import OllamaError
    from src.assistant.schema import ChatIn
    from src.assistant.service import chat as assistant_turn

    try:
        req = ChatIn.model_validate(body)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    try:
        plan = assistant_turn(req)
    except OllamaError:
        raise HTTPException(503, "assistant_offline")
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    return plan.model_dump()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8765, reload=False)
