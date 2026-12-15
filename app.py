"""Estimate a plate price and list sold plates."""

from __future__ import annotations

import hashlib
import json
import mimetypes
from pathlib import Path
from queue import Queue
from threading import Thread
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
import pandas as pd

from src import auth, live_model, market_model, marketplace, price_sources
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
from src.strategy import StrategyError, export_csv, historic_hint, plan_lots, strategy_context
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
from src.mulkiya.store import letters_dir, set_acting as mulkiya_set_acting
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
    role_work as mulkiya_role_work,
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
mimetypes.add_type("font/woff2", ".woff2")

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
    exclude: list[str] | None = Field(default=None, max_length=500)


_NO_STORE = {"Cache-Control": "no-store, max-age=0"}

# Pages and API calls that work without an account. Everything else needs a session.
_PUBLIC_PAGES = {"/", "/signin", "/favicon.ico"}
_PUBLIC_API = {"/api/meta"}


def _is_public(path: str) -> bool:
    return (
        path in _PUBLIC_PAGES
        or path in _PUBLIC_API
        or path.startswith("/static/")
        or path.startswith("/api/auth/")
    )


@app.middleware("http")
async def auth_gate(request: Request, call_next):
    token = request.cookies.get(auth.COOKIE)
    user = await run_in_threadpool(auth.session_user, token) if token else None
    request.state.user = user
    if user is not None or not auth.auth_enabled() or _is_public(request.url.path):
        return await call_next(request)
    expired = bool(token)
    if request.url.path.startswith("/api/"):
        detail = "session_expired" if expired else "auth_required"
        return JSONResponse({"detail": detail}, status_code=401, headers=_NO_STORE)
    target = f"/signin?next={quote('/app')}" + ("&expired=1" if expired else "")
    return RedirectResponse(target, status_code=303)


def _user(request: Request) -> dict | None:
    return getattr(request.state, "user", None)


@app.get("/")
def landing():
    return FileResponse(STATIC / "landing.html", headers=_NO_STORE)


@app.get("/signin")
def signin(request: Request):
    if _user(request) is not None:
        return RedirectResponse("/app", status_code=303)
    return FileResponse(STATIC / "signin.html", headers=_NO_STORE)


@app.get("/app")
def index(request: Request):
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    user = _user(request)
    if user is not None:
        blob = json.dumps(user, ensure_ascii=False).replace("<", "\\u003c")
        html = html.replace("<!--plate-user-->", f"<script>window.__PLATE_USER__ = {blob};</script>", 1)
    return HTMLResponse(html, headers=_NO_STORE)


# --------------------------------------------------------------------------- accounts


class SignupIn(BaseModel):
    name: str = Field(max_length=200)
    email: str = Field(max_length=320)
    password: str = Field(max_length=256)
    org: str = Field(default="", max_length=200)
    remember: bool = False


class LoginIn(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=256)
    remember: bool = False


class ForgotIn(BaseModel):
    email: str = Field(max_length=320)
    lang: str = "en"


class ResetIn(BaseModel):
    email: str = Field(max_length=320)
    code: str = Field(max_length=20)
    password: str = Field(max_length=256)


class PasswordIn(BaseModel):
    current: str = Field(max_length=256)
    new: str = Field(max_length=256)


class UserPatchIn(BaseModel):
    role: str | None = None
    active: bool | None = None


def _auth_http(exc: auth.AuthError) -> HTTPException:
    return HTTPException(exc.status, exc.code)


def _set_session_cookie(response: Response, request: Request, token: str, max_age: int | None) -> None:
    response.set_cookie(
        auth.COOKIE,
        token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )


def _need_user(request: Request) -> dict:
    user = _user(request)
    if user is None:
        raise HTTPException(401, "auth_required")
    return user


def _need_admin(request: Request) -> dict:
    user = _need_user(request)
    if user["role"] != "admin":
        raise HTTPException(403, "admin_only")
    return user


@app.get("/api/auth/status")
def auth_status_route():
    return auth.status()


@app.post("/api/auth/signup")
def auth_signup_route(body: SignupIn, request: Request, response: Response):
    try:
        auth.signup(name=body.name, email=body.email, password=body.password, org=body.org)
        token, max_age, user = auth.login(email=body.email, password=body.password, remember=body.remember)
    except auth.AuthError as exc:
        raise _auth_http(exc) from exc
    _set_session_cookie(response, request, token, max_age)
    return {"user": user}


