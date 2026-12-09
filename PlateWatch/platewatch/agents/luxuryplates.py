"""luxuryplates.ae: Abu Dhabi and Abu Dhabi Classic listings, with view counts.

Quick look: page 1 of each list (the newest 6). Full sweep: /page/2, /page/3, ... until a page has no plates.
The page links are a sliding window (1 2 3 ›), so the sweep walks until it runs out instead of reading a
last page number. robots.txt blocks the site's filters (?starts_with=, ?min_price=, ...) and /api/, so only
these list pages are read.

Every card carries the seller's phone number in an attribute. PlateWatch never reads it, and never opens a
listing's own page (that page adds the seller's name). The card's "1 day ago" is kept as an approximate
re-post time, the way xplate's is, never as the date the plate was first listed.
"""

from __future__ import annotations

import html as htmlmod
import re

from ..models import RawListing
from ..plates import is_hidden_price, now_utc, parse_count, parse_price, parse_relative
from .base import Agent, NeedsFix, RunContext

BASE = "https://luxuryplates.ae"
LISTS = (("abu-dhabi", "private"), ("abu-dhabi-classic", "classic"))
MAX_PAGES = 400
NO_CODE = {"", "no-code", "nocode", "no code", "noc"}  # how the site writes "no category"

# A card's opening tag. [^>]*? steps over its other attributes, one of which is the seller's phone number.
_CARD = re.compile(
    r'<div class="lp-card(?:\s[^"]*)?"[^>]*?\sdata-url="(https://luxuryplates\.ae/([a-z-]+)/(?:[^"/?#]+/)*([^"/?#]+))"'
)
_BADGE = re.compile(r'<div class="lp-badge[^"]*"\s*>\s*([^<]{1,60}?)\s*<')
_CODE = re.compile(r'<span class="plate-code"\s*>\s*([^<]{0,20}?)\s*</span>')
_NUMBER = re.compile(r'<span class="plate-number"\s*>\s*([^<]{0,20}?)\s*</span>')  # the CSS names .plate-number too
_PRICE_BOX = re.compile(r'<div class="lp-price"[^>]*>(.*?)</div>', re.S)
_VIEWS = re.compile(r"bi-eye-fill[^>]*>\s*</i>\s*([\d.,]+\s*[KkMm]?)")
_AGO = re.compile(r">\s*((?:\d+|an?)\s+(?:second|minute|hour|day|week|month|year)s?\s+ago|just now)\s*<", re.I)
_LIST_END = re.compile(r'class="[^"]*\bpagina-cont\b|<ul class="pagination"|<footer\b')
_NEXT = re.compile(r'<a\b(?=[^>]*\brel="next")[^>]*\bhref="[^"]*/page/(\d+)"', re.I)


def list_url(path: str, page: int) -> str:
    return f"{BASE}/{path}" if page <= 1 else f"{BASE}/{path}/page/{page}"


def _text(raw: str) -> str:
    return re.sub(r"\s+", " ", htmlmod.unescape(raw or "")).strip()


def parse_cards(page_html: str, kind: str = "private", now=None) -> list[RawListing]:
    now = now or now_utc()
    marks = list(_CARD.finditer(page_html))
    out: list[RawListing] = []
    seen: set[str] = set()
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(page_html)
        seg = page_html[m.start() : end]
        if i + 1 == len(marks):
            stop = _LIST_END.search(seg)
            seg = seg[: stop.start()] if stop else seg[:8000]
        url, list_slug, slug = m.groups()
        site_id = f"{list_slug}/{slug}"
        if site_id in seen:  # the same plate posted twice under one link: keep the first, like the page does
            continue
        seen.add(site_id)
        slug_code, _, slug_number = slug.rpartition("-")
        code_m = _CODE.search(seg)
        number_m = _NUMBER.search(seg)
        shown_code = _text(code_m.group(1)) if code_m else slug_code
        number = _text(number_m.group(1)) if number_m else slug_number
        code = "" if shown_code.lower() in NO_CODE else shown_code
        box = _PRICE_BOX.search(seg)
        price_text = _text(re.sub(r"<[^>]+>", " ", box.group(1))) if box else ""
        if is_hidden_price(price_text):
            price, call = None, True
        else:
            price, call = (parse_price(price_text) if re.search(r"\d", price_text) else None), False
        badge = _BADGE.search(seg)
        city = _text(badge.group(1)) if badge else list_slug.replace("-", " ")
        if not list_slug.startswith("abu-dhabi"):
            city = list_slug.replace("-", " ")  # a card from another emirate's list is kept out
        plate_type = "classic" if (kind == "classic" or "classic" in list_slug or "classic" in city.lower()) else "private"
        views_m = _VIEWS.search(seg)
        ago_m = _AGO.search(seg)
        out.append(
            RawListing(
                site="luxuryplates",
                site_id=site_id,
                url=url,
                city=city,
                plate_type=plate_type,
                code=None if plate_type == "classic" else code,
                number=number,
                price=price,
                call_for_price=call,
                views=parse_count(views_m.group(1)) if views_m else None,
                bumped_at=parse_relative(ago_m.group(1), now) if ago_m else None,
                extra={"classic_code": shown_code} if plate_type == "classic" else {},
            )
        )
    return out


