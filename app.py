"""Estimate a plate price and list sold plates."""

from __future__ import annotations

import json
import mimetypes
from pathlib import Path
from queue import Queue
from threading import Thread

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import pandas as pd

from src.clean import CATEGORY_TITLES, DATA_DIR
from src.inventory import EXAMPLES_PATH
from src.dashboard import (
    CompareError,
    auction_catalog,
    auction_event,
    compare as market_compare,
    overview as market_overview,
    series as market_series,
    timeline as market_timeline,
)
from src.predict import load_artifacts, parse_iso_date, predict_plate, _auction_label, _safe_auction_no, _safe_str
from src.queries import QueryError, available_query, sold_query
from src.strategy import StrategyError, export_csv, historic_hint, plan_lots, typical_sold_map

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


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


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
    if pattern not in ("repdigit", "palindrome", "round", "paired"):
        raise HTTPException(400, "Unknown pattern")
    return pattern


@app.get("/api/market/overview")
def market_overview_route(
    plate_type: str = "private",
    digits: int | None = None,
    year: str | None = None,
    channel: str | None = None,
    pattern: str | None = None,
):
    if plate_type not in ("private", "classic", "motorcycle", "all"):
        raise HTTPException(400, "Unknown plate kind")
    if year not in (None, "", "all"):
        if not str(year).isdigit():
            raise HTTPException(400, "Year must be a number or 'all'")
        year = int(year)
    return market_overview(plate_type, digits, year, _market_channel(channel), _market_pattern(pattern))


@app.get("/api/market/timeline")
def market_timeline_route(
    plate_type: str = "private",
    digits: int | None = None,
    channel: str | None = None,
    pattern: str | None = None,
):
    if plate_type not in ("private", "classic", "motorcycle", "all"):
        raise HTTPException(400, "Unknown plate kind")
    return market_timeline(plate_type, digits, _market_channel(channel), _market_pattern(pattern))


@app.get("/api/market/series")
def market_series_route(
    plate_type: str = "private",
    digits: int | None = None,
    year: str | None = None,
    month: int | None = None,
    group_by: str = "digits",
    channel: str | None = None,
    pattern: str | None = None,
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
    )


@app.get("/api/market/auction")
def market_auction_route(
    year: int,
    auction: int,
    plate_type: str = "private",
    digits: int | None = None,
    channel: str | None = None,
    pattern: str | None = None,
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
    plate_type: str = "private",
    digits: int | None = None,
    category_id: int | None = None,
    channel: str = "",
    pattern: str = "",
    q: str = "",
    auction: str = "",
    year: str = "",
    sort: str = "date",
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
    plate_type: str = "private",
    digits: int | None = None,
    category_id: int | None = None,
    q: str = "",
    offset: int = 0,
    limit: int = Query(default=40, le=100),
):
    _, _, inv = load_artifacts()
    try:
        view = available_query(
            inv,
            plate_type=plate_type,
            digits=digits,
            category_id=category_id,
            q=q,
        )
    except QueryError as exc:
        raise HTTPException(400, str(exc)) from exc
    total = int(len(view))
    page = view.iloc[offset : offset + limit]
    typical = typical_sold_map()
    rows = []
    for r in page.itertuples():
        key = (str(r.plate_type), int(r.n_digits), int(r.category_id))
        rows.append(
            {
                "plate_number": str(int(r.plate_number)),
                "category_title": r.category_title,
                "category_id": int(r.category_id),
                "n_digits": int(r.n_digits),
                "distinction_grade": str(r.distinction_grade),
                "transferable": bool(int(r.transferable)),
                "typical_sold": typical.get(key),
            }
        )
    return {"total": total, "rows": rows}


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