@app.post("/api/auth/login")
def auth_login_route(body: LoginIn, request: Request, response: Response):
    try:
        token, max_age, user = auth.login(email=body.email, password=body.password, remember=body.remember)
    except auth.AuthError as exc:
        raise _auth_http(exc) from exc
    _set_session_cookie(response, request, token, max_age)
    return {"user": user}


@app.post("/api/auth/logout")
def auth_logout_route(request: Request, response: Response):
    auth.logout(request.cookies.get(auth.COOKIE))
    response.delete_cookie(auth.COOKIE, path="/")
    return {"ok": True}


@app.get("/api/auth/me")
def auth_me_route(request: Request):
    # Sign-in turned off (PLATE_AUTH=off, tests and scripted walkthroughs): no server user and no 401,
    # so the page keeps the session it holds locally instead of bouncing to /signin.
    if not auth.auth_enabled() and _user(request) is None:
        return {"user": None, "auth": "off"}
    return {"user": _need_user(request)}


class ViewAsIn(BaseModel):
    role: str = Field(max_length=40)


@app.post("/api/auth/view-as")
def auth_view_as_route(body: ViewAsIn, request: Request):
    # Checked against the account's own role, so an admin who is viewing as a company can always come back.
    _need_user(request)
    try:
        return {"user": auth.view_as(request.cookies.get(auth.COOKIE), body.role)}
    except auth.AuthError as exc:
        raise _auth_http(exc) from exc


@app.post("/api/auth/forgot")
def auth_forgot_route(body: ForgotIn):
    try:
        return auth.request_reset(email=body.email, lang=body.lang)
    except auth.AuthError as exc:
        raise _auth_http(exc) from exc


@app.post("/api/auth/reset")
def auth_reset_route(body: ResetIn, request: Request, response: Response):
    try:
        token, max_age, user = auth.reset_password(email=body.email, code=body.code, password=body.password)
    except auth.AuthError as exc:
        raise _auth_http(exc) from exc
    _set_session_cookie(response, request, token, max_age)
    return {"user": user}


@app.post("/api/auth/password")
def auth_password_route(body: PasswordIn, request: Request):
    user = _need_user(request)
    try:
        auth.change_password(
            user_id=user["id"], token=request.cookies.get(auth.COOKIE), current=body.current, new=body.new
        )
    except auth.AuthError as exc:
        raise _auth_http(exc) from exc
    return {"ok": True}


@app.get("/api/auth/users")
def auth_users_route(request: Request):
    _need_admin(request)
    return {"users": auth.list_users(), "roles": auth.role_options()}


@app.patch("/api/auth/users/{user_id}")
def auth_user_patch_route(user_id: str, body: UserPatchIn, request: Request):
    admin = _need_admin(request)
    try:
        return {"user": auth.update_user(user_id, role=body.role, active=body.active, actor_id=admin["id"])}
    except auth.AuthError as exc:
        raise _auth_http(exc) from exc


class MailTestIn(BaseModel):
    to: str = Field(max_length=320)


@app.get("/api/auth/mail")
def auth_mail_get_route(request: Request):
    _need_admin(request)
    return auth.mailer.public_config()


@app.put("/api/auth/mail")
def auth_mail_put_route(body: dict, request: Request):
    _need_admin(request)
    try:
        return auth.mailer.save_config(body)
    except auth.mailer.MailError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/auth/mail/test")
def auth_mail_test_route(body: MailTestIn, request: Request):
    _need_admin(request)
    try:
        to = auth.service.normalize_email(body.to)
    except auth.AuthError as exc:
        raise _auth_http(exc) from exc
    result = auth.mailer.send_test(to)
    return {**result, "to": to, "config": auth.mailer.public_config()}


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
    price_min: int | None = None,
    price_max: int | None = None,
):
    if plate_type not in ("private", "classic", "motorcycle", "all"):
        raise HTTPException(400, "Unknown plate kind")
    return market_timeline(
        plate_type, digits, _market_channel(channel), _market_pattern(pattern), category_id,
        price_min=price_min, price_max=price_max,
    )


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
    price_min: int | None = None,
    price_max: int | None = None,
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
        price_min=price_min,
        price_max=price_max,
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
    price_min: int | None = None,
    price_max: int | None = None,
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
        price_min=price_min,
        price_max=price_max,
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


@app.get("/api/strategy/context")
def strategy_ctx(plate_type: str = "all", prefer: str | None = None):
    try:
        return strategy_context(plate_type, prefer)
    except StrategyError as exc:
        raise HTTPException(400, str(exc)) from exc