def plates_on(page_html: str) -> int:
    """How many plates the page shows (counted by their number tags: the page's CSS also says .plate-number)."""
    return len(_NUMBER.findall(page_html))


def next_page(page_html: str) -> int | None:
    """The page the "›" link points to, or None on the last page."""
    m = _NEXT.search(page_html)
    return int(m.group(1)) if m else None


class LuxuryPlatesAgent(Agent):
    site = "luxuryplates"
    home = BASE + "/abu-dhabi"
    monogram = "LX"

    def _cards(self, resp, path: str, kind: str, page: int) -> list[RawListing]:
        cards = parse_cards(resp.text, kind)
        shown = plates_on(resp.text)
        if shown and not cards:
            raise NeedsFix(f"luxuryplates.ae /{path} page {page} shows plates that could not be read")
        if page == 1 and kind == "private" and not shown:
            raise NeedsFix("luxuryplates.ae's Abu Dhabi page has no readable plates")
        return cards

    def quick(self, ctx: RunContext) -> None:
        for path, kind in LISTS:
            self.check_stop()
            resp = self.fetcher.get(list_url(path, 1))
            ctx.pages += 1
            if resp.status != 200:
                raise NeedsFix(f"luxuryplates.ae /{path} answered {resp.status}")
            self.handle(ctx, self._cards(resp, path, kind, 1))

    def sweep(self, ctx: RunContext) -> None:
        done = 0
        ended = 0
        for path, kind in LISTS:
            seen_here: set[str] = set()
            promised = False  # the page before linked to this one with "›"
            for page in range(1, MAX_PAGES + 1):
                self.check_stop()
                url = list_url(path, page)
                resp = self.fetcher.get(url)
                ctx.pages += 1
                done += 1
                if resp.status != 200 and not (resp.status == 404 and page > 1):
                    raise NeedsFix(f"luxuryplates.ae /{path} page {page} answered {resp.status}")
                moved = page > 1 and resp.url.rstrip("/") != url  # sent elsewhere: not the page asked for
                cards = self._cards(resp, path, kind, page) if resp.status == 200 and not moved else []
                fresh = [c for c in cards if c.site_id not in seen_here]
                # past the last page: no plates, or the last page again after it said there is no next one
                if not cards or (page > 1 and not promised and not fresh):
                    if promised:
                        raise NeedsFix(f"luxuryplates.ae /{path} page {page} is empty although page {page - 1} links to it")
                    ended += 1
                    break
                nxt = next_page(resp.text)
                if nxt is not None and nxt != page + 1:
                    raise NeedsFix(f"luxuryplates.ae /{path} answered page {page} with a different page")
                promised = nxt == page + 1
                seen_here.update(c.site_id for c in fresh)
                self.handle(ctx, fresh)
                self._set(action=f"Full sweep · {kind} page {page}", progress={"done": done, "total": None})
        # a list cut short (MAX_PAGES) is not a complete sweep, so nothing it missed is marked gone
        ctx.complete = ended == len(LISTS) and ctx.seen > 0
