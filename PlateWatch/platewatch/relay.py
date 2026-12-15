"""One website, read on one computer and shown live on another.

xplate.com answers the office PC normally but asks a Mac for a human check. PlateWatch does not get around
such checks. Instead the office PC, which does read the site live, passes every check on:

  office PC   after each look at xplate it puts what changed into one small file on a branch of its own in the
              project's GitHub repository (each time the same single commit, replaced: no history builds up)
  the Mac     asks GitHub every few seconds whether that file is new, and saves the changes. It never contacts
              xplate itself.

The file holds what the listings page shows: plate, price, link, times. Never a seller's name or phone number.

A public repository needs no key. A private one needs a read-only GitHub key, pasted once into xplate's card.
"""

from __future__ import annotations

import gzip
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import timedelta

from . import db, paths, settings
from .fetch import NO_CONNECTION, curl_path
from .plates import iso, now_utc, parse_iso

log = logging.getLogger("platewatch.relay")

SITE = "xplate"
REPO = "YoussiefKhalifa2003/NumberPlate"
BRANCH = "live-xplate"
FILE = "xplate.json.gz"
VERSION = 1

WINDOW = timedelta(hours=48)  # each file carries the last two days, so a Mac that was off catches up in one go
EVERY = 15  # seconds between the Mac's questions to GitHub
STALE = timedelta(minutes=16)  # three missed checks: the office PC is off or offline, and the card says so
MAX_BYTES = 40_000_000

NO_KEY = "key"  # GitHub does not show the file: the repository is private and the key is missing or wrong
NO_LINK = "offline"
NOTHING = "nothing"  # the office PC has not sent anything (lately)


class RelayOff(Exception):
    """The office PC's checks cannot be had right now. `why` is NO_KEY, NO_LINK or NOTHING."""

    def __init__(self, why: str, detail: str = ""):
        super().__init__(detail or why)
        self.why = why


# ------------------------------------------------------------------------------------------------ the office PC


class Sender(threading.Thread):
    """Passes each finished look at xplate on. Only runs where Settings say so (share.send)."""

    def __init__(self, manager):
        super().__init__(daemon=True, name="relay-sender")
        self.manager = manager
        self.stop_event = threading.Event()
        self.sent_at = None
        self.last_error: str | None = None

    def stop(self) -> None:
        self.stop_event.set()

    def run(self) -> None:
        done = None
        while not self.stop_event.wait(2):
            agent = self.manager.agents.get(SITE)
            if agent is None or not settings.load()["share"]["send"]:
                continue
            mark = (agent.data_at, bool(agent.blocked_reason))
            if agent.last_quick is None or mark == done:  # nothing to say before the first look since the start
                continue
            try:
                publish(pack(agent.status()))
                done, self.sent_at, self.last_error = mark, now_utc(), None
            except Exception as exc:  # the agents go on; the next look tries again
                if str(exc) != self.last_error:
                    log.warning("could not pass xplate on: %s", exc)
                self.last_error = str(exc)
                self.stop_event.wait(20)


def pack(status: dict) -> bytes:
    now = now_utc()
    body = {
        "version": VERSION,
        "site": SITE,
        "sent_at": iso(now),
        "agent": {k: status.get(k) for k in ("last_quick", "last_sweep", "next_quick", "next_sweep", "data_at", "quick_minutes", "sweep_hours")},
        **db.share_out(SITE, iso(now - WINDOW)),
    }
    return gzip.compress(json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 6, mtime=0)


def _git(args: list[str], *, data: bytes | None = None, timeout: int = 60) -> str:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    for who in ("AUTHOR", "COMMITTER"):
        env[f"GIT_{who}_NAME"], env[f"GIT_{who}_EMAIL"] = "PlateWatch", "platewatch@localhost"
    flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
    proc = subprocess.run(["git", *args], input=data if data is not None else b"", capture_output=True, timeout=timeout, env=env, creationflags=flags)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr.decode("utf-8", "replace").strip().splitlines() or ["git failed"])[-1][:200])
    return proc.stdout.decode("utf-8", "replace").strip()


def publish(blob: bytes, url: str | None = None) -> str:
    """One commit without a past, on our own branch only, from a small repository of our own (never the project's)."""
    home = paths.data_dir() / "share.git"
    shutil.rmtree(home, ignore_errors=True)
    _git(["init", "--bare", "--quiet", str(home)])
    at = f"--git-dir={home}"
    sha = _git([at, "hash-object", "-w", "--stdin"], data=blob)
    tree = _git([at, "mktree"], data=f"100644 blob {sha}\t{FILE}\n".encode())
    commit = _git([at, "commit-tree", tree, "-m", "xplate, live from the office PC"])
    _git([at, "push", "--quiet", "--force", url or f"https://github.com/{REPO}.git", f"{commit}:refs/heads/{BRANCH}"], timeout=120)
    return commit


