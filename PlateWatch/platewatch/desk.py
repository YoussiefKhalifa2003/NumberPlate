"""The optional link to the plates desk (the estimation model), behind the "Desk" toggle.

PlateWatch never imports the desk's code. It talks to a running desk over HTTP, signed in like any user:
  GET  /api/auth/status   is sign-in on?
  POST /api/auth/login    once, from Settings; only the session cookie is kept, never the password
  POST /api/predict       one plate at a time, slowly, in the background; results are cached for a week
If the desk is not running, the toggle simply shows "desk offline" and nothing else changes.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.request
from http.cookies import SimpleCookie

from . import db, paths, settings
from .plates import iso, now_utc

log = logging.getLogger("platewatch.desk")

COOKIE = "plate_sid"


class DeskError(Exception):
    pass


class DeskBridge(threading.Thread):
    def __init__(self, manager):
        super().__init__(daemon=True, name="desk-bridge")
        self.manager = manager
        self.stop_event = threading.Event()
        self.wake = threading.Event()
        self.state = "unknown"  # offline | signed_out | ready | error
        self.auth_on: bool | None = None
        self.user: dict | None = None
        self.last_error: str | None = None
        self.checked_at = None
        self.filled = 0
        self._token = self._load_token()

    # ----- token storage -----

    def _load_token(self) -> str | None:
        p = paths.desk_session_path()
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            return data.get("token") or None
        except (OSError, ValueError):
            return None

    def _save_token(self, token: str | None) -> None:
        p = paths.desk_session_path()
        if token:
            p.write_text(json.dumps({"token": token, "saved": iso(now_utc())}), encoding="utf-8")
        elif p.exists():
            p.unlink()
        self._token = token

    # ----- http -----

    def base(self) -> str:
        return settings.load()["desk"]["url"].rstrip("/")

    def _call(self, method: str, path: str, body: dict | None = None, timeout: float = 20) -> tuple[int, dict | None, list[str]]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base() + path, data=data, method=method)
        req.add_header("Accept", "application/json")
        req.add_header("User-Agent", "PlateWatch")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if self._token:
            req.add_header("Cookie", f"{COOKIE}={self._token}")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                cookies = resp.headers.get_all("Set-Cookie") or []
                status = resp.status
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            cookies = exc.headers.get_all("Set-Cookie") or [] if exc.headers else []
            status = exc.code
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            raise DeskError("offline") from exc
        try:
            payload = json.loads(raw.decode("utf-8")) if raw else None
        except ValueError:
            payload = None
        return status, payload, cookies

    # ----- public -----

    def status(self) -> dict:
        cfg = settings.load()["desk"]
        return {
            "show": cfg["show"],
            "url": cfg["url"],
            "email": cfg["email"],
            "state": self.state,
            "auth_on": self.auth_on,
            "user": (self.user or {}).get("name") or (self.user or {}).get("email"),
            "error": self.last_error,
            "checked_at": iso(self.checked_at),
            "coverage": db.desk_coverage(),
        }

    def check(self) -> dict:
        try:
            st, payload, _ = self._call("GET", "/api/auth/status", timeout=6)
            if st != 200 or not isinstance(payload, dict):
                raise DeskError(f"the desk answered {st}")
            self.auth_on = bool(payload.get("enabled", True))
            if not self.auth_on:
                self.state, self.user, self.last_error = "ready", None, None
            elif not self._token:
                self.state, self.user = "signed_out", None
            else:
                st, payload, _ = self._call("GET", "/api/auth/me", timeout=6)
                if st == 200 and isinstance(payload, dict) and payload.get("user"):
                    self.state, self.user, self.last_error = "ready", payload["user"], None
                else:
                    self.state, self.user = "signed_out", None
        except DeskError as exc:
            self.state = "offline"
            self.last_error = None if str(exc) == "offline" else str(exc)
        self.checked_at = now_utc()
        return self.status()

    def login(self, email: str, password: str) -> dict:
        try:
            st, payload, cookies = self._call("POST", "/api/auth/login", {"email": email, "password": password, "remember": True})
        except DeskError as exc:
            raise DeskError("The desk is not running at that address") from exc
        if st != 200:
            detail = (payload or {}).get("detail") if isinstance(payload, dict) else None
            raise DeskError("Wrong email or password" if st in (400, 401, 403) else f"The desk said: {detail or st}")
        token = None
        for header in cookies:
            jar = SimpleCookie()
            jar.load(header)
            if COOKIE in jar:
                token = jar[COOKIE].value
        if not token:
            raise DeskError("The desk did not start a session")
        self._save_token(token)
        settings.update({"desk": {"email": email}})
        self.check()
        self.wake.set()
        return self.status()

    def logout(self) -> dict:
        try:
            if self._token:
                self._call("POST", "/api/auth/logout", {}, timeout=6)
        except DeskError:
            pass
        self._save_token(None)
        self.state, self.user = "signed_out", None
        return self.status()

    def estimate(self, plate_type: str, category: str, number: str) -> dict:
        if plate_type == "private":
            cat = int(category)
        elif plate_type == "motorcycle":
            cat = 1
        else:
            cat = 0
        st, payload, _ = self._call("POST", "/api/predict", {"number": number, "plate_type": plate_type, "category_id": cat}, timeout=30)
        if st == 401:
            self.state = "signed_out"
            raise DeskError("signed_out")
        if st != 200 or not isinstance(payload, dict):
            detail = (payload or {}).get("detail") if isinstance(payload, dict) else None
            raise DeskError(str(detail or f"desk answered {st}"))
        return {"low": payload.get("low"), "mid": payload.get("mid"), "high": payload.get("high")}

    # ----- background fill -----

    def stop(self) -> None:
        self.stop_event.set()
        self.wake.set()

    def run(self) -> None:
        last_check = 0.0
        while not self.stop_event.is_set():
            show = settings.load()["desk"]["show"]
            if not show:
                self.wake.wait(10)
                self.wake.clear()
                continue
            if time.time() - last_check > 60 or self.state in ("unknown",):
                self.check()
                last_check = time.time()
                self.manager.bus.publish("desk", self.status())
            if self.state != "ready":
                self.wake.wait(20)
                self.wake.clear()
                continue
            todo = db.desk_todo(limit=25)
            if not todo:
                self.wake.wait(30)
                self.wake.clear()
                continue
            done_now = []
            for item in todo:
                if self.stop_event.is_set() or not settings.load()["desk"]["show"]:
                    break
                try:
                    est = self.estimate(item["plate_type"], item["category"], item["number"])
                    db.desk_set(item["plate_key"], **est)
                    self.filled += 1
                    done_now.append({"plate_key": item["plate_key"], **est})
                except DeskError as exc:
                    if str(exc) in ("offline", "signed_out"):
                        self.state = "offline" if str(exc) == "offline" else "signed_out"
                        break
                    db.desk_set(item["plate_key"], error=str(exc)[:200])
                except Exception as exc:  # keep going on odd plates
                    db.desk_set(item["plate_key"], error=f"{type(exc).__name__}")
                    log.warning("desk estimate failed for %s: %s", item["plate_key"], exc)
                time.sleep(0.4)
            if done_now:
                self.manager.bus.publish("desk_estimates", {"items": done_now, "coverage": db.desk_coverage()})
