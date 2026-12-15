"""Marketplace: plates listed for sale on public websites, read from PlateWatch.

PlateWatch is a separate app on the same computer. Its agents read the listing websites and keep their own
database; the desk never fetches a website itself. It asks PlateWatch's local API (PLATEWATCH_URL, by default
http://127.0.0.1:8790), and when PlateWatch is not running every answer here says so instead of failing.

Everyone sees "Marketplace". Which website a listing came from, and the link to it, go to admins only, and they
are taken out here, on the server, so they never reach a non-admin's browser.

Asking prices are what sellers ask, never sale prices.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, AsyncIterator, Awaitable, Callable

TIMEOUT = 4.0
MIN_ASK = 1_000  # PlateWatch keeps asks from AED 100; under 1,000 is a typo or a deposit, never a plate's price
SITE_LABELS = {
    "licenseplate": "licenseplate.ae",
    "xplate": "xplate.com",
    "buyanycar": "buyanycar.com",
    "autotraders": "autotraders.ae",
    "luxuryplates": "luxuryplates.ae",
}
MARKET_EVENTS = ("new", "price", "back", "gone")
VIEWS = ("forsale", "new", "changes", "gone")
SORTS = ("newest", "price_desc", "price_asc", "views", "longest")
FAMILIES = ("repdigit", "round", "year", "palindrome", "paired", "alternating", "sequence", "run", "other")
_SOURCE_KEYS = frozenset({"site", "sites", "url", "site_label", "site_id", "home", "id"})

# Local only: never through a proxy, even when the machine has one set.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class MarketDown(Exception):
    """PlateWatch is not running, or did not answer."""


def base_url() -> str:
    return (os.environ.get("PLATEWATCH_URL") or "http://127.0.0.1:8790").rstrip("/")


def _get(path: str, params: dict[str, Any] | None = None, timeout: float = TIMEOUT) -> Any:
    clean: dict[str, Any] = {}
    for k, v in (params or {}).items():
        if v is None or v == "" or v is False:
            continue
        clean[k] = "1" if v is True else v
    url = base_url() + path + ("?" + urllib.parse.urlencode(clean) if clean else "")
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "PlatesDesk/1"})
    try:
        with _OPENER.open(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise MarketDown(f"PlateWatch answered {exc.code}") from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise MarketDown(str(exc)) from exc


# ------------------------------------------------------------------------------------------------ one row


def family_of(number: str) -> str:
    """The pattern family PlateWatch files a number under (the same order of priority as the desk)."""
    s = "".join(ch for ch in str(number or "") if ch.isdigit())
    n = len(s)
    if not s:
        return "other"
    if n >= 2 and len(set(s)) == 1:
        return "repdigit"
    if len(s) - len(s.rstrip("0")) >= 3:
        return "round"
    if n == 4 and 1950 <= int(s) <= 2030:
        return "year"
    if n >= 3 and s == s[::-1]:
        return "palindrome"
    if n == 4 and s[0] == s[1] and s[2] == s[3] and s[0] != s[2]:
        return "paired"
    if n == 4 and s[0] == s[2] and s[1] == s[3] and s[0] != s[1]:
        return "alternating"
    steps = {ord(s[i + 1]) - ord(s[i]) for i in range(n - 1)}
    if n >= 3 and steps in ({1}, {-1}):
        return "sequence"
    best = run = 1
    for i in range(1, n):
        run = run + 1 if s[i] == s[i - 1] else 1
        best = max(best, run)
    return "run" if best >= 3 else "other"


def _category_id(category: Any) -> int | None:
    s = str(category or "")
    return int(s) if s.isdigit() else None


def _sources(sites: list[str]) -> list[dict[str, str]]:
    return [{"site": s, "label": SITE_LABELS.get(s, s)} for s in sites if s]


def _clean(row: dict[str, Any], admin: bool) -> dict[str, Any]:
    """A row for the page. The website and its link only for an admin."""
    out = {k: v for k, v in row.items() if k not in _SOURCE_KEYS}
    out["category_id"] = _category_id(row.get("category"))
    if admin:
        sites = row.get("sites") or ([row["site"]] if row.get("site") else [])
        out["sources"] = _sources(list(sites))
        if row.get("url"):
            out["url"] = row["url"]
    return out


# ------------------------------------------------------------------------------------------------ reading


def _reading_new(agent: dict[str, Any]) -> bool:
    """Looking at the newest listings right now. A full sweep in the background (up to an hour or more) is not
    "fetching now": the checks for new listings go on during it, and the page keeps saying when it last updated."""
    return bool(agent.get("looking", agent.get("state") == "quick"))


def status(admin: bool) -> dict[str, Any]:
    """Is the marketplace feed running, and is it fetching right now."""
    try:
        agents = _get("/api/agents") or []
    except MarketDown:
        return {"up": False}
    busy = [a for a in agents if _reading_new(a)]
    stopped = [a for a in agents if a.get("blocked") or a.get("needs_fix")]
    out: dict[str, Any] = {
        "up": True,
        "fetching": bool(busy),
        "sources_total": len(agents),
        "sources_working": len([a for a in agents if a.get("enabled") and not (a.get("blocked") or a.get("needs_fix"))]),
        "attention": len(stopped),
        "next_check": min((a.get("next_quick") for a in agents if a.get("next_quick")), default=None),
    }
    if admin:
        out["sources"] = [
            {
                "site": a.get("site"),
                "label": SITE_LABELS.get(a.get("site") or "", a.get("label") or a.get("site")),
                "home": a.get("home"),
                "state": a.get("state"),
                "action": a.get("action"),
                "last_quick": a.get("last_quick"),
                "last_sweep": a.get("last_sweep"),
                "blocked": a.get("blocked"),
                "needs_fix": a.get("needs_fix"),
            }
            for a in agents
        ]
    return out


def summary(admin: bool) -> dict[str, Any]:
    try:
        s = _get("/api/summary") or {}
    except MarketDown:
        return {"up": False}
    out = {
        "up": True,
        "for_sale": int(s.get("plates") or 0),
        "new_today": int(s.get("new_today") or 0),
        "changes_today": int(s.get("price_changes_today") or 0),
        "gone_today": int(s.get("gone_today") or 0),
        "by_type": s.get("by_type") or {},
        "at": s.get("at"),
    }
    if admin:
        out["by_source"] = [
            {"site": k, "label": SITE_LABELS.get(k, k), "for_sale": int((v or {}).get("active") or 0)}
            for k, v in (s.get("by_site") or {}).items()
        ]
    return out


def listings(params: dict[str, Any], admin: bool, limit: int = 40, offset: int = 0) -> dict[str, Any]:
    """The plates for sale (or new, re-priced, gone), one row per plate across the websites."""
    view = params.get("view") if params.get("view") in VIEWS else "forsale"
    days = params.get("days")
    q: dict[str, Any] = {
        "limit": max(1, min(int(limit), 200)),
        "offset": max(0, int(offset)),
        "type": params.get("plate_type") if params.get("plate_type") in ("private", "classic", "motorcycle") else None,
        "category": params.get("category_id") or None,
        "digits": params.get("digits") or None,
        "family": params.get("pattern") if params.get("pattern") in FAMILIES else None,
        "q": "".join(ch for ch in str(params.get("q") or "") if ch.isdigit())[:5] or None,
        "min_price": params.get("min_price") or None,
        "max_price": params.get("max_price") or None,
        "sort": params.get("sort") if params.get("sort") in SORTS else "newest",
        "status": "active",
    }
    if view == "new":
        q.update(new=True, days=days or 1)
    elif view == "changes":
        q.update(moved=True, days=days or 1, sort="changed")
    elif view == "gone":
        q.update(status="gone", days=days or 7, sort="gone")
    try:
        data = _get("/api/plates", q) or {}
    except MarketDown:
        return {"up": False, "rows": [], "total": 0}
    rows = [_clean(r, admin) for r in data.get("rows") or []]
    for r in rows:
        r.pop("gap", None)
        r.pop("desk_low", None)
        r.pop("desk_mid", None)
        r.pop("desk_high", None)
    return {"up": True, "view": view, "rows": rows, "total": int(data.get("total") or 0), "offset": q["offset"], "limit": q["limit"]}


def feed(admin: bool, limit: int = 30) -> dict[str, Any]:
    """Market news, newest first: new plates, price changes, plates back on sale, plates gone."""
    try:
        rows = _get("/api/feed", {"limit": max(1, min(int(limit), 100))}) or []
    except MarketDown:
        return {"up": False, "rows": []}
    out = []
    for r in rows:
        item = _clean(r, admin)
        item["kind"] = r.get("kind")
        if r.get("kind") == "price":
            item["old_price"], item["price"] = r.get("old_value"), r.get("new_value")
        item.pop("old_value", None)
        item.pop("new_value", None)
        out.append(item)
    return {"up": True, "rows": out}


def plate(plate_key: str, admin: bool) -> dict[str, Any] | None:
    """One plate across the websites: each listing's asking price and how long it has been up."""
    data = _get(f"/api/plates/{urllib.parse.quote(plate_key, safe=':')}")
    if not data:
        return None
    listings_out = []
    for i, l in enumerate(data.get("listings") or []):
        row = {
            "n": i + 1,
            "price": l.get("price"),
            "on_request": bool(l.get("call_for_price")) and not l.get("price"),
            "status": l.get("status"),
            "days_listed": l.get("days_listed"),
            "views": l.get("views"),
            "first_seen": l.get("first_seen"),
            "gone_at": l.get("gone_at"),
        }
        if admin:
            row["source"] = {"site": l.get("site"), "label": SITE_LABELS.get(l.get("site") or "", l.get("site"))}
            row["url"] = l.get("url")
        listings_out.append(row)
    events = []
    for e in data.get("events") or []:
        ev = {"ts": e.get("ts"), "kind": e.get("kind"), "old": e.get("old_value"), "new": e.get("new_value")}
        if admin:
            ev["source"] = SITE_LABELS.get(e.get("site") or "", e.get("site"))
        events.append(ev)
    return {
        "plate_key": data.get("plate_key"),
        "plate_type": data.get("plate_type"),
        "category_id": _category_id(data.get("category")),
        "number": data.get("number"),
        "family": data.get("family"),
        "listings": listings_out,
        "events": events,
    }