# --------------------------------------------------------------------------- marketplace (from PlateWatch)


def _sees_sources(request: Request) -> bool:
    """Which website a listing came from is for admins. With sign-in off (a desk with no accounts) all is open."""
    user = _user(request)
    if user is not None:
        return user.get("role") == "admin"
    return not auth.auth_enabled()


@app.get("/api/market/status")
def market_status(request: Request):
    return JSONResponse(marketplace.status(_sees_sources(request)), headers=_NO_STORE)


@app.get("/api/market/summary")
def market_summary_route(request: Request):
    return JSONResponse(marketplace.summary(_sees_sources(request)), headers=_NO_STORE)


@app.get("/api/market/listings")
def market_listings(
    request: Request,
    view: str = "forsale",
    plate_type: str = "all",
    category_id: int | None = Query(default=None, ge=1, le=50),
    digits: int | None = Query(default=None, ge=1, le=5),
    pattern: str = "",
    q: str = "",
    min_price: int | None = Query(default=None, ge=0),
    max_price: int | None = Query(default=None, ge=0),
    sort: str = "newest",
    days: int | None = Query(default=None, ge=1, le=365),
    limit: int = Query(default=40, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    params = {
        "view": view, "plate_type": plate_type, "category_id": category_id, "digits": digits, "pattern": pattern,
        "q": q, "min_price": min_price, "max_price": max_price, "sort": sort, "days": days,
    }
    return JSONResponse(marketplace.listings(params, _sees_sources(request), limit=limit, offset=offset), headers=_NO_STORE)


@app.get("/api/market/feed")
def market_feed(request: Request, limit: int = Query(default=30, ge=1, le=100)):
    return JSONResponse(marketplace.feed(_sees_sources(request), limit=limit), headers=_NO_STORE)


@app.get("/api/market/plate/{plate_key:path}")
def market_plate(plate_key: str, request: Request):
    try:
        data = marketplace.plate(plate_key, _sees_sources(request))
    except marketplace.MarketDown as exc:
        raise HTTPException(503, "marketplace_down") from exc
    if data is None:
        raise HTTPException(404, "not_listed")
    return JSONResponse(data, headers=_NO_STORE)


def _plate_number(raw: str) -> int:
    s = (raw or "").strip().replace(" ", "")
    if not s.isdigit() or not 1 <= int(s) <= 99999:
        raise HTTPException(400, "Plates here are 1 to 5 digits")
    return int(s)


def _kind_or_400(plate_type: str, category_id: int | None) -> tuple[str, int | None]:
    kind = (plate_type or "private").lower()
    if kind not in ("private", "classic", "motorcycle"):
        raise HTTPException(400, "plate_type must be private, classic, or motorcycle")
    if kind == "private" and not category_id:
        raise HTTPException(400, "category_id is needed for a private plate")
    return kind, (category_id if kind == "private" else None)


@app.get("/api/market/price")
def market_price(
    number: str = Query(min_length=1, max_length=5),
    plate_type: str = "private",
    category_id: int | None = Query(default=None, ge=1, le=50),
):
    """The marketplace's figure for one plate: its own asking price when listed, else what plates like it ask."""
    kind, cat = _kind_or_400(plate_type, category_id)
    return JSONResponse(price_sources.market_part(_plate_number(number), kind, cat), headers=_NO_STORE)


@app.get("/api/price/sources")
def price_sources_route(
    number: str = Query(min_length=1, max_length=5),
    plate_type: str = "private",
    category_id: int | None = Query(default=None, ge=1, le=50),
):
    """Your price: our model, the marketplace and social media (pending), and the price and range they make."""
    n = _plate_number(number)
    kind, cat = _kind_or_400(plate_type, category_id)
    try:
        est = predict_plate(n, kind, cat or 0)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    return JSONResponse(price_sources.for_plate(n, kind, cat, est=est), headers=_NO_STORE)


@app.get("/api/market/model")
def market_model_route():
    """The marketplace model: when it last learnt, from how many listings, how close it gets. No sources in it."""
    return JSONResponse(market_model.TRAINER.status(), headers=_NO_STORE)


@app.get("/api/model/live")
def live_model_route(request: Request):
    """Admin: when our model last learnt, from how many sales and listings, and how it checked out against sales it
    never saw (with the market input and without)."""
    _need_admin(request)
    return JSONResponse({"model": live_model.status(), "error": market_model.TRAINER.live_error}, headers=_NO_STORE)


@app.post("/api/market/model/retrain")
def market_model_retrain(request: Request):
    _need_admin(request)
    Thread(target=market_model.TRAINER.tick, kwargs={"force": True}, daemon=True).start()
    return {"ok": True}


@app.get("/api/market/stream")
async def market_stream(request: Request):
    admin = _sees_sources(request)

    async def gen():
        yield "retry: 5000\n\n"
        async for chunk in marketplace.relay(admin, request.is_disconnected):
            yield chunk

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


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
            exclude=body.exclude,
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
                exclude=body.exclude,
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


def _owner(request: Request) -> str | None:
    """The signed-in account id. Company requests are scoped to it."""
    user = _user(request)
    return user["id"] if user else None


def _mulkiya_http(exc: Exception) -> HTTPException:
    return HTTPException(400, str(exc))


def _mulkiya_role(request: Request) -> str:
    """The signed-in account decides the role. The header only counts when accounts are off (tests)."""
    user = _user(request)
    viewing_as = user is not None and user["role"] != user["account_role"]
    mulkiya_set_acting(user["id"] if viewing_as else None)
    if user is not None:
        role = str(user.get("role") or "")
    elif auth.auth_enabled():
        raise HTTPException(401, "auth_required")
    else:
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
    return {"rows": mulkiya_list(role, _owner(request))}


@app.post("/api/mulkiya/requests")
def mulkiya_requests_create(body: MulkiyaRequestIn, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_create(body.model_dump(), role=role, owner=_owner(request))
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.delete("/api/mulkiya/requests/{request_id}")
def mulkiya_requests_delete(request_id: str, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_delete(request_id, role=role, owner=_owner(request))
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.get("/api/mulkiya/requests/{request_id}")
def mulkiya_requests_get(request_id: str, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_get(request_id, role=role, owner=_owner(request))
    except MulkiyaError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.patch("/api/mulkiya/requests/{request_id}")
def mulkiya_requests_patch(request_id: str, body: MulkiyaDraftIn, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_update(request_id, body.model_dump(exclude_none=True), role=role, owner=_owner(request))
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.post("/api/mulkiya/requests/{request_id}/quote")
def mulkiya_requests_quote(request_id: str, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_refresh_quote(request_id, role=role, owner=_owner(request))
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
    owner = _owner(request)
    try:
        # Check the request and who owns it before anything is written to disk.
        mulkiya_get(request_id, role=role, owner=owner)
    except MulkiyaError as exc:
        raise HTTPException(404, str(exc)) from exc
    name = (file.filename or "letter.pdf").lower()
    if not name.endswith(".pdf"):
        raise HTTPException(400, "the official letter must be a PDF")
    data = await file.read()
    if not data:
        raise HTTPException(400, "empty file")
    if len(data) > 8 * 1024 * 1024:
        raise HTTPException(400, "file is too large")
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "the file is not a PDF")
    safe_kind = kind if kind in ("letter", "licence", "rep_card", "extra") else "letter"
    if safe_kind == "extra":
        # One file per extra document name, so a second document does not replace the first.
        tag = hashlib.sha1(label.strip().encode("utf-8")).hexdigest()[:10]
        stored = f"{request_id}-extra-{tag}.pdf"
    else:
        stored = f"{request_id}-{safe_kind}.pdf"
    (letters_dir() / stored).write_bytes(data)
    try:
        return attach_letter(request_id, stored, role=role, kind=safe_kind, label=label, owner=owner)
    except MulkiyaError as exc:
        raise _mulkiya_http(exc) from exc


@app.get("/api/mulkiya/requests/{request_id}/letter")
def mulkiya_requests_letter_get(
    request_id: str,
    request: Request,
    kind: str = "letter",
    label: str = "",
):
    role = _mulkiya_role(request)
    try:
        path = mulkiya_letter_path(request_id, kind=kind, label=label, role=role, owner=_owner(request))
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
        return mulkiya_tamm(request_id, step, role=role, owner=_owner(request))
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
    plate: str = Field(min_length=1, max_length=6)
    category_id: int = 0
    plate_type: str = "private"
    sale_date: str
    channel: str = "live"
    sale_value: int
    auction_number: int | None = None


@app.post("/api/admin/sales")
def admin_add_sale(body: ManualSaleIn, request: Request):
    if _mulkiya_role(request) != "admin":
        raise HTTPException(403, "only admin can add a sale")
    from src.predict import remember_manual_sale

    plate = str(body.plate).strip()
    if not plate.isdigit() or not (1 <= int(plate) <= 99999):
        raise HTTPException(400, "Plates here are 1 to 5 digits")
    kind = body.plate_type if body.plate_type in ("private", "classic", "motorcycle") else "private"
    if kind == "private" and int(body.category_id) not in CATEGORY_TITLES:
        raise HTTPException(400, "Unknown category")
    if body.sale_value <= 0:
        raise HTTPException(400, "Sale value must be above zero")
    try:
        day = parse_iso_date(body.sale_date)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if day > pd.Timestamp.now().normalize():
        raise HTTPException(400, "A sale cannot be in the future")
    record = remember_manual_sale(
        {
            "plate_number": int(plate),
            "category_id": int(body.category_id),
            "plate_type": kind,
            "sale_date": str(day.date()),
            "sale_value": int(body.sale_value),
            "auction_type": "Electronic" if body.channel == "electronic" else "Live",
            "auction_number": int(body.auction_number or 0),
            "manual": True,
        }
    )
    return {"ok": True, "sale": record}


@app.get("/api/mulkiya/counts")
def mulkiya_counts():
    return mulkiya_ownership_counts()


@app.get("/api/mulkiya/stages")
def mulkiya_stages(request: Request):
    """The role switcher on the Ownership page: which roles exist and where work is waiting. Administrators only."""
    user = _need_user(request)
    if user["account_role"] != "admin":
        raise HTTPException(403, "admin_only")
    seats = [r for r in auth.role_options() if r["seat"]]
    return {"role": user["role"], "seats": seats, "work": mulkiya_role_work(user["id"])}


@app.post("/api/mulkiya/requests/{request_id}/submit")
def mulkiya_requests_submit(request_id: str, request: Request):
    role = _mulkiya_role(request)
    try:
        return mulkiya_submit(request_id, role=role, owner=_owner(request))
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
        return mulkiya_recalculate(request_id, role=role, owner=_owner(request))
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
        # The rules and the guide still answer without the model: stay online, say it is degraded.
        return {"ok": True, "mode": status["mode"], "degraded": True, "model": status.get("model"), "detail": status.get("detail")}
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


@app.post("/api/assistant/stream")
def assistant_stream(body: dict):
    """Same turn as /chat, as NDJSON: stage events while it works, then {"type": "plan"}."""
    from src.assistant.schema import ChatIn
    from src.assistant.service import chat as assistant_turn

    try:
        req = ChatIn.model_validate(body)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    q: Queue = Queue()

    def worker() -> None:
        try:
            plan = assistant_turn(req, on_event=q.put)
            q.put({"type": "plan", "plan": plan.model_dump()})
        except Exception as exc:
            q.put({"type": "error", "detail": str(exc) or "assistant_error"})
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


@app.post("/api/assistant/preview")
def assistant_preview(body: dict):
    from src.assistant.service import preview

    text = str(body.get("text") or "")[:400]
    ui = body.get("ui_state") if isinstance(body.get("ui_state"), dict) else {}
    return preview(text, ui, str(body.get("lang") or "en"))


@app.get("/api/assistant/topics")
def assistant_topics(lang: str = "en"):
    from src.assistant.knowledge import TOPICS

    lg = "ar" if lang == "ar" else "en"
    return {"topics": [{"id": t.id, "title": t.title[lg], "tab": t.tab} for t in TOPICS]}


class AssistantFeedbackIn(BaseModel):
    vote: int = Field(ge=-1, le=1)
    text: str = Field(default="", max_length=600)
    reply: str = Field(default="", max_length=2000)
    source: str | None = Field(default=None, max_length=20)
    tab: str | None = Field(default=None, max_length=20)
    lang: str | None = Field(default=None, max_length=4)
    note: str = Field(default="", max_length=600)
    actions: list[str] = Field(default_factory=list, max_length=12)


@app.post("/api/assistant/feedback")
def assistant_feedback(body: AssistantFeedbackIn, request: Request):
    from datetime import datetime, timezone

    from src.assistant.service import record_feedback

    user = _user(request) or {}
    row = body.model_dump()
    row.update(at=datetime.now(timezone.utc).isoformat(timespec="seconds"), user=user.get("id"), role=user.get("role"))
    record_feedback(row)
    return {"ok": True}


@app.on_event("startup")
def _assistant_warm() -> None:
    from src.assistant.service import warm

    Thread(target=warm, daemon=True).start()


@app.on_event("startup")
def _market_model_trainer() -> None:
    """Keep the marketplace model learning from PlateWatch (MARKET_MODEL_TRAINER=off turns it off)."""
    market_model.TRAINER.start()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8765, reload=False)
