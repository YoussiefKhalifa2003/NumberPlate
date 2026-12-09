"""uae.autotraders.ae: Abu Dhabi car plates and bike (motorcycle) plates.

Quick look: page 1 of cars and of bikes. Full sweep: ?page=2, 3, ... until empty.
Each listing link carries the time it was posted, so we know how long it has been on the market.
"""

from __future__ import annotations

import re

from ..models import RawListing
from ..plates import from_unix, is_hidden_price, parse_price
from .base import Agent, NeedsFix, RunContext

BASE = "https://uae.autotraders.ae"
TYPES = (("car", "private"), ("bike", "motorcycle"))
MAX_PAGES = 200

_CARD = re.compile(
    r'<a class="plate-card([^"]*)"\s+href="(https://uae\.autotraders\.ae/number-plates/([a-z-]+)/([^/"]+)/(\d+)/([^"]+))"\s*>(.*?)</a>',
    re.S | re.I,
)
_PRICE = re.compile(r'class="plate-row-price"[^>]*>\s*([^<]+)<')
_LOGO = re.compile(r'alt="([^"]*plate logo)"', re.I)
_PAGE = re.compile(r"[?&]page=(\d+)")


def list_url(plate_type: str, page: int) -> str:
    return f"{BASE}/number-plates/abu-dhabi?plate_type={plate_type}&page={page}"


def parse_cards(page_html: str, kind: str = "private") -> list[RawListing]:
    out: list[RawListing] = []
    seen: set[str] = set()
    for m in _CARD.finditer(page_html):
        classes, url, city_slug, code, number, slug, inner = m.groups()
        parts = slug.split("-")
        lid = parts[-1] if parts and parts[-1].isdigit() else slug
        if lid in seen:
            continue
        seen.add(lid)
        stamp = from_unix(parts[-2]) if len(parts) >= 2 else None
        price_m = _PRICE.search(inner)
        price_text = price_m.group(1).strip() if price_m else ""
        price = parse_price(price_text)
        logo = _LOGO.search(inner)
        city = city_slug.replace("-", " ")
        if logo and "abu dhabi" not in logo.group(1).lower():
            city = logo.group(1)
        out.append(
            RawListing(
                site="autotraders",
                site_id=lid,
                url=url,
                city=city,
                plate_type=kind,
                code=code,
                number=number,
                price=price,
                call_for_price=price is None and is_hidden_price(price_text),
                listed_at=stamp,
                featured="is-featured" in classes,
            )
        )
    return out


def last_page(page_html: str) -> int:
    pages = [int(p) for p in _PAGE.findall(page_html)]
    return max(pages) if pages else 1


class AutotradersAgent(Agent):
    site = "autotraders"
    home = BASE + "/number-plates/abu-dhabi"
    monogram = "AT"

    def quick(self, ctx: RunContext) -> None:
        for plate_type, kind in TYPES:
            self.check_stop()
            resp = self.fetcher.get(list_url(plate_type, 1))
            ctx.pages += 1
            if resp.status != 200:
                raise NeedsFix(f"autotraders {plate_type} answered {resp.status}")
            cards = parse_cards(resp.text, kind)
            if not cards and kind == "private" and "plate-card" in resp.text:
                raise NeedsFix("autotraders cards could not be read")
            self.handle(ctx, cards)

    def sweep(self, ctx: RunContext) -> None:
        done = 0
        for plate_type, kind in TYPES:
            seen_here: set[str] = set()
            page = 1
            last = 1
            while page <= min(last, MAX_PAGES) or page == 1:
                self.check_stop()
                resp = self.fetcher.get(list_url(plate_type, page))
                ctx.pages += 1
                done += 1
                if resp.status == 404:
                    break
                if resp.status != 200:
                    raise NeedsFix(f"autotraders {plate_type} page {page} answered {resp.status}")
                last = max(last, last_page(resp.text))
                cards = [c for c in parse_cards(resp.text, kind) if c.site_id not in seen_here]
                if not cards:
                    if page == 1 and kind == "private" and "plate-card" in resp.text:
                        raise NeedsFix("autotraders cards could not be read")
                    break
                seen_here.update(c.site_id for c in cards)
                self.handle(ctx, cards)
                self._set(action=f"Full sweep · {plate_type} page {page} of {last}", progress={"done": done, "total": None})
                page += 1
                if page > last:
                    break
        ctx.complete = ctx.seen > 0