# ------------------------------------------------------------------------------------------------ one plate's own listing
# What plates like it ask is the marketplace model's job (src/market_model.py); this only says whether the plate
# itself is for sale, and at what.


def clear_cache() -> None:
    """Nothing is cached here any more (kept so callers and tests can still ask)."""


def plate_key_for(number: Any, plate_type: str = "private", category_id: Any = None) -> str | None:
    num = "".join(ch for ch in str(number or "") if ch.isdigit()).lstrip("0")
    kind = plate_type if plate_type in ("private", "classic", "motorcycle") else "private"
    if not num or len(num) > 5:
        return None
    if kind == "private":
        return f"private:{int(category_id)}:{num}" if str(category_id or "").isdigit() and int(category_id) > 0 else None
    return f"{kind}:{kind}:{num}"


def listing_for(number: Any, plate_type: str = "private", category_id: Any = None) -> dict[str, Any] | None:
    """The plate's own listing across the websites.

    None when it has never been listed. listed=True with its asks (low / high, every ask, how many listings, the
    longest time up; on_request when every listing hides the price). listed=False with its last ask once every
    listing has gone. Asks under MIN_ASK are left out. Raises MarketDown when PlateWatch does not answer."""
    key = plate_key_for(number, plate_type, category_id)
    if not key:
        return None
    detail = _get(f"/api/plates/{urllib.parse.quote(key, safe=':')}")
    if not detail:
        return None
    listed = detail.get("listings") or []
    active = [l for l in listed if l.get("status") == "active"]
    if active:
        asks = sorted(int(l["price"]) for l in active if l.get("price") and int(l["price"]) >= MIN_ASK)
        return {
            "listed": True,
            "plate_key": key,
            "asks": asks,
            "low": asks[0] if asks else None,
            "high": asks[-1] if asks else None,
            "on_request": not asks,
            "listings": len(active),
            "days_listed": max((l.get("days_listed") or 0) for l in active),
        }
    if listed:
        last = max(listed, key=lambda l: str(l.get("gone_at") or ""))
        price = last.get("price")
        return {"listed": False, "plate_key": key, "last_ask": int(price) if price and int(price) >= MIN_ASK else None, "gone_at": last.get("gone_at")}
    return None


