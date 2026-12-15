"""The loop every agent runs, day and night.

  quick look  every few minutes: the newest page(s) only. Catches new listings and price changes fast.
  full sweep  every few hours: every page, slowly. Catches listings that disappeared (two misses = gone).

A sweep can take more than an hour. The quick looks do not wait for it: when one is due it happens between
two of the sweep's pages, at the same one-request-at-a-time pace.

An agent pauses itself when a site is busy, stops for good when a site shows a bot check, and
flags "needs a fix" when a page stops looking the way it should, instead of saving bad data.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from .. import db, relay, settings
from ..fetch import Blocked, Busy, Disallowed, FetchError, Fetcher, Offline
from ..models import REASONS, SITE_LABELS, RawListing, validate
from ..plates import iso, now_utc, parse_iso

log = logging.getLogger("platewatch.agents")


BUSY = ("waiting", "The site is busy, waiting a bit")
OFFLINE = ("offline", "No connection, trying again")
AWAY = ("away", "The office PC is not sending this site right now")


class NeedsFix(Exception):
    """A page came back but did not look the way the agent expects. Probably a site redesign."""


@dataclass
class RunContext:
    mode: str
    pages: int = 0
    seen: int = 0
    new: int = 0
    changed: int = 0
    rejected: int = 0
    errors: int = 0
    seen_ids: set = field(default_factory=set)
    complete: bool = False
    note: str = ""


class Agent(threading.Thread):
    site = ""
    home = ""
    monogram = ""

    def __init__(self, manager):
        super().__init__(daemon=True, name=f"agent-{self.site}")
        self.manager = manager
        self.stop_event = threading.Event()
        self.wake = threading.Event()
        cfg = self.cfg()
        self.fetcher = Fetcher(self.site, cfg["delay_seconds"], self.stop_event)
        self.fetcher.on_wait = self._held_up
        self.state = "starting"
        self.action = "Getting ready"
        self.progress: dict | None = None
        # pages the last complete sweep read: sites that don't say how many pages they have still get a percentage
        self.expected_pages: int | None = None
        self.paused = False
        self.blocked_reason: str | None = None
        self.needs_fix: str | None = None
        self.last_error: str | None = None
        self.errors_in_row = 0
        self.busy_until = 0.0
        self.busy_why = BUSY
        self.looking = False  # reading the newest listings right now, on its own or in the middle of a sweep
        self._sweep_ctx: RunContext | None = None
        self._before_wait: tuple[str, str] | None = None
        self.pending: str | None = None
        self.last_quick = None
        self.last_sweep = None
        self.data_at = None  # when this site's listings were last read, also before this start
        self.started_at = now_utc()
        self.current_mode: str | None = None
        self.office: dict | None = None  # set when the office PC reads this site for us (relay.py)
        self.receiver = relay.Receiver()

    # ----- settings and status -----

    def cfg(self) -> dict:
        return settings.load()["agents"][self.site]

    @property
    def label(self) -> str:
        return SITE_LABELS[self.site]

    def _next_quick(self):
        if self.last_quick is None:
            return now_utc()
        return self.last_quick + timedelta(minutes=self.cfg()["quick_minutes"])

    def _next_sweep(self):
        if self.last_sweep is None:
            return now_utc()
        return self.last_sweep + timedelta(hours=self.cfg()["sweep_hours"])

    def status(self) -> dict:
        cfg = self.cfg()
        goes_on = cfg["enabled"] and not self.blocked_reason and self.state != "away"  # a stopped agent has no next check
        out = {
            "site": self.site,
            "label": self.label,
            "home": self.home,
            "monogram": self.monogram,
            "enabled": cfg["enabled"],
            "state": self.state,
            "action": self.action,
            "progress": self._progress_out(),
            "mode": self.current_mode,
            "looking": self.looking,
            "retry_at": iso(datetime.fromtimestamp(self.busy_until, timezone.utc)) if self.busy_until > time.time() else None,
            "last_quick": iso(self.last_quick),
            "last_sweep": iso(self.last_sweep),
            "data_at": iso(self.data_at),
            "next_quick": iso(self._next_quick()) if goes_on else None,
            "next_sweep": iso(self._next_sweep()) if goes_on else None,
            "baseline": db.baseline_done(self.site),
            "blocked": self.blocked_reason,
            "needs_fix": self.needs_fix,
            "last_error": self.last_error,
            "requests": self.fetcher.requests,
            "megabytes": round(self.fetcher.bytes / 1_048_576, 1),
            "delay_seconds": cfg["delay_seconds"],
            "quick_minutes": cfg["quick_minutes"],
            "sweep_hours": cfg["sweep_hours"],
            "office": None,
        }
        if self.office is not None:
            # the office PC does the reading: its times are the real ones
            theirs = self.office.get("agent") or {}
            out["office"] = {"why": self.office.get("why"), "key": bool(relay.load_key())}
            out["last_quick"] = theirs.get("last_quick") or out["last_quick"]
            out["last_sweep"] = theirs.get("last_sweep") or out["last_sweep"]
            out["next_quick"] = theirs.get("next_quick") if goes_on else None
            out["next_sweep"] = theirs.get("next_sweep") if goes_on else None
        return out

    def _progress_out(self) -> dict | None:
        """Progress as shown: a sweep whose site gives no page count is measured against the last full sweep."""
        p = self.progress
        if p and p.get("total") is None and self.current_mode == "sweep" and self.expected_pages:
            return {**p, "expected": self.expected_pages}
        return p

    def _set(self, state: str | None = None, action: str | None = None, progress: dict | None | bool = False) -> None:
        changed = False
        if state is not None and state != self.state:
            self.state = state
            changed = True
        if action is not None and action != self.action:
            self.action = action
            changed = True
        if progress is not False:
            self.progress = progress
            changed = True
        if changed:
            self.manager.bus.publish("agent", self.status())

    def _held_up(self, why: str | None, seconds: float) -> None:
        """The fetcher has to wait before it asks for the same page again, or can go on. The job keeps its place."""
        if why:
            if self._before_wait is None:
                self._before_wait = (self.state, self.action)
            self._wait(seconds, *(OFFLINE if why == "offline" else BUSY))
            self._set(*self.busy_why)
            self.manager.bus.publish("agent", self.status())  # the same state with a new time to wait
        elif self._before_wait:
            (state, action), self._before_wait = self._before_wait, None
            self.busy_until = 0
            self._set(state, action)

    # ----- controls (called from the web server) -----

    def pause(self) -> None:
        self.paused = True
        self.wake.set()

    def resume(self) -> None:
        self.paused = False
        self.wake.set()

    def run_now(self, mode: str = "quick") -> None:
        self.pending = "sweep" if mode == "sweep" else "quick"
        self.paused = False
        if self.busy_why == OFFLINE:
            self.busy_until = 0  # nobody asked us to wait: try the connection again right away
        self.wake.set()

    def retry(self) -> None:
        self.blocked_reason = None
        self.needs_fix = None
        self.errors_in_row = 0
        self.busy_until = 0
        self.pending = "quick"
        self.receiver.forget()
        self.wake.set()

    def stop(self) -> None:
        self.stop_event.set()
        self.wake.set()

    # ----- the loop -----

    def run(self) -> None:
        q = db.last_good_run(self.site, "quick")
        s = db.last_good_run(self.site, "sweep")
        self.last_quick = parse_iso(q["finished"]) if q else None
        self.last_sweep = parse_iso(s["finished"]) if s else None
        self.data_at = max((t for t in (self.last_quick, self.last_sweep) if t), default=None)
        if self.last_quick:
            # always take a fresh look right after the app starts
            self.last_quick = None
        while not self.stop_event.is_set():
            cfg = self.cfg()
            self.fetcher.delay = float(cfg["delay_seconds"])
            if not cfg["enabled"]:
                self._set("off", "Turned off", None)
                self._sleep(5)
                continue
            if self.paused:
                self._set("paused", "Paused", None)
                self._sleep(5)
                continue
            if relay.from_office(self.site):
                self._through_the_office()
                self._sleep(relay.EVERY)
                continue
            if self.blocked_reason:
                self._set("blocked", self.blocked_reason, None)
                self._sleep(30)
                continue
            if time.time() < self.busy_until:
                self._set(*self.busy_why, None)
                self._sleep(min(30, self.busy_until - time.time()))
                continue
            mode = self._due()
            if mode is None:
                nxt = min(self._next_quick(), self._next_sweep())
                self._set("idle", "Waiting for the next check", None)
                self._sleep(max(1.0, min(30.0, (nxt - now_utc()).total_seconds())))
                continue
            self._run_mode(mode)

    def _due(self) -> str | None:
        if self.pending:
            mode, self.pending = self.pending, None
            return mode
        now = now_utc()
        if self.last_quick is None or now >= self._next_quick():
            return "quick"
        if self.needs_fix:
            return None
        if self.last_sweep is None or now >= self._next_sweep():
            return "sweep"
        return None

    def _sleep(self, seconds: float) -> None:
        self.wake.wait(max(0.1, seconds))
        self.wake.clear()

    def _run_mode(self, mode: str) -> None:
        ctx = RunContext(mode=mode)
        run_id = db.run_start(self.site, mode)
        self.current_mode = mode
        status = "ok"
        try:
            if mode == "quick":
                self.looking = True
                self._set("quick", "Looking at the newest listings", None)
                self.quick(ctx)
                self.last_quick = self.data_at = now_utc()
            else:
                self._sweep_ctx = ctx
                prev = db.last_good_run(self.site, "sweep")
                self.expected_pages = int(prev["pages"]) if prev and prev["pages"] else None
                self._set("sweep", "Starting a full sweep", {"done": 0, "total": None})
                self.sweep(ctx)
                self.last_sweep = self.data_at = now_utc()
                if ctx.complete:
                    gone = db.mark_unseen(self.site, ctx.seen_ids, plate_types=self.sweep_types())
                    for g in gone:
                        self.manager.bus.publish("gone", g)
                # the first full pass is the starting point: what was already listed is not "new"
                db.set_baseline_done(self.site)
            self.errors_in_row = 0
            self.last_error = None
            self.needs_fix = None  # a clean run means the page parsed fine again
        except Blocked as exc:
            status = "blocked"
            self.blocked_reason = f"Stopped: {exc}. PlateWatch does not work around bot checks."
            self.last_error = str(exc)
            log.warning("%s blocked: %s", self.site, exc)
            if self.site == relay.SITE and not settings.load()["share"]["send"]:
                db.meta_set(f"from_office:{self.site}", "1")  # this computer is not welcome there: do not ask again
        except Disallowed as exc:
            status = "disallowed"
            self.last_error = str(exc)
            self.needs_fix = str(exc)
        except Busy as exc:
            status = "busy"
            self._wait(exc.retry_after, *BUSY)
            self.last_error = str(exc)
        except NeedsFix as exc:
            status = "needs_fix"
            self.needs_fix = str(exc)
            self.last_error = str(exc)
            log.warning("%s needs a fix: %s", self.site, exc)
            if mode == "quick":
                self.last_quick = now_utc()
            else:
                self.last_sweep = now_utc()
        except FetchError as exc:
            if self.stop_event.is_set():
                status = "stopped"
            else:
                status = "error"
                self.errors_in_row += 1
                self.last_error = str(exc)
                if isinstance(exc, Offline):
                    self._wait(30, *OFFLINE)
                else:
                    self._wait(min(900, 60 * 2 ** min(self.errors_in_row - 1, 4)), "waiting", "The site did not answer, trying again soon")
        except Exception as exc:  # never let one bad page kill the agent
            status = "error"
            self.errors_in_row += 1
            self.last_error = f"{type(exc).__name__}: {exc}"
            log.error("%s crashed in %s\n%s", self.site, mode, traceback.format_exc())
            self._wait(min(1800, 60 * (2 ** min(self.errors_in_row, 5))), "waiting", "Something went wrong, trying again soon")
        finally:
            self.current_mode = None
            self.looking = False
            self._sweep_ctx = None
            self._before_wait = None
            db.run_finish(
                run_id,
                status=status,
                pages=ctx.pages,
                seen=ctx.seen,
                new=ctx.new,
                changed=ctx.changed,
                rejected=ctx.rejected,
                errors=ctx.errors,
                note=ctx.note or (self.last_error or ""),
            )
            self.manager.bus.publish("run", {"site": self.site, "mode": mode, "status": status, "seen": ctx.seen, "new": ctx.new})
            self._set(progress=None)

    def _through_the_office(self) -> None:
        """The office PC reads this site live and passes every check on. Nothing goes from here to the site itself."""
        self.office = self.office or {"agent": {}, "why": None}
        self.blocked_reason = None
        self.pending = None
        try:
            data = self.receiver.fetch()
        except relay.RelayOff as exc:
            self.office["why"] = exc.why
            self.last_error = str(exc)
            if exc.why == relay.NO_LINK and relay.is_fresh(self.office["agent"]):
                return  # one answer missed: what we have is still current
            self._set(*(OFFLINE if exc.why == relay.NO_LINK else AWAY), None)
            return
        if data is not None:
            news = db.share_in(self.site, data)
            db.set_baseline_done(self.site)
            self.office["agent"] = data.get("agent") or {}
            self.data_at = parse_iso(self.office["agent"].get("data_at")) or self.data_at
            for item in news:
                self.manager.bus.publish(item.pop("kind"), item)
            self.manager.bus.publish("run", {"site": self.site, "mode": "quick", "status": "ok", "new": len(news)})
        self.last_error = None
        fresh = relay.is_fresh(self.office["agent"])
        self.office["why"] = None if fresh else relay.NOTHING
        self._set(*(("idle", "Read live by the office PC") if fresh else AWAY), None)
        if data is not None:
            self.manager.bus.publish("agent", self.status())  # same state, new times

    def _wait(self, seconds: float, state: str, action: str) -> None:
        self.busy_until = time.time() + seconds
        self.busy_why = (state, action)

    def _look_during_sweep(self) -> None:
        """The quick look that falls due in the middle of a sweep: new listings are caught on time, every time."""
        if self._sweep_ctx is None or self.looking:
            return
        asked = self.pending == "quick"  # "Check now" does not wait for the sweep either
        if not asked and self.last_quick is not None and now_utc() < self._next_quick():
            return
        if asked:
            self.pending = None
        look = RunContext(mode="quick")
        run_id = db.run_start(self.site, "quick")
        action, progress = self.action, self.progress
        status = "error"
        self.looking = True
        self._set(action="Looking at the newest listings", progress=progress)
        try:
            self.quick(look)
            self.last_quick = self.data_at = now_utc()
            # a listing that was re-posted while the sweep was on its way to it has now been seen too
            self._sweep_ctx.seen_ids |= look.seen_ids
            status = "ok"
        finally:
            self.looking = False
            db.run_finish(
                run_id, status=status, pages=look.pages, seen=look.seen, new=look.new,
                changed=look.changed, rejected=look.rejected, errors=look.errors, note=look.note,
            )
            self.manager.bus.publish("run", {"site": self.site, "mode": "quick", "status": status, "seen": look.seen, "new": look.new})
            self._set(action=action, progress=progress)

    # ----- what subclasses use -----

    def sweep_types(self) -> tuple[str, ...] | None:
        """Plate types a full sweep covers. None = all types this agent saves."""
        return None

    def handle(self, ctx: RunContext, raws: list[RawListing]) -> None:
        """Check every listing, save the good ones, keep out the rest with a reason."""
        rows = []
        for raw in raws:
            row, reason = validate(raw)
            if row is None:
                ctx.rejected += 1
                detail = json.dumps({"city": raw.city, "code": raw.code, "number": raw.number, "price": raw.price}, ensure_ascii=False)
                if db.add_reject(self.site, raw.site_id, raw.url, reason, detail):
                    self.manager.bus.publish(
                        "kept_out",
                        {"site": self.site, "site_id": raw.site_id, "reason": reason, "label": REASONS.get(reason, reason), "number": raw.number, "code": raw.code},
                    )
                continue
            rows.append(row)
        if not rows:
            return
        db.clear_rejects(self.site, [r["site_id"] for r in rows])
        result = db.apply_listings(self.site, rows)
        ctx.seen += result["seen"]
        ctx.seen_ids.update(r["site_id"] for r in rows)
        ctx.new += len(result["new"])
        ctx.changed += len(result["price"])
        for item in result["new"]:
            self.manager.bus.publish("new", item)
        for item in result["price"]:
            self.manager.bus.publish("price", item)
        for item in result["back"]:
            self.manager.bus.publish("back", item)

    def check_stop(self) -> None:
        """Called before every page: stop or pause when asked to, and keep the quick looks on time."""
        if self.stop_event.is_set():
            raise FetchError("stopping")
        while self.paused and not self.stop_event.is_set():
            self._set("paused", "Paused", self.progress)
            self._sleep(2)
        if self.stop_event.is_set():
            raise FetchError("stopping")
        if self.state == "paused":
            self._set("sweep" if self._sweep_ctx is not None else "quick")
        self._look_during_sweep()

    def quick(self, ctx: RunContext) -> None:  # pragma: no cover - implemented by each site
        raise NotImplementedError

    def sweep(self, ctx: RunContext) -> None:  # pragma: no cover - implemented by each site
        raise NotImplementedError
