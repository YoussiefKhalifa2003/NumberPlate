"""licenseplate.ae: Abu Dhabi and Abu Dhabi Classic listings.

Quick look: the Abu Dhabi page as it loads (newest 15).
Full sweep: the site's own page buttons (a Livewire "gotoPage" call, exactly what clicking 2, 3, 4... does),
15 listings a page. That is ~1,000 small requests for the whole market instead of ~15,000 listing pages.
"""

from __future__ import annotations

import html as htmlmod
import json
import re
from datetime import datetime, timezone

from ..models import RawListing
from ..plates import is_hidden_price, now_utc, parse_day_month_year, parse_price, parse_relative
from .base import Agent, NeedsFix, RunContext

BASE = "https://licenseplate.ae"
LISTS = (("/abu-dhabi", "private"), ("/abu-dhabi-classic", "classic"))
COMPONENT = "plates.plates-index"

_LINK = re.compile(r'href="(https://licenseplate\.ae/license-plates/(\d+)-([^"?#\s]+))"')
_KEY = re.compile(r'wire:key="plate-(\d+)"')
_SLUG = re.compile(r"^(?P<city>[a-z]+(?:-[a-z]+)*?)-(?P<code>[^-]+)-(?P<num>\d+)$", re.I)
_PRICE = re.compile(r"AED\s*([\d][\d,]*)")
# the price the card actually shows ("AED 55,000" or "Price on Request"); the site keeps a dummy
# "AED 5" elsewhere for on-request listings, so the visible label wins
_PRICE_SLOT = re.compile(r'class="[^"]*font-bold[^"]*text-red-600[^"]*"\s*>\s*([^<]{1,60}?)\s*<')
_AGO = re.compile(r">\s*((?:\d+|an?)\s+(?:second|minute|hour|day|week|month|year)s?\s+ago|just now)\s*<", re.I)
_LIST_DATE = re.compile(r"List Date:\s*(?:<[^>]*>\s*)*(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})")
_ALT = re.compile(r'alt="UAE License Plate ([^"]+)"')
_TOTAL = re.compile(r"Total Number Plates\s*\(([\d,]+)\)")
_PAGE = re.compile(r'data-page="(\d+)"')


def _segments(page_html: str) -> list[tuple[str, str]]:
    """Split a page into one chunk per card, keyed by the listing id."""
    keys = list(_KEY.finditer(page_html))
    out: list[tuple[str, str]] = []
    if keys:
        for i, m in enumerate(keys):
            end = keys[i + 1].start() if i + 1 < len(keys) else len(page_html)
            out.append((m.group(1), page_html[m.start() : end]))
        return out
    links = list(_LINK.finditer(page_html))
    for i, m in enumerate(links):
        start = links[i - 1].end() if i else max(0, m.start() - 2000)
        end = links[i + 1].start() if i + 1 < len(links) else len(page_html)
        out.append((m.group(2), page_html[start:end]))
    return out


def parse_cards(page_html: str, kind: str = "private", now=None) -> list[RawListing]:
    now = now or now_utc()
    out: list[RawListing] = []
    seen: set[str] = set()
    for card_id, seg in _segments(page_html):
        link = _LINK.search(seg)
        if not link:
            continue
        url, lid, slug = link.group(1), link.group(2), link.group(3)
        if lid in seen:
            continue
        seen.add(lid)
        m = _SLUG.match(slug)
        if not m:
            continue
        city_slug = m.group("city").lower()
        code = m.group("code")
        number = m.group("num")
        plate_type = "classic" if ("classic" in city_slug or kind == "classic") else "private"
        after = seg[link.end() :]
        slot = _PRICE_SLOT.search(after)
        slot_text = slot.group(1).strip() if slot else ""
        if slot_text and is_hidden_price(slot_text):
            price, call = None, True
        elif slot_text and _PRICE.search(slot_text):
            price, call = parse_price(slot_text), False
        else:
            price_m = _PRICE.search(after)
            price = parse_price(price_m.group(0)) if price_m else None
            call = price is None and is_hidden_price(after[:3000])
        ago_m = _AGO.search(after)
        bumped = parse_relative(ago_m.group(1), now) if ago_m else None
        date_m = _LIST_DATE.search(seg)
        listed_day = parse_day_month_year(date_m.group(1)) if date_m else None
        listed = datetime(listed_day.year, listed_day.month, listed_day.day, tzinfo=timezone.utc) if listed_day else None
        alt = _ALT.search(seg)
        city_text = alt.group(1) if alt else city_slug.replace("-", " ")
        city = "abu dhabi" if city_slug.startswith("abu-dhabi") and "abu dhabi" in city_text.lower() else city_slug
        out.append(
            RawListing(
                site="licenseplate",
                site_id=lid,
                url=url,
                city=city,
                plate_type=plate_type,
                code=None if plate_type == "classic" else code,
                number=number,
                price=price,
                call_for_price=call,
                listed_at=listed,
                bumped_at=bumped,
                featured=bool(re.search(r">\s*Premium\s*<", seg[: link.start()])),
                extra={"classic_code": code} if plate_type == "classic" else {},
            )
        )
    return out


