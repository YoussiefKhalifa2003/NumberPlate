"""PlateWatch's local web server (127.0.0.1 only).

The page talks to /api/*. Live changes arrive through /api/stream (server-sent events).
Excel: /export/PlateWatch.xlsx (the whole workbook), /export/view.xlsx (what the Sheet shows)
and /live/plates.csv (for Excel's Data > From Web).
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import __version__, db, paths, relay, settings
from .desk import DeskError
from .excel import plates_csv, view_workbook_bytes, workbook_bytes
from .manager import Manager
from .models import REASONS, SITE_LABELS
from .plates import PATTERN_LABELS

NO_STORE = {"Cache-Control": "no-store, max-age=0"}
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_TRUE = {"1", "true", "yes", "on"}


def _int_or_none(value: str | None) -> int | None:
    try:
        return int(float(value)) if value not in (None, "") else None
    except ValueError:
        return None


def _filters_from(params) -> dict:
    """The Sheet's filters, read the same way for the table and for its Excel export."""
    get = lambda k, d="": (params.get(k) or d).strip()  # noqa: E731
    return {
        "type": get("type"), "category": get("category"), "site": get("site"), "digits": get("digits"),
        "family": get("family"), "q": get("q")[:40],
        "min_price": _int_or_none(params.get("min_price")), "max_price": _int_or_none(params.get("max_price")),
        "new": get("new").lower() in _TRUE, "moved": get("moved").lower() in _TRUE,
        "days": max(0, min(_int_or_none(params.get("days")) or 0, 3650)),
        "status": get("status", "active"), "sort": get("sort", "newest"),
    }


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class ShowIn(BaseModel):
    show: bool


class KeyIn(BaseModel):
    key: str = Field(max_length=300, pattern=r"^\s*[A-Za-z0-9_]*\s*$")


