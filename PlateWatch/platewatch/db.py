"""SQLite store. One connection per thread, WAL mode so agents and the web page never block each other.

Tables
  listings        one row per listing per website (the newest known state)
  events          new / price / gone / back, the history behind every change
  views_log       view counts over time (xplate, luxuryplates): demand
  rejects         rows the Abu Dhabi checks kept out, with the reason
  runs            each quick look or sweep an agent did
  desk_estimates  cached estimates from the plates desk (only used when the toggle is on)
  meta            small key/value facts (e.g. when a site's first full sweep finished)
"""

from __future__ import annotations

import json
import re
import sqlite3
import statistics
import threading
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

from . import paths
from .models import REASONS, SITE_LABELS
from .plates import iso, now_utc, parse_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    id              INTEGER PRIMARY KEY,
    site            TEXT NOT NULL,
    site_id         TEXT NOT NULL,
    url             TEXT,
    plate_type      TEXT NOT NULL,
    category        TEXT NOT NULL,
    number          TEXT NOT NULL,
    digits          INTEGER NOT NULL,
    pattern         TEXT,
    family          TEXT,
    plate_key       TEXT NOT NULL,
    price           INTEGER,
    call_for_price  INTEGER NOT NULL DEFAULT 0,
    first_price     INTEGER,
    views           INTEGER,
    listed_at       TEXT,
    bumped_at       TEXT,
    fresh_at        TEXT,
    featured        INTEGER NOT NULL DEFAULT 0,
    baseline        INTEGER NOT NULL DEFAULT 0,
    first_seen      TEXT NOT NULL,
    last_seen       TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'active',
    gone_at         TEXT,
    missed          INTEGER NOT NULL DEFAULT 0,
    price_changes   INTEGER NOT NULL DEFAULT 0,
    last_price_change TEXT,
    UNIQUE (site, site_id)
);
CREATE INDEX IF NOT EXISTS ix_listings_key ON listings (plate_key);
CREATE INDEX IF NOT EXISTS ix_listings_status ON listings (status, site);
CREATE INDEX IF NOT EXISTS ix_listings_fresh ON listings (fresh_at);
CREATE INDEX IF NOT EXISTS ix_listings_seen ON listings (first_seen);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY,
    ts          TEXT NOT NULL,
    site        TEXT NOT NULL,
    listing_id  INTEGER NOT NULL,
    plate_key   TEXT NOT NULL,
    kind        TEXT NOT NULL,
    old_value   INTEGER,
    new_value   INTEGER
);
CREATE INDEX IF NOT EXISTS ix_events_ts ON events (ts);
CREATE INDEX IF NOT EXISTS ix_events_listing ON events (listing_id);
CREATE INDEX IF NOT EXISTS ix_events_key ON events (plate_key);

CREATE TABLE IF NOT EXISTS views_log (
    listing_id  INTEGER NOT NULL,
    ts          TEXT NOT NULL,
    views       INTEGER NOT NULL,
    PRIMARY KEY (listing_id, ts)
);

CREATE TABLE IF NOT EXISTS rejects (
    id          INTEGER PRIMARY KEY,
    site        TEXT NOT NULL,
    site_id     TEXT NOT NULL,
    url         TEXT,
    reason      TEXT NOT NULL,
    detail      TEXT,
    first_ts    TEXT NOT NULL,
    last_ts     TEXT NOT NULL,
    times       INTEGER NOT NULL DEFAULT 1,
    UNIQUE (site, site_id, reason)
);
CREATE INDEX IF NOT EXISTS ix_rejects_ts ON rejects (last_ts);

CREATE TABLE IF NOT EXISTS runs (
    id          INTEGER PRIMARY KEY,
    site        TEXT NOT NULL,
    mode        TEXT NOT NULL,
    started     TEXT NOT NULL,
    finished    TEXT,
    pages       INTEGER NOT NULL DEFAULT 0,
    seen        INTEGER NOT NULL DEFAULT 0,
    new         INTEGER NOT NULL DEFAULT 0,
    changed     INTEGER NOT NULL DEFAULT 0,
    rejected    INTEGER NOT NULL DEFAULT 0,
    errors      INTEGER NOT NULL DEFAULT 0,
    status      TEXT NOT NULL DEFAULT 'running',
    note        TEXT
);
CREATE INDEX IF NOT EXISTS ix_runs_site ON runs (site, started);

CREATE TABLE IF NOT EXISTS desk_estimates (
    plate_key   TEXT PRIMARY KEY,
    low         INTEGER,
    mid         INTEGER,
    high        INTEGER,
    fetched_at  TEXT NOT NULL,
    error       TEXT
);

