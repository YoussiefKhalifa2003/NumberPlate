"""The one way PlateWatch talks to websites.

Rules it always follows:
  * fetches through the computer's own curl, identifying itself as PlateWatch
  * asks robots.txt first and never opens a path a site disallows
  * one request at a time per site, with a polite pause (plus a little random jitter)
  * stops at the first sign of a bot check (Cloudflare, Imperva, captcha): no workarounds
  * backs off when a site is busy (429 / 5xx)
  * rides out trouble on the page it is on: a page that broke off, a site that is overloaded for a minute, or a
    laptop that lost its Wi-Fi. It waits and asks for that page again, instead of starting the whole job over
"""

from __future__ import annotations

import os
import random
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.robotparser
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from . import __version__, paths

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    f"Chrome/130.0 Safari/537.36 PlateWatch/{__version__}"
)

CHALLENGE_MARKERS = (
    "just a moment...",
    "cf-chl",
    "challenge-platform",
    "attention required! | cloudflare",
    "pardon our interruption",
    "incapsula",
    "px-captcha",
    "are you a robot",
    "g-recaptcha",
    "h-captcha",
)


NO_CONNECTION = (5, 6, 7)  # curl: the name could not be looked up, or no connection could be opened
OFFLINE_WAITS = (5, 10, 15, 30)  # seconds between tries while there is no connection (then every 30)
OFFLINE_GIVE_UP_S = 30 * 60
HICCUP_WAITS = (5, 20)  # a page that timed out or broke off gets two more tries
SITE_ERROR_WAITS = (60, 180, 300)  # the site answered 5xx: leave it alone for longer each time, then ask again


class FetchError(Exception):
    """Network trouble or an unexpected answer. Worth retrying later."""


class Offline(FetchError):
    """No connection could be opened: the Wi-Fi is off, the computer just woke up, or the site is unreachable."""


class Blocked(FetchError):
    """The site showed a bot check. The agent must stop, not work around it."""


class Disallowed(FetchError):
    """robots.txt says no."""


class Busy(FetchError):
    """429 or 5xx: the site wants us to slow down."""

    def __init__(self, message: str, retry_after: float = 120):
        super().__init__(message)
        self.retry_after = retry_after


@dataclass
class Response:
    status: int
    text: str
    url: str
    seconds: float


def curl_path() -> str:
    system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"
    if system.exists():
        return str(system)
    found = shutil.which("curl")
    if found:
        return found
    raise FetchError("curl was not found on this computer")


def looks_challenged(status: int, text: str) -> bool:
    head = text[:20000].lower()
    if status in (403, 429, 503) and any(m in head for m in CHALLENGE_MARKERS):
        return True
    # A 200 page that is only a challenge shell
    if len(text) < 15000 and ("just a moment..." in head or "pardon our interruption" in head):
        return True
    return False