# ------------------------------------------------------------------------------------------------ the Mac


def key_path():
    return paths.data_dir() / "github_key"


def load_key() -> str | None:
    try:
        return key_path().read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def save_key(key: str) -> None:
    path = key_path()
    if not key:
        path.unlink(missing_ok=True)
        return
    path.write_text(key, encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass


def _ask(url: str, headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
    """One GET to GitHub with the computer's own curl. Headers go in on stdin, so a key never shows in the process list."""
    cfg = "".join(f'header = "{k}: {v}"\n' for k, v in headers.items())
    flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
    cmd = [curl_path(), "-q", "-sS", "-i", "--suppress-connect-headers", "--max-time", "45", "--connect-timeout", "10", "--max-filesize", str(MAX_BYTES), "-A", "PlateWatch", "-K", "-", url]
    try:
        proc = subprocess.run(cmd, input=cfg.encode("utf-8"), capture_output=True, timeout=60, creationflags=flags)
    except subprocess.TimeoutExpired as exc:
        raise RelayOff(NO_LINK, "GitHub took too long to answer") from exc
    if proc.returncode != 0:
        detail = (proc.stderr.decode("utf-8", "replace").strip().splitlines() or ["no answer from GitHub"])[-1][:200]
        if proc.returncode not in NO_CONNECTION:
            log.info("GitHub: %s", detail)
        raise RelayOff(NO_LINK, detail)
    raw = proc.stdout
    while True:  # an interim answer (a "100", a proxy's "200") can come before the real one
        head, _, rest = raw.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        status = int(lines[0].split()[1])
        if rest.startswith(b"HTTP/"):
            raw = rest
            continue
        return status, {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in lines[1:])}, rest


class Receiver:
    """Fetches the office PC's newest file, when there is a new one."""

    def __init__(self):
        self._mark: str | None = None

    def forget(self) -> None:
        self._mark = None

    def fetch(self) -> dict | None:
        """The newest file, or None when it is the one we already have. Raises RelayOff."""
        key = load_key()
        try:
            blob = self._with_key(key) if key else self._open()
        except RelayOff as exc:
            if not key or exc.why != NO_KEY:
                raise
            blob = self._open()  # an expired key does not matter while the repository is public
        if blob is None:
            return None
        try:
            data = json.loads(gzip.decompress(blob).decode("utf-8"))
        except (OSError, ValueError, EOFError) as exc:
            self._mark = None
            raise RelayOff(NO_LINK, "the file came through broken") from exc
        if data.get("version") != VERSION or data.get("site") != SITE:
            raise RelayOff(NOTHING, "made by another version of PlateWatch")
        return data

    def _open(self) -> bytes | None:
        # which commit is the newest: asked the way git itself asks, so it is never an old cached answer
        status, _, body = _ask(f"https://github.com/{REPO}.git/info/refs?service=git-upload-pack", {})
        if status in (401, 403, 404):
            raise RelayOff(NO_KEY, "the repository is private")
        if status != 200:
            raise RelayOff(NO_LINK, f"GitHub answered {status}")
        found = re.search(rb"([0-9a-f]{40}) refs/heads/" + BRANCH.encode() + rb"\n", body)
        if not found:
            raise RelayOff(NOTHING, "the office PC has not sent anything yet")
        sha = found.group(1).decode()
        if sha == self._mark:
            return None
        status, _, body = _ask(f"https://raw.githubusercontent.com/{REPO}/{sha}/{FILE}", {})
        if status != 200:
            raise RelayOff(NO_LINK, f"GitHub answered {status}")
        self._mark = sha
        return body

    def _with_key(self, key: str) -> bytes | None:
        headers = {"Authorization": f"Bearer {key}", "Accept": "application/vnd.github.raw+json", "X-GitHub-Api-Version": "2022-11-28"}
        if self._mark:
            headers["If-None-Match"] = self._mark
        status, got, body = _ask(f"https://api.github.com/repos/{REPO}/contents/{FILE}?ref={BRANCH}", headers)
        if status == 304:
            return None
        if status in (401, 403, 404):
            raise RelayOff(NO_KEY, "GitHub does not accept the key" if status == 401 else "the key cannot read the repository")
        if status != 200:
            raise RelayOff(NO_LINK, f"GitHub answered {status}")
        self._mark = (got.get("etag") or "").replace('\\', "").replace('"', '\\"') or None
        return body


def from_office(site: str) -> bool:
    """Is this website shown through the office PC on this computer? (On a Mac, or once the site has refused us.)"""
    if site != SITE or settings.load()["share"]["send"]:
        return False
    return sys.platform == "darwin" or os.environ.get("PLATEWATCH_FROM_OFFICE") == "1" or db.meta_get(f"from_office:{site}") == "1"


def is_fresh(agent: dict) -> bool:
    last = parse_iso(agent.get("last_quick"))
    return last is not None and now_utc() - last < STALE