def page_info(page_html: str) -> dict:
    total = _TOTAL.search(page_html)
    pages = [int(p) for p in _PAGE.findall(page_html)]
    return {"total": int(total.group(1).replace(",", "")) if total else None, "last_page": max(pages) if pages else 1}


class LivewirePager:
    """Walks the site's own pagination the way the page buttons do."""

    def __init__(self, fetcher, path: str):
        self.fetcher = fetcher
        self.url = BASE + path
        self.csrf = None
        self.update_uri = None
        self.snapshot = None
        self.first_html = ""

    def open(self) -> str:
        resp = self.fetcher.get(self.url)
        if resp.status != 200:
            raise NeedsFix(f"{self.url} answered {resp.status}")
        page = resp.text
        csrf = re.search(r'<meta name="csrf-token" content="([^"]+)"', page)
        uri = re.search(r'data-update-uri="([^"]+)"', page)
        snap = None
        for m in re.finditer(r'wire:snapshot="([^"]+)"', page):
            s = htmlmod.unescape(m.group(1))
            if f'"{COMPONENT}"' in s:
                snap = s
                break
        if not (csrf and uri and snap):
            raise NeedsFix("licenseplate.ae page buttons changed (no Livewire snapshot)")
        self.csrf, self.update_uri, self.snapshot = csrf.group(1), uri.group(1), snap
        self.first_html = page
        return page

    def goto(self, page_no: int, *, retry: bool = True) -> str:
        body = json.dumps(
            {
                "_token": self.csrf,
                "components": [{"snapshot": self.snapshot, "updates": {}, "calls": [{"path": "", "method": "gotoPage", "params": [page_no, "page"]}]}],
            }
        )
        resp = self.fetcher.post_json(
            self.update_uri,
            body,
            headers={"X-Livewire": "1", "Referer": self.url, "Origin": BASE},
        )
        if resp.status in (419, 401) and retry:
            self.open()
            return self.goto(page_no, retry=False)
        if resp.status != 200:
            raise NeedsFix(f"licenseplate.ae page {page_no} answered {resp.status}")
        try:
            data = json.loads(resp.text)
            comp = data["components"][0]
            self.snapshot = comp["snapshot"]
            return comp["effects"].get("html") or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            if retry:
                self.open()
                return self.goto(page_no, retry=False)
            raise NeedsFix("licenseplate.ae page answer changed shape") from exc


class LicensePlateAgent(Agent):
    site = "licenseplate"
    home = BASE + "/abu-dhabi"
    monogram = "LP"

    def quick(self, ctx: RunContext) -> None:
        for path, kind in LISTS:
            self.check_stop()
            resp = self.fetcher.get(BASE + path)
            ctx.pages += 1
            if resp.status != 200:
                raise NeedsFix(f"{path} answered {resp.status}")
            cards = parse_cards(resp.text, kind)
            info = page_info(resp.text)
            if not cards and (info["total"] or 0) > 0:
                raise NeedsFix(f"{path} has listings but none could be read")
            self.handle(ctx, cards)

    def sweep(self, ctx: RunContext) -> None:
        total_pages = 0
        plans = []
        for path, kind in LISTS:
            pager = LivewirePager(self.fetcher, path)
            first = pager.open()
            ctx.pages += 1
            info = page_info(first)
            cards = parse_cards(first, kind)
            if not cards and (info["total"] or 0) > 0:
                raise NeedsFix(f"{path} has listings but none could be read")
            self.handle(ctx, cards)
            plans.append((pager, kind, info["last_page"]))
            total_pages += info["last_page"]
        done = len(plans)
        self._set(action="Full sweep", progress={"done": done, "total": total_pages})
        for pager, kind, last in plans:
            empty_run = 0
            for page_no in range(2, last + 1):
                self.check_stop()
                fragment = pager.goto(page_no)
                ctx.pages += 1
                done += 1
                cards = parse_cards(fragment, kind)
                if not cards:
                    empty_run += 1
                    if empty_run >= 3:
                        break
                    continue
                empty_run = 0
                self.handle(ctx, cards)
                if done % 5 == 0 or page_no == last:
                    self._set(action=f"Full sweep · page {page_no} of {last}", progress={"done": done, "total": total_pages})
        ctx.complete = ctx.seen > 0