CREATE TABLE IF NOT EXISTS meta (
    key         TEXT PRIMARY KEY,
    value       TEXT
);
"""

VIEWS_LOG_EVERY = timedelta(hours=6)
GONE_AFTER_MISSES = 2
REJECTS_KEEP_DAYS = 7  # a kept-out listing not seen for a week has left the site

_local = threading.local()
_db_file: Path | None = None
_init_lock = threading.Lock()

# Counts writes that change what the workbook shows, so the Excel saver can follow the data.
_changes = 0
_changes_lock = threading.Lock()


def _note_changes(n: int) -> None:
    global _changes
    if n > 0:
        with _changes_lock:
            _changes += n


def change_count() -> int:
    """Goes up after every saved change the workbook shows: a listing added (first sweeps too), a price
    change, a listing gone or back. New view counts and "last seen" times do not count."""
    return _changes


def init(path: Path | None = None) -> Path:
    global _db_file
    with _init_lock:
        _db_file = Path(path) if path else paths.db_path()
        _db_file.parent.mkdir(parents=True, exist_ok=True)
        _local.__dict__.clear()
        con = _connect_new()
        con.executescript(SCHEMA)
        _migrate(con)
        con.close()
        return _db_file


# Event kinds. new/price/gone/back are market news; listed/delisted only keep a plate's own history:
#   new       a plate PlateWatch had never seen
#   listed    another listing of a plate already for sale (a re-post, or the same plate on a second website)
#   delisted  one listing went away while the plate is still for sale elsewhere
#   gone      the plate is no longer listed anywhere
#   back      a plate that was gone is listed again
MARKET_KINDS = ("new", "price", "gone", "back")


def _migrate(con: sqlite3.Connection) -> None:
    version = con.execute("PRAGMA user_version").fetchone()[0]
    if version < 1:
        # v1: sellers re-post the same plate under new listing ids (xplate does it hourly). Re-posts are not
        # new plates, and a re-post's old listing going away is not the plate going away.
        earlier = """o.plate_key = l.plate_key AND o.id != l.id
                     AND (o.first_seen < l.first_seen OR (o.first_seen = l.first_seen AND o.id < l.id))"""
        con.execute("BEGIN IMMEDIATE")
        try:
            reposts = con.execute(f"""
                SELECT l.id, EXISTS(SELECT 1 FROM listings o WHERE {earlier}
                                    AND (o.gone_at IS NULL OR o.gone_at >= l.first_seen)) AS plate_was_listed
                FROM listings l WHERE l.baseline = 0 AND EXISTS(SELECT 1 FROM listings o WHERE {earlier})
                ORDER BY l.first_seen, l.id""").fetchall()
            for r in reposts:  # oldest first, so each re-post inherits from an already-fixed one
                con.execute(f"""UPDATE listings SET fresh_at = (SELECT MAX(o.fresh_at) FROM listings o, listings l
                                                                WHERE l.id = ? AND {earlier}) WHERE id = ?""", (r["id"], r["id"]))
                con.execute("UPDATE events SET kind = ? WHERE listing_id = ? AND kind = 'new'", ("listed" if r["plate_was_listed"] else "back", r["id"]))
            # a listing that went away while another listing of the plate was still up
            con.execute("""
                UPDATE events SET kind = 'delisted' WHERE kind = 'gone' AND EXISTS(
                    SELECT 1 FROM listings o WHERE o.plate_key = events.plate_key AND o.id != events.listing_id
                    AND o.first_seen <= events.ts
                    AND (o.gone_at IS NULL OR o.gone_at > events.ts OR (o.gone_at = events.ts AND o.id > events.listing_id)))""")
            con.execute("""
                UPDATE events SET kind = 'listed' WHERE kind = 'back' AND EXISTS(
                    SELECT 1 FROM listings o WHERE o.plate_key = events.plate_key AND o.id != events.listing_id
                    AND o.first_seen < events.ts AND (o.gone_at IS NULL OR o.gone_at > events.ts))""")
            con.execute("PRAGMA user_version = 1")
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise


def _connect_new() -> sqlite3.Connection:
    if _db_file is None:
        raise RuntimeError("db.init() was not called")
    con = sqlite3.connect(str(_db_file), timeout=20, isolation_level=None, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("PRAGMA busy_timeout=20000")
    con.execute("PRAGMA foreign_keys=ON")
    return con


def conn() -> sqlite3.Connection:
    con = getattr(_local, "con", None)
    if con is None or getattr(_local, "file", None) != _db_file:
        con = _connect_new()
        _local.con = con
        _local.file = _db_file
    return con


@contextmanager
def tx():
    con = conn()
    con.execute("BEGIN IMMEDIATE")
    try:
        yield con
    except BaseException:
        con.execute("ROLLBACK")
        raise
    else:
        con.execute("COMMIT")


def _rows(sql: str, args=()) -> list[dict]:
    return [dict(r) for r in conn().execute(sql, args).fetchall()]


def _one(sql: str, args=()) -> dict | None:
    r = conn().execute(sql, args).fetchone()
    return dict(r) if r else None


def _scalar(sql: str, args=()):
    r = conn().execute(sql, args).fetchone()
    return r[0] if r else None


# ---------- meta ----------

def meta_get(key: str, default: str | None = None) -> str | None:
    r = _one("SELECT value FROM meta WHERE key = ?", (key,))
    return r["value"] if r else default


def meta_set(key: str, value: str | None) -> None:
    with tx() as con:
        con.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def baseline_done(site: str) -> bool:
    return bool(meta_get(f"baseline:{site}"))


def set_baseline_done(site: str) -> None:
    if not baseline_done(site):
        meta_set(f"baseline:{site}", iso(now_utc()))


# ---------- writing listings ----------

def _fresh_at(row: dict, baseline: bool, now_s: str) -> str | None:
    """When the listing first appeared, as best we can tell."""
    if not baseline:
        return now_s
    listed = parse_iso(row.get("listed_at"))
    bumped = parse_iso(row.get("bumped_at"))
    if listed and bumped and listed.date() == bumped.date():
        return iso(bumped)
    if listed and (listed.hour or listed.minute or listed.second):
        return iso(listed)
    if listed:
        return iso(listed.replace(hour=12))
    return None


def apply_listings(site: str, rows: list[dict], *, baseline: bool | None = None) -> dict:
    """Save what an agent just read. Returns the listings that are new, changed price, or came back."""
    now = now_utc()
    now_s = iso(now)
    if baseline is None:
        baseline = not baseline_done(site)
    out = {"new": [], "price": [], "back": [], "seen": 0}
    changed = 0
    with tx() as con:
        for row in rows:
            out["seen"] += 1
            cur = con.execute("SELECT * FROM listings WHERE site = ? AND site_id = ?", (site, row["site_id"])).fetchone()
            if cur is None:
                changed += 1
                # a plate never seen before, a re-post of a plate already for sale, or a plate coming back?
                known = con.execute(
                    """SELECT COUNT(*) AS n, COALESCE(SUM(status = 'active'), 0) AS active, MAX(fresh_at) AS fresh
                       FROM listings WHERE plate_key = ?""",
                    (row["plate_key"],),
                ).fetchone()
                plate_known, plate_listed = known["n"] > 0, known["active"] > 0
                # site dates count during the first sweep; after it, a re-post keeps the plate's first appearance
                fresh = _fresh_at(row, baseline, now_s) if baseline or not plate_known else known["fresh"]
                c = con.execute(
                    """INSERT INTO listings (site, site_id, url, plate_type, category, number, digits, pattern, family,
                           plate_key, price, call_for_price, first_price, views, listed_at, bumped_at, fresh_at, featured,
                           baseline, first_seen, last_seen, status)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'active')""",
                    (
                        site, row["site_id"], row["url"], row["plate_type"], row["category"], row["number"],
                        row["digits"], row["pattern"], row["family"], row["plate_key"], row["price"],
                        row["call_for_price"], row["price"], row["views"], row["listed_at"], row["bumped_at"],
                        fresh, row["featured"], 1 if baseline else 0, now_s, now_s,
                    ),
                )
                lid = c.lastrowid
                if not baseline:
                    kind = "listed" if plate_listed else "back" if plate_known else "new"
                    con.execute(
                        "INSERT INTO events (ts, site, listing_id, plate_key, kind, new_value) VALUES (?,?,?,?,?,?)",
                        (now_s, site, lid, row["plate_key"], kind, row["price"]),
                    )
                    if kind != "listed":
                        out[kind].append(_brief(row, lid, site, fresh))
                if row["views"] is not None:
                    con.execute("INSERT OR IGNORE INTO views_log (listing_id, ts, views) VALUES (?,?,?)", (lid, now_s, row["views"]))
                continue

            lid = cur["id"]
            sets = {"last_seen": now_s, "missed": 0, "url": row["url"] or cur["url"], "featured": row["featured"]}
            for key in ("plate_type", "category", "number", "digits", "pattern", "family", "plate_key"):
                if row[key] != cur[key]:
                    sets[key] = row[key]
            if row["views"] is not None:
                sets["views"] = row["views"]
            if row["listed_at"] and not cur["listed_at"]:
                sets["listed_at"] = row["listed_at"]
            if row["bumped_at"] and row["bumped_at"] != cur["bumped_at"]:
                sets["bumped_at"] = row["bumped_at"]
            if cur["status"] != "active":
                changed += 1
                sets["status"] = "active"
                sets["gone_at"] = None
                others = con.execute(
                    "SELECT COUNT(*) FROM listings WHERE plate_key = ? AND status = 'active' AND id != ?", (row["plate_key"], lid)
                ).fetchone()[0]
                kind = "listed" if others else "back"  # "back" only when the plate itself had gone
                con.execute(
                    "INSERT INTO events (ts, site, listing_id, plate_key, kind, new_value) VALUES (?,?,?,?,?,?)",
                    (now_s, site, lid, row["plate_key"], kind, row["price"]),
                )
                if kind == "back":
                    out["back"].append(_brief(row, lid, site, cur["fresh_at"]))
            if row["price"] != cur["price"] and (row["price"] is not None or cur["price"] is not None):
                changed += 1
                sets["price"] = row["price"]
                sets["call_for_price"] = row["call_for_price"]
                sets["price_changes"] = cur["price_changes"] + 1
                sets["last_price_change"] = now_s
                con.execute(
                    "INSERT INTO events (ts, site, listing_id, plate_key, kind, old_value, new_value) VALUES (?,?,?,?, 'price', ?, ?)",
                    (now_s, site, lid, row["plate_key"], cur["price"], row["price"]),
                )
                brief = _brief(row, lid, site, cur["fresh_at"])
                brief["old_price"] = cur["price"]
                out["price"].append(brief)
            cols = ", ".join(f"{k} = ?" for k in sets)
            con.execute(f"UPDATE listings SET {cols} WHERE id = ?", (*sets.values(), lid))
            if row["views"] is not None:
                last = con.execute(
                    "SELECT ts, views FROM views_log WHERE listing_id = ? ORDER BY ts DESC LIMIT 1", (lid,)
                ).fetchone()
                due = last is None or (now - parse_iso(last["ts"])) >= VIEWS_LOG_EVERY
                if due and (last is None or last["views"] != row["views"]):
                    con.execute("INSERT OR IGNORE INTO views_log (listing_id, ts, views) VALUES (?,?,?)", (lid, now_s, row["views"]))
    _note_changes(changed)  # after the commit, so a save that follows sees them
    return out


def _brief(row: dict, lid: int, site: str, fresh: str | None) -> dict:
    return {
        "id": lid,
        "site": site,
        "plate_key": row["plate_key"],
        "plate_type": row["plate_type"],
        "category": row["category"],
        "number": row["number"],
        "price": row["price"],
        "views": row["views"],
        "fresh_at": fresh,
        "url": row["url"],
    }


def _take_down(con: sqlite3.Connection, r, site: str, missed: int, now_s: str) -> dict | None:
    """Mark one listing gone. Returns the plate when this was its last listing anywhere (the plate is gone)."""
    con.execute("UPDATE listings SET missed = ?, status = 'gone', gone_at = ? WHERE id = ?", (missed, now_s, r["id"]))
    still = con.execute("SELECT COUNT(*) FROM listings WHERE plate_key = ? AND status = 'active'", (r["plate_key"],)).fetchone()[0]
    kind = "delisted" if still else "gone"
    con.execute(
        "INSERT INTO events (ts, site, listing_id, plate_key, kind, old_value) VALUES (?,?,?,?,?,?)",
        (now_s, site, r["id"], r["plate_key"], kind, r["price"]),
    )
    if still:
        return None
    return {k: r[k] for k in ("id", "plate_key", "plate_type", "category", "number", "price", "url")} | {"site": site}


def mark_unseen(site: str, seen_ids: set[str], *, plate_types: tuple[str, ...] | None = None) -> list[dict]:
    """After a complete sweep: listings we did not see get a strike; two strikes and they are gone.
    Returns the plates that are now gone everywhere (a re-posted plate is still for sale)."""
    now_s = iso(now_utc())
    gone: list[dict] = []
    where = "site = ? AND status = 'active'"
    args: list = [site]
    if plate_types:
        where += f" AND plate_type IN ({','.join('?' * len(plate_types))})"
        args.extend(plate_types)
    taken = 0
    with tx() as con:
        active = con.execute(f"SELECT id, site_id, plate_key, plate_type, category, number, price, missed, url FROM listings WHERE {where}", args).fetchall()
        for r in active:
            if r["site_id"] in seen_ids:
                continue
            missed = r["missed"] + 1
            if missed >= GONE_AFTER_MISSES:
                taken += 1
                plate = _take_down(con, r, site, missed, now_s)
                if plate:
                    gone.append(plate)
            else:
                con.execute("UPDATE listings SET missed = ? WHERE id = ?", (missed, r["id"]))
    _note_changes(taken)
    return gone


def mark_missing_one(site: str, site_id: str) -> dict | None:
    """One listing confirmed missing (e.g. its own page is empty). Two confirmations -> gone.
    Returns the plate only when it is now gone everywhere."""
    now_s = iso(now_utc())
    with tx() as con:
        r = con.execute("SELECT * FROM listings WHERE site = ? AND site_id = ? AND status = 'active'", (site, site_id)).fetchone()
        if r is None:
            return None
        missed = r["missed"] + 1
        if missed < GONE_AFTER_MISSES:
            con.execute("UPDATE listings SET missed = ? WHERE id = ?", (missed, r["id"]))
            return None
        plate = _take_down(con, r, site, missed, now_s)
    _note_changes(1)
    return plate


def add_reject(site: str, site_id: str, url: str, reason: str, detail: str = "") -> bool:
    """Returns True the first time this listing is kept out for this reason."""
    now_s = iso(now_utc())
    with tx() as con:
        cur = con.execute(
            "SELECT id FROM rejects WHERE site = ? AND site_id = ? AND reason = ?", (site, str(site_id), reason)
        ).fetchone()
        if cur:
            con.execute("UPDATE rejects SET last_ts = ?, times = times + 1, url = ?, detail = ? WHERE id = ?", (now_s, url, detail, cur["id"]))
            return False
        con.execute(
            "INSERT INTO rejects (site, site_id, url, reason, detail, first_ts, last_ts) VALUES (?,?,?,?,?,?,?)",
            (site, str(site_id), url, reason, detail, now_s, now_s),
        )
        return True


# ---------- passing a site on (relay.py) ----------

_SHARED = (
    "site_id", "url", "plate_type", "category", "number", "digits", "pattern", "family", "plate_key", "price", "call_for_price",
    "first_price", "views", "listed_at", "bumped_at", "fresh_at", "featured", "baseline", "first_seen", "last_seen", "status",
    "gone_at", "missed", "price_changes", "last_price_change",
)
_SHARED_RUN = ("mode", "started", "finished", "pages", "seen", "new", "changed", "rejected", "errors", "status")


def share_out(site: str, since: str, newest: int = 120) -> dict:
    """What happened on a site since then: the events, the listings they are about, and the ones just looked at."""
    cols = ", ".join(_SHARED)
    rows = {r["site_id"]: r for r in _rows(
        f"SELECT {cols} FROM listings WHERE site = ? AND id IN (SELECT listing_id FROM events WHERE site = ? AND ts >= ?)", (site, site, since))}
    for r in _rows(f"SELECT {cols} FROM listings WHERE site = ? AND status = 'active' ORDER BY last_seen DESC LIMIT ?", (site, newest)):
        rows.setdefault(r["site_id"], r)
    events = _rows(
        """SELECT l.site_id, e.ts, e.plate_key, e.kind, e.old_value, e.new_value FROM events e JOIN listings l ON l.id = e.listing_id
           WHERE e.site = ? AND e.ts >= ? ORDER BY e.id""", (site, since))
    runs = _rows(f"SELECT {', '.join(_SHARED_RUN)} FROM runs WHERE site = ? AND started >= ? AND status = 'ok' ORDER BY id", (site, since))
    return {"rows": list(rows.values()), "events": events, "runs": runs}


def share_in(site: str, data: dict) -> list[dict]:
    """Save what another computer passed on, exactly as it saw it. Returns the news (new / price / back / gone) we
    did not have yet. The same data twice changes nothing."""
    news: list[dict] = []
    changed = 0
    with tx() as con:
        ids: dict[str, tuple[int, dict]] = {}
        for row in data.get("rows") or []:
            vals = [row.get(k) for k in _SHARED]
            lid = con.execute(
                f"""INSERT INTO listings (site, {', '.join(_SHARED)}) VALUES (?{',?' * len(_SHARED)})
                    ON CONFLICT (site, site_id) DO UPDATE SET {', '.join(f'{k} = excluded.{k}' for k in _SHARED if k != 'site_id')}
                    RETURNING id""", (site, *vals)).fetchone()[0]
            ids[str(row["site_id"])] = (lid, row)
            if row.get("views") is not None:
                last = con.execute("SELECT MAX(ts) FROM views_log WHERE listing_id = ?", (lid,)).fetchone()[0]
                if last is None or parse_iso(row["last_seen"]) - parse_iso(last) >= VIEWS_LOG_EVERY:
                    con.execute("INSERT OR IGNORE INTO views_log (listing_id, ts, views) VALUES (?,?,?)", (lid, row["last_seen"], row["views"]))
        for e in data.get("events") or []:
            lid, row = ids.get(str(e["site_id"]), (None, None))
            if lid is None or con.execute("SELECT 1 FROM events WHERE listing_id = ? AND ts = ? AND kind = ?", (lid, e["ts"], e["kind"])).fetchone():
                continue
            con.execute(
                "INSERT INTO events (ts, site, listing_id, plate_key, kind, old_value, new_value) VALUES (?,?,?,?,?,?,?)",
                (e["ts"], site, lid, e["plate_key"], e["kind"], e["old_value"], e["new_value"]))
            changed += 1
            if e["kind"] in MARKET_KINDS:
                item = _brief(row, lid, site, row["fresh_at"]) | {"kind": e["kind"]}
                if e["kind"] == "price":
                    item["old_price"] = e["old_value"]
                news.append(item)
        for r in data.get("runs") or []:
            if not con.execute("SELECT 1 FROM runs WHERE site = ? AND mode = ? AND started = ?", (site, r["mode"], r["started"])).fetchone():
                con.execute(
                    f"INSERT INTO runs (site, {', '.join(_SHARED_RUN)}) VALUES (?{',?' * len(_SHARED_RUN)})", (site, *[r.get(k) for k in _SHARED_RUN]))
    _note_changes(changed)
    return news


# ---------- runs ----------

def run_start(site: str, mode: str) -> int:
    with tx() as con:
        return con.execute("INSERT INTO runs (site, mode, started) VALUES (?,?,?)", (site, mode, iso(now_utc()))).lastrowid


def run_finish(run_id: int, *, status: str, pages: int, seen: int, new: int, changed: int, rejected: int, errors: int, note: str = "") -> None:
    with tx() as con:
        con.execute(
            """UPDATE runs SET finished = ?, status = ?, pages = ?, seen = ?, new = ?, changed = ?, rejected = ?, errors = ?, note = ?
               WHERE id = ?""",
            (iso(now_utc()), status, pages, seen, new, changed, rejected, errors, note[:500], run_id),
        )


def close_stale_runs() -> None:
    with tx() as con:
        con.execute("UPDATE runs SET status = 'stopped', finished = started WHERE status = 'running'")


def last_run(site: str, mode: str | None = None) -> dict | None:
    if mode:
        return _one("SELECT * FROM runs WHERE site = ? AND mode = ? ORDER BY id DESC LIMIT 1", (site, mode))
    return _one("SELECT * FROM runs WHERE site = ? ORDER BY id DESC LIMIT 1", (site,))


def last_good_run(site: str, mode: str) -> dict | None:
    return _one("SELECT * FROM runs WHERE site = ? AND mode = ? AND status = 'ok' ORDER BY id DESC LIMIT 1", (site, mode))


def activity(site: str, hours: int = 6, buckets: int = 24) -> list[int]:
    """Listings read per time bucket, for the little activity bars on each agent card."""
    now = now_utc()
    start = now - timedelta(hours=hours)
    size = (hours * 3600) / buckets
    out = [0] * buckets
    for r in conn().execute("SELECT started, seen FROM runs WHERE site = ? AND started >= ?", (site, iso(start))):
        t = parse_iso(r["started"])
        if not t:
            continue
        i = int((t - start).total_seconds() // size)
        if 0 <= i < buckets:
            out[i] += int(r["seen"] or 0)
    return out


# ---------- desk estimates ----------

def desk_get(plate_keys: list[str]) -> dict[str, dict]:
    if not plate_keys:
        return {}
    out: dict[str, dict] = {}
    for i in range(0, len(plate_keys), 500):
        chunk = plate_keys[i : i + 500]
        q = f"SELECT * FROM desk_estimates WHERE plate_key IN ({','.join('?' * len(chunk))})"
        for r in conn().execute(q, chunk):
            out[r["plate_key"]] = dict(r)
    return out


def desk_set(plate_key: str, *, low=None, mid=None, high=None, error: str | None = None) -> None:
    with tx() as con:
        con.execute(
            """INSERT INTO desk_estimates (plate_key, low, mid, high, fetched_at, error) VALUES (?,?,?,?,?,?)
               ON CONFLICT(plate_key) DO UPDATE SET low=excluded.low, mid=excluded.mid, high=excluded.high,
               fetched_at=excluded.fetched_at, error=excluded.error""",
            (plate_key, low, mid, high, iso(now_utc()), error),
        )


def desk_todo(limit: int = 20, stale_days: int = 7) -> list[dict]:
    cutoff = iso(now_utc() - timedelta(days=stale_days))
    return _rows(
        """SELECT l.plate_key, l.plate_type, l.category, l.number, MAX(COALESCE(l.fresh_at, l.first_seen)) AS recent
           FROM listings l LEFT JOIN desk_estimates d ON d.plate_key = l.plate_key
           WHERE l.status = 'active' AND (d.plate_key IS NULL OR d.fetched_at < ?)
           GROUP BY l.plate_key ORDER BY recent DESC LIMIT ?""",
        (cutoff, limit),
    )


def desk_coverage() -> dict:
    total = _scalar("SELECT COUNT(DISTINCT plate_key) FROM listings WHERE status = 'active'") or 0
    done = _scalar(
        """SELECT COUNT(DISTINCT l.plate_key) FROM listings l JOIN desk_estimates d ON d.plate_key = l.plate_key
           WHERE l.status = 'active' AND d.mid IS NOT NULL"""
    ) or 0
    return {"plates": total, "estimated": done}


# ---------- reading: summary ----------

def summary() -> dict:
    now = now_utc()
    hour = iso(now - timedelta(hours=1))
    day = iso(now - timedelta(hours=24))
    plates = _scalar("SELECT COUNT(DISTINCT plate_key) FROM listings WHERE status = 'active'") or 0
    listings = _scalar("SELECT COUNT(*) FROM listings WHERE status = 'active'") or 0
    new_hour = _scalar("SELECT COUNT(DISTINCT plate_key) FROM listings WHERE status = 'active' AND fresh_at >= ?", (hour,)) or 0
    new_day = _scalar("SELECT COUNT(DISTINCT plate_key) FROM listings WHERE status = 'active' AND fresh_at >= ?", (day,)) or 0
    # count plates (not listings), the same way the Sheet does, so a tile and the view it opens agree
    price_day = _scalar("SELECT COUNT(DISTINCT plate_key) FROM events WHERE kind = 'price' AND ts >= ?", (day,)) or 0
    gone_day = _scalar(
        """SELECT COUNT(*) FROM (SELECT plate_key FROM listings GROUP BY plate_key
           HAVING SUM(status = 'active') = 0 AND MAX(gone_at) >= ?)""",
        (day,),
    ) or 0
    kept_day = _scalar("SELECT COUNT(*) FROM rejects WHERE last_ts >= ?", (day,)) or 0
    kept_all = _scalar("SELECT COUNT(*) FROM rejects WHERE last_ts >= ?", (iso(now - timedelta(days=REJECTS_KEEP_DAYS)),)) or 0
    seen_today = _scalar("SELECT COUNT(DISTINCT plate_key) FROM listings WHERE last_seen >= ?", (day,)) or 0
    by_site = {
        r["site"]: {"active": r["n"], "today": r["today"]}
        for r in conn().execute(
            """SELECT site, SUM(status = 'active') AS n, SUM(last_seen >= ?) AS today FROM listings GROUP BY site""",
            (day,),
        )
    }
    by_type = {r["plate_type"]: r["n"] for r in conn().execute(
        "SELECT plate_type, COUNT(DISTINCT plate_key) AS n FROM listings WHERE status = 'active' GROUP BY plate_type"
    )}
    return {
        "plates": plates,
        "listings": listings,
        "seen_today": seen_today,
        "new_hour": new_hour,
        "new_today": new_day,
        "price_changes_today": price_day,
        "gone_today": gone_day,
        "kept_out_today": kept_day,
        "kept_out_total": kept_all,
        "by_site": by_site,
        "by_type": by_type,
        "baseline": {s: baseline_done(s) for s in SITE_LABELS},
        "at": iso(now),
    }


# ---------- reading: plates (one row per plate across sites) ----------

SORTS = {
    # listings with a real "listed" time first (newest first); re-posted or undated ones after
    "newest": "MAX(l.fresh_at) IS NULL, MAX(l.fresh_at) DESC, MAX(l.bumped_at) DESC, MIN(l.first_seen) DESC",
    "price_desc": "MIN(l.price) IS NULL, MIN(l.price) DESC",
    "price_asc": "MIN(l.price) IS NULL, MIN(l.price) ASC",
    "views": "SUM(l.views) IS NULL, SUM(l.views) DESC",
    "longest": "MIN(l.listed_at) IS NULL, MIN(l.listed_at) ASC",
    "category": "CAST(l.category AS INTEGER), l.number",
    "changed": "MAX(l.last_price_change) IS NULL, MAX(l.last_price_change) DESC",
    "gone": "MAX(l.gone_at) IS NULL, MAX(l.gone_at) DESC",
    "gap": "gap IS NULL, gap DESC",
}


def _plate_filters(f: dict) -> tuple[str, list, str, list]:
    where = []
    args: list = []
    having = []
    hargs: list = []
    # "days" narrows new / price changed / gone to the last N days (the Live tiles use 1 = today)
    try:
        days = int(f.get("days") or 0)
    except (TypeError, ValueError):
        days = 0
    since = iso(now_utc() - timedelta(days=days)) if days > 0 else None
    status = f.get("status") or "active"
    if status == "active":
        where.append("l.status = 'active'")
    elif status == "gone":
        having.append("SUM(l.status = 'active') = 0")
        if since:
            having.append("MAX(l.gone_at) >= ?")
            hargs.append(since)
    if f.get("type") in ("private", "classic", "motorcycle"):
        where.append("l.plate_type = ?")
        args.append(f["type"])
    if f.get("category"):
        cats = [c for c in str(f["category"]).split(",") if c]
        if cats:
            where.append(f"l.category IN ({','.join('?' * len(cats))})")
            args.extend(cats)
    if f.get("site"):
        where.append("l.plate_key IN (SELECT plate_key FROM listings WHERE site = ?)")
        args.append(f["site"])
    if f.get("digits"):
        try:
            where.append("l.digits = ?")
            args.append(int(f["digits"]))
        except (TypeError, ValueError):
            pass
    if f.get("family"):
        where.append("l.family = ?")
        args.append(f["family"])
    if f.get("q"):
        q = "".join(ch for ch in str(f["q"]) if ch.isdigit())
        if q:
            where.append("l.number LIKE ?")
            args.append(f"%{q}%")
    if f.get("min_price"):
        having.append("MIN(l.price) >= ?")
        hargs.append(int(f["min_price"]))
    if f.get("max_price"):
        having.append("MIN(l.price) <= ?")
        hargs.append(int(f["max_price"]))
    if f.get("new"):
        having.append("MAX(l.fresh_at) >= ?")
        hargs.append(since or iso(now_utc() - timedelta(hours=24)))
    if f.get("moved"):
        having.append("SUM(l.price_changes) > 0")
        if since:
            having.append("MAX(l.last_price_change) >= ?")
            hargs.append(since)
    w = ("WHERE " + " AND ".join(where)) if where else ""
    h = ("HAVING " + " AND ".join(having)) if having else ""
    return w, args, h, hargs


def plates(f: dict, *, with_desk: bool = False, limit: int = 60, offset: int = 0) -> dict:
    w, args, h, hargs = _plate_filters(f)
    sort = SORTS.get(f.get("sort") or "newest", SORTS["newest"])
    if sort == SORTS["gap"] and not with_desk:
        sort = SORTS["newest"]
    gap_sql = "CAST(MIN(l.price) AS REAL) / NULLIF(d.mid, 0)" if with_desk else "NULL"
    join = "LEFT JOIN desk_estimates d ON d.plate_key = l.plate_key" if with_desk else ""
    desk_cols = ", d.low AS desk_low, d.mid AS desk_mid, d.high AS desk_high" if with_desk else ""
    base = f"""
        SELECT l.plate_key, l.plate_type, l.category, l.number, l.digits, l.pattern, l.family,
               MIN(l.price) AS price, MAX(l.price) AS price_max, MAX(l.call_for_price) AS call_for_price,
               COUNT(*) AS listings, GROUP_CONCAT(DISTINCT l.site) AS sites,
               SUM(l.views) AS views, MIN(l.first_seen) AS first_seen, MAX(l.last_seen) AS last_seen,
               MIN(l.listed_at) AS listed_at, MAX(l.fresh_at) AS fresh_at, MAX(l.featured) AS featured,
               SUM(l.price_changes) AS price_changes, SUM(l.status = 'active') AS active,
               MIN(l.first_price) AS first_price, MAX(l.gone_at) AS gone_at, MAX(l.last_price_change) AS last_change,
               {gap_sql} AS gap {desk_cols}
        FROM listings l {join} {w}
        GROUP BY l.plate_key {h}"""
    total = _scalar(f"SELECT COUNT(*) FROM ({base})", (*args, *hargs)) or 0
    rows = _rows(f"{base} ORDER BY {sort} LIMIT ? OFFSET ?", (*args, *hargs, int(limit), int(offset)))
    now = now_utc()
    for r in rows:
        r["sites"] = sorted((r["sites"] or "").split(",")) if r["sites"] else []
        r["is_new"] = bool(r["fresh_at"] and parse_iso(r["fresh_at"]) and now - parse_iso(r["fresh_at"]) <= timedelta(hours=24))
        start = parse_iso(r["listed_at"]) or parse_iso(r["first_seen"])
        r["days_listed"] = max(0, (now - start).days) if start else None
        r["listed_known"] = bool(r["listed_at"])
        r["gone"] = (r["active"] or 0) == 0
    return {"total": total, "rows": rows, "offset": offset, "limit": limit}


def plate_detail(plate_key: str, *, with_desk: bool = False) -> dict | None:
    listings = _rows("SELECT * FROM listings WHERE plate_key = ? ORDER BY status = 'active' DESC, price ASC", (plate_key,))
    if not listings:
        return None
    ids = [l["id"] for l in listings]
    marks = ",".join("?" * len(ids))
    events = _rows(f"SELECT * FROM events WHERE listing_id IN ({marks}) ORDER BY ts ASC, id ASC", ids)
    views = _rows(f"SELECT * FROM views_log WHERE listing_id IN ({marks}) ORDER BY ts ASC, listing_id ASC", ids)
    first = listings[0]
    now = now_utc()
    for l in listings:
        start = parse_iso(l["listed_at"]) or parse_iso(l["first_seen"])
        l["days_listed"] = max(0, (now - start).days) if start else None
        l["site_label"] = SITE_LABELS.get(l["site"], l["site"])
    out = {
        "plate_key": plate_key,
        "plate_type": first["plate_type"],
        "category": first["category"],
        "number": first["number"],
        "digits": first["digits"],
        "pattern": first["pattern"],
        "family": first["family"],
        "listings": listings,
        "events": events,
        "views": views,
        "desk": None,
    }
    if with_desk:
        out["desk"] = desk_get([plate_key]).get(plate_key)
    return out


# ---------- reading: feed, market, rejects ----------

def feed(limit: int = 40, kinds: tuple[str, ...] = MARKET_KINDS) -> list[dict]:
    """Market news, newest first, one item per plate."""
    marks = ",".join("?" * len(kinds))
    rows = _rows(
        f"""SELECT e.id, e.ts, e.site, e.kind, e.old_value, e.new_value, e.plate_key,
                   l.plate_type, l.category, l.number, l.price, l.url, l.views
            FROM events e JOIN listings l ON l.id = e.listing_id
            WHERE e.kind IN ({marks}) ORDER BY e.id DESC LIMIT ?""",
        (*kinds, limit * 3),
    )
    out, seen = [], set()
    for r in rows:
        if r["plate_key"] not in seen:
            seen.add(r["plate_key"])
            out.append(r)
    return out[:limit]


def just_in(limit: int = 12) -> list[dict]:
    """Newest listings by when they appeared (site date when known, else when we first saw them)."""
    # "fresh_at" is only set from a real listing time (or when PlateWatch saw a listing appear),
    # never from a re-post, so a seller bumping an old listing does not make it "just in"
    rows = _rows(
        """SELECT l.id, l.site, l.plate_key, l.plate_type, l.category, l.number, l.price, l.call_for_price,
                  l.views, l.url, l.fresh_at, l.first_seen, l.featured
           FROM listings l WHERE l.status = 'active' AND l.fresh_at IS NOT NULL
           ORDER BY l.fresh_at DESC, l.id DESC LIMIT ?""",
        (limit * 3,),
    )
    # one card per plate (the same plate can be listed on several websites)
    out, keys = [], set()
    for r in rows:
        if r["plate_key"] in keys:
            continue
        keys.add(r["plate_key"])
        out.append(r)
    if len(out) < limit:
        more = _rows(
            """SELECT l.id, l.site, l.plate_key, l.plate_type, l.category, l.number, l.price, l.call_for_price,
                      l.views, l.url, NULL AS fresh_at, l.first_seen, l.featured
               FROM listings l WHERE l.status = 'active' ORDER BY l.first_seen DESC, l.id DESC LIMIT ?""",
            (limit * 3,),
        )
        for r in more:
            if r["plate_key"] not in keys:
                keys.add(r["plate_key"])
                out.append(r)
    return out[:limit]


def _median(values: list[int]) -> int | None:
    vals = [v for v in values if v is not None]
    return int(statistics.median(vals)) if vals else None


def category_summary() -> list[dict]:
    """Plates for sale per category: count, median / lowest / highest asking, median days listed."""
    now = now_utc()
    active = _rows(
        """SELECT plate_key, plate_type, category, MIN(price) AS price, MIN(listed_at) AS since
           FROM listings WHERE status = 'active' GROUP BY plate_key"""
    )  # "since" only when a website says when the plate was listed
    cats: dict[str, dict] = {}
    for r in active:
        c = cats.setdefault(r["category"], {"category": r["category"], "plate_type": r["plate_type"], "count": 0, "prices": [], "days": []})
        c["count"] += 1
        if r["price"]:
            c["prices"].append(r["price"])
        since = parse_iso(r["since"])
        if since:
            c["days"].append((now - since).days)
    out = [
        {
            "category": c["category"],
            "plate_type": c["plate_type"],
            "count": c["count"],
            "median": _median(c["prices"]),
            "low": min(c["prices"]) if c["prices"] else None,
            "high": max(c["prices"]) if c["prices"] else None,
            "median_days": _median(c["days"]),
        }
        for c in cats.values()
    ]
    out.sort(key=lambda item: (0, int(item["category"])) if item["category"].isdigit() else (1, 0 if item["category"] == "classic" else 1))
    return out


def most_watched(limit: int = 8) -> list[dict]:
    """Listings with the most views (xplate), plus how many views they gained in about the last day."""
    rows = _rows(
        """SELECT l.id, l.plate_key, l.plate_type, l.category, l.number, l.price, l.call_for_price, l.views, l.site, l.url
           FROM listings l WHERE l.status = 'active' AND l.views IS NOT NULL ORDER BY l.views DESC LIMIT ?""",
        (limit,),
    )
    now = now_utc()
    window_start = iso(now - timedelta(hours=26))
    newest_allowed = iso(now - timedelta(hours=3))
    for r in rows:
        first = conn().execute(
            "SELECT ts, views FROM views_log WHERE listing_id = ? AND ts >= ? AND ts <= ? ORDER BY ts ASC LIMIT 1",
            (r["id"], window_start, newest_allowed),
        ).fetchone()
        r["gained_today"] = max(0, r["views"] - first["views"]) if first else None
    return rows


def clear_rejects(site: str, site_ids: list[str]) -> None:
    """A listing that now passes the checks is no longer kept out (e.g. the seller added the category)."""
    if not site_ids:
        return
    with tx() as con:
        for i in range(0, len(site_ids), 500):
            chunk = site_ids[i : i + 500]
            con.execute(f"DELETE FROM rejects WHERE site = ? AND site_id IN ({','.join('?' * len(chunk))})", (site, *chunk))


_DETAIL_FIELDS = {k: re.compile(rf"\b{k}=(?:'([^']*)'|\"([^\"]*)\"|(\d+))") for k in ("city", "code", "number", "price")}


def _reject_fields(detail: str | None) -> dict:
    """What the site showed for a kept-out listing. Detail is JSON; older rows used key='value' text."""
    text = detail or ""
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if isinstance(data, dict):
        out = {k: data.get(k) for k in _DETAIL_FIELDS}
    else:
        out = {}
        for k, rx in _DETAIL_FIELDS.items():
            m = rx.search(text)
            out[k] = next((g for g in m.groups() if g is not None), None) if m else None
    try:
        out["price"] = int(out["price"]) if out["price"] is not None else None
    except (TypeError, ValueError):
        out["price"] = None
    for k in ("city", "code", "number"):
        out[k] = str(out[k]).strip() if out[k] is not None else None
    return out


def rejects(limit: int = 200, reason: str | None = None) -> list[dict]:
    """Listings kept out recently (seen within the last week), newest first."""
    since = iso(now_utc() - timedelta(days=REJECTS_KEEP_DAYS))
    if reason:
        rows = _rows("SELECT * FROM rejects WHERE last_ts >= ? AND reason = ? ORDER BY last_ts DESC LIMIT ?", (since, reason, limit))
    else:
        rows = _rows("SELECT * FROM rejects WHERE last_ts >= ? ORDER BY last_ts DESC LIMIT ?", (since, limit))
    for r in rows:
        r["reason_label"] = REASONS.get(r["reason"], r["reason"])
        r["site_label"] = SITE_LABELS.get(r["site"], r["site"])
        r.update(_reject_fields(r.get("detail")))
    return rows


def rejects_by_reason() -> list[dict]:
    """How many listings each check kept out in the last week, biggest first."""
    since = iso(now_utc() - timedelta(days=REJECTS_KEEP_DAYS))
    rows = _rows("SELECT reason, COUNT(*) AS count FROM rejects WHERE last_ts >= ? GROUP BY reason ORDER BY count DESC", (since,))
    for r in rows:
        r["label"] = REASONS.get(r["reason"], r["reason"])
    return rows


def site_listings(site: str) -> list[dict]:
    return _rows("SELECT * FROM listings WHERE site = ? ORDER BY status = 'active' DESC, COALESCE(fresh_at, first_seen) DESC", (site,))


def all_events(limit: int = 5000, kinds: tuple[str, ...] = MARKET_KINDS) -> list[dict]:
    """Market changes for the Excel "Changes" tab (re-posts and removed duplicates left out)."""
    marks = ",".join("?" * len(kinds))
    return _rows(
        f"""SELECT e.*, l.plate_type, l.category, l.number, l.url FROM events e JOIN listings l ON l.id = e.listing_id
            WHERE e.kind IN ({marks}) ORDER BY e.id DESC LIMIT ?""",
        (*kinds, limit),
    )


def active_ids(site: str) -> list[dict]:
    return _rows("SELECT id, site_id, url, last_seen, missed FROM listings WHERE site = ? AND status = 'active'", (site,))