def create_app(manager: Manager | None = None, *, port: int = 8790) -> FastAPI:
    manager = manager or Manager()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await run_in_threadpool(manager.start)
        yield
        await run_in_threadpool(manager.stop)

    app = FastAPI(title="PlateWatch", version=__version__, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.manager = manager
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}", "127.0.0.1", "localhost", "testserver"}

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = (request.headers.get("host") or "").lower()
        if host and host not in allowed_hosts:
            return PlainTextResponse("PlateWatch only answers on this computer.", status_code=403)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin and origin.lower().split("://", 1)[-1] not in allowed_hosts:
                return PlainTextResponse("Cross-site request refused.", status_code=403)
            if request.headers.get("x-platewatch") != "1":
                return PlainTextResponse("Missing PlateWatch header.", status_code=403)
        return await call_next(request)

    @app.middleware("http")
    async def fresh_static(request: Request, call_next):
        """The page's own files: the browser may keep them, but asks first (an ETag check), so a change shows
        on the next plain reload."""
        response = await call_next(request)
        if request.url.path.startswith("/static/") and "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "no-cache"
        return response

    static = paths.static_dir()
    app.mount("/static", StaticFiles(directory=str(static)), name="static")

    def desk_on() -> bool:
        return bool(settings.load()["desk"]["show"])

    # ---------- pages ----------

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(static / "index.html", headers=NO_STORE)

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        return FileResponse(static / "favicon.svg", media_type="image/svg+xml")

    # ---------- reading ----------

    @app.get("/api/health")
    def health():
        return {"ok": True, "app": "PlateWatch", "version": __version__}

    @app.get("/api/meta")
    def meta():
        return {
            "version": __version__,
            "sites": [{"site": s, "label": l} for s, l in SITE_LABELS.items()],
            "reasons": REASONS,
            "patterns": PATTERN_LABELS,
            "categories": [str(i) for i in range(1, 24)] + ["50"],
        }

    @app.get("/api/summary")
    def summary():
        out = db.summary()
        out["excel"] = manager.excel.status() if manager.excel else None
        out["desk"] = {"show": desk_on(), "state": manager.desk.state if manager.desk else "unknown"}
        return JSONResponse(out, headers=NO_STORE)

    @app.get("/api/agents")
    def agents():
        return JSONResponse(manager.agent_status(), headers=NO_STORE)

    @app.post("/api/agents/{site}/{action}")
    def agent_action(site: str, action: str):
        agent = manager.agents.get(site)
        if agent is None:
            raise HTTPException(404, "unknown website")
        if action == "pause":
            agent.pause()
        elif action == "resume":
            agent.resume()
        elif action in ("quick", "sweep"):
            agent.run_now(action)
        elif action == "retry":
            agent.retry()
        else:
            raise HTTPException(400, "unknown action")
        return agent.status()

    @app.post("/api/relay/key")
    def relay_key(body: KeyIn):
        """The read-only GitHub key for a private repository. Kept on this computer only, never sent back to the page."""
        relay.save_key(body.key.strip())
        agent = manager.agents.get(relay.SITE)
        if agent is None:
            raise HTTPException(404, "unknown website")
        agent.receiver.forget()
        try:
            agent.receiver.fetch()
        except relay.RelayOff as exc:
            if exc.why == relay.NO_KEY:
                relay.save_key("")
            return {"ok": False, "why": exc.why, "detail": str(exc)}
        finally:
            agent.receiver.forget()
            agent.wake.set()
        return {"ok": True}

    @app.get("/api/plates")
    def plate_list(request: Request, limit: int = 60, offset: int = 0):
        f = _filters_from(request.query_params)
        data = db.plates(f, with_desk=desk_on(), limit=max(1, min(int(limit), 500)), offset=max(0, int(offset)))
        data["desk"] = desk_on()
        return JSONResponse(data, headers=NO_STORE)

    @app.get("/api/plates/{plate_key:path}")
    def plate(plate_key: str):
        data = db.plate_detail(plate_key, with_desk=desk_on())
        if data is None:
            raise HTTPException(404, "plate not found")
        return JSONResponse(data, headers=NO_STORE)

    @app.get("/api/just-in")
    def just_in(limit: int = 12):
        rows = db.just_in(max(1, min(limit, 60)))
        if desk_on():
            est = db.desk_get([r["plate_key"] for r in rows])
            for r in rows:
                e = est.get(r["plate_key"]) or {}
                r["desk_mid"] = e.get("mid")
        return JSONResponse(rows, headers=NO_STORE)

    @app.get("/api/feed")
    def feed(limit: int = 40):
        return JSONResponse(db.feed(max(1, min(limit, 200))), headers=NO_STORE)

    @app.get("/api/most-watched")
    def most_watched(limit: int = 6):
        return JSONResponse(db.most_watched(max(1, min(limit, 30))), headers=NO_STORE)

    @app.get("/api/kept-out")
    def kept_out(reason: str = "", limit: int = 300):
        by_reason = db.rejects_by_reason()
        rows = db.rejects(max(1, min(limit, 2000)), reason=reason if reason in REASONS else None)
        for r in rows:
            r.pop("detail", None)
        return JSONResponse({"total": sum(r["count"] for r in by_reason), "by_reason": by_reason, "rows": rows}, headers=NO_STORE)

    # ---------- settings ----------

    @app.get("/api/settings")
    def get_settings():
        cfg = settings.load()
        cfg["excel"]["resolved_path"] = str(settings.excel_path(cfg))
        cfg["data_dir"] = str(paths.data_dir())
        return JSONResponse(cfg, headers=NO_STORE)

    @app.put("/api/settings")
    async def put_settings(request: Request):
        try:
            patch = await request.json()
        except ValueError as exc:
            raise HTTPException(400, "send JSON") from exc
        if not isinstance(patch, dict):
            raise HTTPException(400, "send an object")
        patch.pop("data_dir", None)
        if isinstance(patch.get("excel"), dict):
            patch["excel"].pop("resolved_path", None)
        cfg = settings.update(patch)
        for agent in manager.agents.values():
            agent.wake.set()
        if manager.desk:
            manager.desk.wake.set()
        if manager.excel:
            manager.excel.wake.set()
        cfg["excel"]["resolved_path"] = str(settings.excel_path(cfg))
        return cfg

    # ---------- desk toggle ----------

    @app.get("/api/desk")
    async def desk_status():
        return await run_in_threadpool(manager.desk.check)

    @app.post("/api/desk/show")
    def desk_show(body: ShowIn):
        settings.update({"desk": {"show": body.show}})
        manager.desk.wake.set()
        manager.bus.publish("desk", manager.desk.status())
        return manager.desk.status()

    @app.post("/api/desk/login")
    async def desk_login(body: LoginIn):
        try:
            return await run_in_threadpool(manager.desk.login, body.email.strip(), body.password)
        except DeskError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/desk/logout")
    def desk_logout():
        return manager.desk.logout()

    # ---------- Excel ----------

    @app.post("/api/excel/open")
    async def excel_open():
        """Save the workbook fresh and open it in Excel."""
        out = await run_in_threadpool(manager.excel.open_in_excel)
        if out.get("error"):
            raise HTTPException(409, out["error"])
        return out

    @app.post("/api/excel/open-folder")
    def excel_open_folder():
        folder = settings.excel_path().parent
        folder.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(folder))  # noqa: S606 - opens Explorer on the user's own folder
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)])  # Finder
        else:
            subprocess.Popen(["xdg-open", str(folder)])
        return {"ok": True, "folder": str(folder)}

    @app.get("/export/PlateWatch.xlsx")
    async def export_xlsx():
        data = await run_in_threadpool(workbook_bytes)
        return Response(data, media_type=XLSX, headers={"Content-Disposition": 'attachment; filename="PlateWatch.xlsx"', **NO_STORE})

    @app.get("/export/view.xlsx")
    async def export_view(request: Request):
        f = _filters_from(request.query_params)
        data = await run_in_threadpool(view_workbook_bytes, f)
        name = f"PlateWatch plates {datetime.now().strftime('%Y-%m-%d %H.%M')}.xlsx"
        return Response(data, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"', **NO_STORE})

    @app.get("/live/plates.csv")
    async def live_plates():
        text = await run_in_threadpool(plates_csv, None)
        return Response(text, media_type="text/csv; charset=utf-8", headers=NO_STORE)

    @app.get("/live/{site}.csv")
    async def live_site(site: str):
        if site not in SITE_LABELS:
            raise HTTPException(404, "unknown website")
        text = await run_in_threadpool(plates_csv, site)
        return Response(text, media_type="text/csv; charset=utf-8", headers=NO_STORE)

    # ---------- live stream ----------

    @app.get("/api/stream")
    async def stream(request: Request):
        sub = manager.bus.subscribe()

        async def gen():
            try:
                yield "retry: 3000\n\n"
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        ev = await asyncio.wait_for(sub[1].get(), timeout=15)
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
                        continue
                    yield f"id: {ev['id']}\nevent: {ev['kind']}\ndata: {json.dumps(ev['data'], default=str)}\n\n"
            finally:
                manager.bus.unsubscribe(sub)

        return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    return app