# ------------------------------------------------------------------------------------------------ live


def _sse(kind: str, data: dict[str, Any]) -> str:
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def relay_event(kind: str, raw: str, admin: bool) -> str | None:
    """One PlateWatch event as the desk passes it on, or None when the page has no use for it."""
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        return None
    if kind in MARKET_EVENTS and isinstance(data, dict):
        item = _clean(data, admin)
        item["kind"] = kind
        return _sse(kind, item)
    if kind == "agent" and isinstance(data, dict):
        out: dict[str, Any] = {"busy": _reading_new(data), "state": data.get("state")}
        if admin:
            out["source"] = {"site": data.get("site"), "label": SITE_LABELS.get(data.get("site") or "", data.get("site"))}
            out["action"] = data.get("action")
        return _sse("activity", out)
    return None


async def relay(admin: bool, gone: Callable[[], Awaitable[bool]]) -> AsyncIterator[str]:
    """PlateWatch's live stream, passed on: market events and fetching activity, sources for admins only.
    Ends with a "down" event when PlateWatch stops answering; the page's EventSource then retries."""
    import httpx

    url = base_url() + "/api/stream"
    timeout = httpx.Timeout(connect=3.0, read=45.0, write=5.0, pool=5.0)  # PlateWatch pings every 15 s
    try:
        async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
            async with client.stream("GET", url, headers={"Accept": "text/event-stream"}) as resp:
                if resp.status_code != 200:
                    yield _sse("down", {})
                    return
                yield _sse("up", {})
                kind, lines = None, []
                async for line in resp.aiter_lines():
                    if await gone():
                        return
                    if line.startswith(":"):
                        yield ": ping\n\n"
                        continue
                    if not line:
                        if kind:
                            out = relay_event(kind, "\n".join(lines), admin)
                            if out:
                                yield out
                        kind, lines = None, []
                        continue
                    if line.startswith("event:"):
                        kind = line[6:].strip()
                    elif line.startswith("data:"):
                        lines.append(line[5:].lstrip())
    except (httpx.HTTPError, OSError):
        pass
    yield _sse("down", {})