class Fetcher:
    def __init__(self, site: str, delay_seconds: float = 5.0, stop_event: threading.Event | None = None):
        self.site = site
        self.delay = float(delay_seconds)
        self._stop = stop_event or threading.Event()
        self._last = 0.0
        self._lock = threading.Lock()
        self._robots: dict[str, tuple[float, urllib.robotparser.RobotFileParser]] = {}
        self.jar = paths.data_dir() / "cookies" / f"{site}.txt"
        self.jar.parent.mkdir(parents=True, exist_ok=True)
        self.requests = 0
        self.bytes = 0
        # told when it has to wait ("offline" or "busy", and for how many seconds) and when it can go on (None, 0)
        self.on_wait: Callable[[str | None, float], None] | None = None

    # ----- politeness -----

    def _wait_turn(self) -> None:
        with self._lock:
            gap = self.delay + random.uniform(0, self.delay * 0.4)
            wait = self._last + gap - time.monotonic()
            while wait > 0:
                if self._stop.wait(min(wait, 0.5)):
                    raise FetchError("stopping")
                wait = self._last + gap - time.monotonic()
            self._last = time.monotonic()

    def _pause(self, seconds: float) -> None:
        if self._stop.wait(seconds):
            raise FetchError("stopping")
        self._last = time.monotonic()

    def _wait_out(self, why: str, seconds: float) -> None:
        if self.on_wait:
            self.on_wait(why, seconds)
        self._pause(seconds)

    def _patiently(self, args: list[str], *, count: bool = True) -> Response:
        """One page, through the ordinary troubles of a network. Raises only when waiting did not help."""
        lost_at = None
        waits = hiccups = site_errors = 0
        while True:
            try:
                resp = self._run(args, count=count)
            except Offline:
                lost_at = lost_at or time.time()
                if time.time() - lost_at > OFFLINE_GIVE_UP_S:
                    raise
                self._wait_out("offline", OFFLINE_WAITS[min(waits, len(OFFLINE_WAITS) - 1)])
                waits += 1
                continue
            except FetchError:
                if hiccups >= len(HICCUP_WAITS):
                    raise
                self._pause(HICCUP_WAITS[hiccups])
                hiccups += 1
                continue
            if resp.status >= 500 and site_errors < len(SITE_ERROR_WAITS) and not looks_challenged(resp.status, resp.text):
                self._wait_out("busy", SITE_ERROR_WAITS[site_errors])
                site_errors += 1
                continue
            if self.on_wait:
                self.on_wait(None, 0)
            return resp

    def _robots_for(self, url: str) -> urllib.robotparser.RobotFileParser:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        cached = self._robots.get(origin)
        if cached and time.monotonic() - cached[0] < 6 * 3600:
            return cached[1]
        parser = urllib.robotparser.RobotFileParser()
        # rules that could not be read are not permission: the error goes up and the agent asks again later
        resp = self._patiently(["-L", f"{origin}/robots.txt"], count=False)
        if resp.status >= 500:
            raise Busy(f"robots.txt answered {resp.status}", retry_after=180)
        if resp.status == 200:
            parser.parse(resp.text.splitlines())
        elif resp.status in (401, 403):
            parser.parse(["User-agent: *", "Disallow: /"])
        else:
            parser.parse([])
        self._robots[origin] = (time.monotonic(), parser)
        return parser

    def allowed(self, url: str) -> bool:
        parser = self._robots_for(url)
        return parser.can_fetch(USER_AGENT, url) and parser.can_fetch("PlateWatch", url)

    # ----- requests -----

    def get(self, url: str, *, headers: dict | None = None) -> Response:
        return self._request(url, headers=headers)

    def post_json(self, url: str, body: str, *, headers: dict | None = None) -> Response:
        return self._request(url, headers={"Content-Type": "application/json", "Accept": "application/json", **(headers or {})}, body=body)

    def _request(self, url: str, *, headers: dict | None = None, body: str | None = None) -> Response:
        if not self.allowed(url):
            raise Disallowed(f"robots.txt does not allow {urlsplit(url).path}")
        self._wait_turn()
        args = ["-L"]
        for k, v in (headers or {}).items():
            args += ["-H", f"{k}: {v}"]
        body_file = None
        if body is not None:
            fd, body_file = tempfile.mkstemp(prefix="pw_", suffix=".json")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(body)
            args += ["-X", "POST", "--data-binary", f"@{body_file}"]
        args.append(url)
        try:
            resp = self._patiently(args)
        finally:
            if body_file:
                try:
                    os.unlink(body_file)
                except OSError:
                    pass
        if looks_challenged(resp.status, resp.text):
            raise Blocked(f"{urlsplit(url).netloc} showed a bot check")
        if resp.status == 429:
            raise Busy("the site asked us to slow down", retry_after=600)
        if resp.status >= 500:
            raise Busy(f"the site answered {resp.status}", retry_after=180)
        return resp

    def _run(self, args: list[str], *, count: bool = True) -> Response:
        fd, out_file = tempfile.mkstemp(prefix="pw_", suffix=".html")
        os.close(fd)
        cmd = [
            curl_path(), "-sS", "--compressed", "--max-time", "45", "--connect-timeout", "15",
            "-A", USER_AGENT, "-H", "Accept-Language: en-US,en;q=0.8",
            "-b", str(self.jar), "-c", str(self.jar),
            "-o", out_file, "-w", "%{http_code} %{time_connect} %{url_effective}",
        ] + args
        started = time.monotonic()
        try:
            flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            proc = subprocess.run(cmd, capture_output=True, timeout=60, creationflags=flags)
            trailer = proc.stdout.decode("utf-8", "replace").strip().split(" ", 2)
            status = int(trailer[0]) if trailer and trailer[0].isdigit() else 0
            connected = len(trailer) > 1 and trailer[1].strip("0.,") != ""
            final_url = trailer[2] if len(trailer) > 2 else args[-1]
            raw = Path(out_file).read_bytes() if os.path.exists(out_file) else b""
        except subprocess.TimeoutExpired as exc:
            raise FetchError("the site took too long to answer") from exc
        finally:
            try:
                os.unlink(out_file)
            except OSError:
                pass
        if proc.returncode != 0:
            # also when a status came first: a page that broke off half way must not pass for a whole one
            err = proc.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or ["network error"]
            no_link = proc.returncode in NO_CONNECTION or (proc.returncode == 28 and not connected)
            raise (Offline if no_link else FetchError)(err[0][:200])
        if count:
            self.requests += 1
            self.bytes += len(raw)
        return Response(status=status, text=raw.decode("utf-8", "replace"), url=final_url, seconds=time.monotonic() - started)
