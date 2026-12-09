"""xplate.com: Abu Dhabi and Abu Dhabi Classic listings, with view counts (the best demand signal we have).

Quick look: page 1 of each list (newest 48). Full sweep: ?page=2, 3, ... until a page comes back empty.
xplate's robots.txt asks that its content is not used to train AI models. PlateWatch only shows and
exports these prices; it never trains anything on them.
"""

from __future__ import annotations

import re
from urllib.parse import quote

from ..models import RawListing
from ..plates import is_hidden_price, now_utc, parse_count, parse_price, parse_relative
from .base import Agent, NeedsFix, RunContext

BASE = "https://xplate.com"
LISTS = (("abu dhabi", "private"), ("abu dhabi classic", "classic"))
MAX_PAGES = 400

_LINK = re.compile(
    r'href="(https://xplate\.com/en/numbers/license-plates/(\d+)-([a-z0-9-]+?)-code-([^-"/]+)-plate-number-(\d+))"',
    re.I,
)
_CARD = re.compile(r"""class=['"]number-card['"]""")
_PRICE = re.compile(r">\s*(AED\s*[\d][\d,]*)\s*<")
_PRICE_SLOT = re.compile(r'class="custom-red[^"]*"\s*>\s*([^<]{1,40})<')
_VIEWS = re.compile(r"fa-eye[^>]*>\s*</i>\s*([\d.,]+\s*[KkMm]?)")
_AGO = re.compile(r">\s*((?:\d+|an?)\s+(?:second|minute|hour|day|week|month|year)s?\s+ago)\s*<", re.I)


def list_url(city: str, page: int) -> str:
    return f"{BASE}/en/numbers/license-plates?city={quote(city)}&page={page}"


def parse_cards(page_html: str, kind: str = "private", now=None) -> list[RawListing]:
    now = now or now_utc()
    starts = [m.start() for m in _CARD.finditer(page_html)]
    if not starts:
        starts = [m.start() for m in _LINK.finditer(page_html)]
    out: list[RawListing] = []
    seen: set[str] = set()
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(page_html)
        seg = page_html[start:end]
        link = _LINK.search(seg)
        if not link:
            continue
        url, lid, city_slug, code, number = link.groups()
        if lid in seen:
            continue
        seen.add(lid)
        city_slug = city_slug.lower()
        plate_type = "classic" if ("classic" in city_slug or kind == "classic") else "private"
        price_m = _PRICE.search(seg)
        price = parse_price(price_m.group(1)) if price_m else None
        slot = _PRICE_SLOT.search(seg)
        call = price is None and (is_hidden_price(slot.group(1) if slot else "") or is_hidden_price(seg[:4000]))
        views_m = _VIEWS.search(seg)
        ago_m = _AGO.search(seg)
        out.append(
            RawListing(
                site="xplate",
                site_id=lid,
                url=url,
                city=city_slug.replace("-", " "),
                plate_type=plate_type,
                code=None if plate_type == "classic" else code,
                number=number,
                price=price,
                call_for_price=call,
                views=parse_count(views_m.group(1)) if views_m else None,
                bumped_at=parse_relative(ago_m.group(1), now) if ago_m else None,
                featured="featured-ad" in seg[:600],
                extra={"classic_code": code} if plate_type == "classic" else {},
            )
        )
    return out


def looks_like_listing_page(page_html: str) -> bool:
    return "license-plates" in page_html and ("load more" in page_html.lower() or "number-card" in page_html)


class XplateAgent(Agent):
    site = "xplate"
    home = list_url("abu dhabi", 1)
    monogram = "XP"

    def quick(self, ctx: RunContext) -> None:
        for city, kind in LISTS:
            self.check_stop()
            resp = self.fetcher.get(list_url(city, 1))
            ctx.pages += 1
            if resp.status != 200:
                raise NeedsFix(f"xplate {city} answered {resp.status}")
            cards = parse_cards(resp.text, kind)
            if not cards and kind == "private":
                raise NeedsFix("xplate's Abu Dhabi page has no readable listings")
            self.handle(ctx, cards)

    def sweep(self, ctx: RunContext) -> None:
        pages_done = 0
        for city, kind in LISTS:
            seen_here: set[str] = set()
            for page in range(1, MAX_PAGES + 1):
                self.check_stop()
                resp = self.fetcher.get(list_url(city, page))
                ctx.pages += 1
                pages_done += 1
                if resp.status == 404:
                    break
                if resp.status != 200:
                    raise NeedsFix(f"xplate {city} page {page} answered {resp.status}")
                cards = parse_cards(resp.text, kind)
                fresh = [c for c in cards if c.site_id not in seen_here]
                if not fresh:
                    if page == 1 and kind == "private":
                        raise NeedsFix("xplate's Abu Dhabi page has no readable listings")
                    break
                seen_here.update(c.site_id for c in fresh)
                self.handle(ctx, fresh)
                self._set(action=f"Full sweep · {kind} page {page}", progress={"done": pages_done, "total": None})
        ctx.complete = ctx.seen > 0
