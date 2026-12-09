"""buyanycar.com: Abu Dhabi plates.

The page only shows its newest 24 listings without JavaScript, and the plate list is not in its sitemap.
So: quick looks read the newest 24 (with clean data: category, digits, price, listed and re-posted dates),
and the sweep re-checks every known listing on its own page. A listing whose page comes back empty
twice in a row is marked gone.
"""

from __future__ import annotations

import json
import re

from .. import db
from ..models import RawListing
from ..plates import parse_iso
from .base import Agent, NeedsFix, RunContext

BASE = "https://www.buyanycar.com"
LIST = BASE + "/plates/browse/abu-dhabi"

_PUSH = 'self.__next_f.push([1,"'


def rsc_text(page_html: str) -> str:
    """Join the page's streamed React data into one decoded string."""
    out: list[str] = []
    i = 0
    while True:
        start = page_html.find(_PUSH, i)
        if start < 0:
            break
        j = start + len(_PUSH)
        buf: list[str] = []
        while j < len(page_html):
            ch = page_html[j]
            if ch == "\\" and j + 1 < len(page_html):
                buf.append(page_html[j : j + 2])
                j += 2
                continue
            if ch == '"':
                break
            buf.append(ch)
            j += 1
        raw = "".join(buf)
        try:
            out.append(json.loads('"' + raw + '"'))
        except ValueError:
            pass
        i = j + 1
    return "".join(out)


def _decode_at(text: str, pos: int):
    try:
        value, _ = json.JSONDecoder().raw_decode(text, pos)
        return value
    except ValueError:
        return None


def parse_hits(page_html: str) -> tuple[list[dict], int | None]:
    text = rsc_text(page_html)
    hits: list[dict] = []
    key = text.find('"initialHits":')
    if key >= 0:
        value = _decode_at(text, text.find("[", key))
        if isinstance(value, list):
            hits = [h for h in value if isinstance(h, dict)]
    total = None
    m = re.search(r'"totalHits":(\d+)', text)
    if m:
        total = int(m.group(1))
    return hits, total


def parse_detail(page_html: str, slug: str) -> dict | None:
    """The listing's own data, or None when the page no longer has it."""
    text = rsc_text(page_html)
    for m in re.finditer(r'"plate_number":', text):
        floor = max(0, m.start() - 6000)
        pos = m.start()
        for _ in range(60):
            pos = text.rfind("{", floor, pos)
            if pos < 0:
                break
            obj = _decode_at(text, pos)
            if isinstance(obj, dict) and "plate_number" in obj:
                if obj.get("slug") == slug and obj.get("plate_number") is not None:
                    return obj
                break  # a different plate (e.g. "similar plates"); move on
    return None


def hit_to_raw(hit: dict) -> RawListing:
    slug = str(hit.get("slug") or "")
    code = hit.get("plate_code")
    if hit.get("hide_plate_code"):
        code = "?"
    return RawListing(
        site="buyanycar",
        site_id=str(hit.get("id") or hit.get("objectID") or slug),
        url=f"{BASE}/plates/details/{slug}" if slug else LIST,
        city=str(hit.get("city") or ""),
        plate_type="private",
        code=None if code is None else str(code),
        number=str(hit.get("plate_number") or ""),
        price=int(hit["price"]) if isinstance(hit.get("price"), (int, float)) and hit["price"] > 0 else None,
        call_for_price=not hit.get("price"),
        listed_at=parse_iso(hit.get("created_at")),
        bumped_at=parse_iso(hit.get("published_at")),
        featured=bool(hit.get("is_featured")),
        extra={"slug": slug},
    )


class BuyAnyCarAgent(Agent):
    site = "buyanycar"
    home = LIST
    monogram = "BA"

    def quick(self, ctx: RunContext) -> None:
        resp = self.fetcher.get(LIST)
        ctx.pages += 1
        if resp.status != 200:
            raise NeedsFix(f"buyanycar answered {resp.status}")
        hits, total = parse_hits(resp.text)
        if not hits and (total or 0) > 0:
            raise NeedsFix("buyanycar's listing data changed shape")
        if total is not None:
            ctx.note = f"site total {total}"
        self.handle(ctx, [hit_to_raw(h) for h in hits])

    def sweep(self, ctx: RunContext) -> None:
        self.quick(ctx)
        on_page = set(ctx.seen_ids)
        known = [r for r in db.active_ids(self.site) if r["site_id"] not in on_page]
        total = len(known)
        for i, row in enumerate(known, start=1):
            self.check_stop()
            slug = (row["url"] or "").rsplit("/", 1)[-1]
            if not slug or slug == "abu-dhabi":
                continue
            resp = self.fetcher.get(row["url"])
            ctx.pages += 1
            if resp.status == 404:
                gone = db.mark_missing_one(self.site, row["site_id"])
                if gone:
                    self.manager.bus.publish("gone", gone)
                continue
            if resp.status != 200:
                ctx.errors += 1
                continue
            obj = parse_detail(resp.text, slug)
            if obj is None:
                gone = db.mark_missing_one(self.site, row["site_id"])
                if gone:
                    self.manager.bus.publish("gone", gone)
            else:
                self.handle(ctx, [hit_to_raw(obj)])
            self._set(action=f"Re-checking listings · {i} of {total}", progress={"done": i, "total": total})
        # gone is decided listing by listing above, not by absence from the first page
        ctx.complete = False
