"""The Excel workbook: Summary, All plates, one tab per website, Changes, Kept out.

Written fresh from the database to Documents\\PlateWatch\\PlateWatch.xlsx a minute or so after the data
changes (a new plate, a price change, gone, back), and on a timer as a fallback.
Excel locks a file while it is open, so if the workbook is open the save waits until it is closed.
"""

from __future__ import annotations

import csv
import io
import logging
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import xlsxwriter
from xlsxwriter.exceptions import FileCreateError
from xlsxwriter.utility import xl_col_to_name

from . import db, settings
from .models import SITE_LABELS
from .plates import PATTERN_LABELS, iso, now_utc, parse_iso

log = logging.getLogger("platewatch.excel")

EMERALD = "#0F4C43"
SAND = "#C9A45C"
SAND_SOFT = "#F5EBD5"
INK = "#0E1A17"
MUTED = "#5E6B68"
RULE = "#E3E8E6"

TYPE_LABEL = {"private": "Private", "classic": "Classic", "motorcycle": "Motorcycle"}
KIND_LABEL = {"new": "New listing", "price": "Price change", "gone": "Gone", "back": "Back on sale"}


def _local(value: str | None):
    dt = parse_iso(value)
    if dt is None:
        return None
    return dt.astimezone().replace(tzinfo=None)


def plate_label(row: dict) -> str:
    if row.get("plate_type") == "private":
        return f"{row['category']} · {row['number']}"
    return f"{TYPE_LABEL.get(row.get('plate_type'), '')} · {row['number']}"


class _Formats:
    def __init__(self, wb):
        self.title = wb.add_format({"bold": True, "font_size": 18, "font_color": INK, "font_name": "Calibri"})
        self.subtitle = wb.add_format({"font_size": 10, "font_color": MUTED})
        self.section = wb.add_format({"bold": True, "font_size": 12, "font_color": EMERALD})
        self.header = wb.add_format(
            {"bold": True, "font_color": "#FFFFFF", "bg_color": EMERALD, "border": 0, "valign": "vcenter", "text_wrap": True}
        )
        self.text = wb.add_format({"valign": "vcenter"})
        self.bold = wb.add_format({"bold": True, "valign": "vcenter"})
        self.money = wb.add_format({"num_format": "#,##0", "valign": "vcenter"})
        self.money_bold = wb.add_format({"num_format": "#,##0", "bold": True, "valign": "vcenter"})
        self.int = wb.add_format({"num_format": "#,##0", "valign": "vcenter"})
        self.ratio = wb.add_format({"num_format": "0.0\"×\"", "valign": "vcenter"})
        self.date = wb.add_format({"num_format": "yyyy-mm-dd", "valign": "vcenter"})
        self.datetime = wb.add_format({"num_format": "yyyy-mm-dd hh:mm", "valign": "vcenter"})
        self.link = wb.add_format({"font_color": EMERALD, "underline": 1, "valign": "vcenter"})
        self.kpi_value = wb.add_format({"bold": True, "font_size": 20, "font_color": INK, "num_format": "#,##0"})
        self.kpi_label = wb.add_format({"font_size": 10, "font_color": MUTED})
        self.new_fill = wb.add_format({"bg_color": SAND_SOFT})


def _table(ws, f: _Formats, first_row: int, headers: list[tuple[str, int]], rows: list[list], kinds: list[str]) -> int:
    """Write a header row and data rows. kinds: text|bold|money|money_bold|int|ratio|date|datetime|link."""
    for c, (name, width) in enumerate(headers):
        ws.write(first_row, c, name, f.header)
        ws.set_column(c, c, width)
    ws.set_row(first_row, 30)
    for r, values in enumerate(rows, start=first_row + 1):
        for c, value in enumerate(values):
            kind = kinds[c]
            if value is None or value == "":
                ws.write_blank(r, c, None)
            elif kind == "link":
                ws.write_url(r, c, value, f.link, string="Open")
            elif kind in ("date", "datetime"):
                if isinstance(value, datetime):
                    ws.write_datetime(r, c, value, getattr(f, kind))
                else:
                    ws.write(r, c, value, f.text)
            elif kind in ("money", "money_bold", "int", "ratio"):
                ws.write_number(r, c, value, getattr(f, kind))
            else:
                ws.write(r, c, value, getattr(f, kind))
    return first_row + len(rows)


PLATE_COLUMNS = [
    ("Plate", 16, "bold"), ("Type", 11, "text"), ("Category", 10, "text"), ("Number", 10, "text"), ("Digits", 8, "int"),
    ("Pattern", 10, "text"), ("Kind", 12, "text"), ("Lowest asking (AED)", 14, "money_bold"), ("Highest asking (AED)", 14, "money"),
    ("Websites", 26, "text"), ("Listings", 9, "int"), ("Views", 10, "int"), ("Listed", 12, "date"), ("Days listed", 10, "int"),
    ("First seen", 16, "datetime"), ("Last seen", 16, "datetime"), ("Status", 9, "text"), ("Price changes", 10, "int"),
    ("New (24h)", 9, "text"),
]
NEW_COLUMN = 18  # "New (24h)", used to tint new rows
DESK_COLUMNS = [("Desk low", 12, "money"), ("Desk estimate", 13, "money"), ("Desk high", 12, "money"), ("Asking ÷ desk", 12, "ratio")]


def _plate_line(p: dict, with_desk: bool) -> list:
    line = [
        plate_label(p), TYPE_LABEL.get(p["plate_type"], p["plate_type"]),
        p["category"] if p["plate_type"] == "private" else "", p["number"], p["digits"], p["pattern"],
        PATTERN_LABELS.get(p["family"] or "other", "Other"),
        p["price"], p["price_max"] if p["price_max"] != p["price"] else None,
        ", ".join(SITE_LABELS.get(s, s) for s in p["sites"]), p["listings"], p["views"],
        _local(p["listed_at"]), p["days_listed"] if p["listed_known"] else None, _local(p["first_seen"]), _local(p["last_seen"]),
        "Gone" if p["gone"] else "For sale", p["price_changes"] or 0, "Yes" if p["is_new"] else "",
    ]
    if with_desk:
        gap = (p["price"] / p["desk_mid"]) if p.get("desk_mid") and p.get("price") else None
        line += [p.get("desk_low"), p.get("desk_mid"), p.get("desk_high"), round(gap, 2) if gap else None]
    return line


def _plates_sheet(wb, f: _Formats, name: str, plates: list[dict], with_desk: bool) -> None:
    """One row per plate across all websites (the All plates tab, and the Sheet's own export)."""
    cols = PLATE_COLUMNS + (DESK_COLUMNS if with_desk else [])
    headers = [(c[0], c[1]) for c in cols]
    kinds = [c[2] for c in cols]
    rows = [_plate_line(p, with_desk) for p in plates]
    ws = wb.add_worksheet(name)
    last = _table(ws, f, 0, headers, rows, kinds)
    ws.freeze_panes(1, 1)
    ws.autofilter(0, 0, max(last, 1), len(headers) - 1)
    if rows:
        col = xl_col_to_name(NEW_COLUMN)
        ws.conditional_format(1, 0, last, len(headers) - 1, {"type": "formula", "criteria": f'=${col}2="Yes"', "format": f.new_fill})


def build_workbook(target, *, with_desk: bool | None = None) -> None:
    """target: a file path or a BytesIO."""
    if with_desk is None:
        with_desk = settings.load()["desk"]["show"]
    options = {"strings_to_urls": False, "strings_to_numbers": False}
    if isinstance(target, io.BytesIO):
        options["in_memory"] = True
    wb = xlsxwriter.Workbook(target, options)
    wb.set_properties({"title": "PlateWatch · Abu Dhabi plates", "author": "PlateWatch", "comments": "Listings read from public websites"})
    f = _Formats(wb)
    now = now_utc()

    summary = db.summary()
    categories = db.category_summary()
    watched = db.most_watched(8)
    all_plates = db.plates({"status": "all", "sort": "newest"}, with_desk=with_desk, limit=1_000_000)["rows"]

    # ---------- Summary ----------
    ws = wb.add_worksheet("Summary")
    ws.hide_gridlines(2)
    ws.set_column(0, 0, 26)
    ws.set_column(1, 6, 16)
    ws.write(0, 0, "PlateWatch · Abu Dhabi plates", f.title)
    ws.write(1, 0, f"Updated {datetime.now().strftime('%d %b %Y, %H:%M')} · asking prices from public listings, not sale prices", f.subtitle)
    kpis = [
        ("Plates for sale", summary["plates"]),
        ("Listings", summary["listings"]),
        ("New today", summary["new_today"]),
        ("Price changes today", summary["price_changes_today"]),
        ("Gone today", summary["gone_today"]),
        ("Kept out today", summary["kept_out_today"]),
    ]
    for i, (label, value) in enumerate(kpis):
        ws.write_number(3, i, value or 0, f.kpi_value)
        ws.write(4, i, label, f.kpi_label)
    row = 6
    ws.write(row, 0, "By website", f.section)
    site_rows = [[SITE_LABELS[s], (summary["by_site"].get(s) or {}).get("active") or 0, (summary["by_site"].get(s) or {}).get("today") or 0] for s in SITE_LABELS]
    row = _table(ws, f, row + 1, [("Website", 26), ("For sale", 16), ("Seen today", 16)], site_rows, ["bold", "int", "int"]) + 2
    ws.write(row, 0, "By category", f.section)
    cat_rows = []
    for c in categories:
        name = f"Category {c['category']}" if c["plate_type"] == "private" else TYPE_LABEL.get(c["plate_type"], c["category"])
        cat_rows.append([name, c["count"], c["median"], c["low"], c["high"], c["median_days"]])
    row = _table(
        ws, f, row + 1,
        [("Category", 26), ("Plates", 16), ("Median asking", 16), ("Lowest", 16), ("Highest", 16), ("Median days listed", 16)],
        cat_rows, ["bold", "int", "money", "money", "money", "int"],
    ) + 2
    if watched:
        ws.write(row, 0, "Most watched (listing views)", f.section)
        mw = [[plate_label(m), m["views"], m["price"], m["url"]] for m in watched]
        _table(ws, f, row + 1, [("Plate", 26), ("Views", 16), ("Asking", 16), ("Listing", 16)], mw, ["bold", "int", "money", "link"])

    # ---------- All plates ----------
    _plates_sheet(wb, f, "All plates", all_plates, with_desk)

    # ---------- one tab per website ----------
    for site, label in SITE_LABELS.items():
        ws = wb.add_worksheet(label[:31])
        items = db.site_listings(site)
        headers = [
            ("Plate", 16), ("Type", 11), ("Category", 10), ("Number", 10), ("Digits", 8), ("Pattern", 10),
            ("Asking (AED)", 14), ("Call for price", 9), ("Views", 10), ("Featured", 9), ("Listed", 12), ("Re-posted", 16),
            ("First seen", 16), ("Last seen", 16), ("Status", 9), ("Gone at", 16), ("Price changes", 10), ("First price", 12),
            ("Listing ID", 12), ("Link", 8),
        ]
        kinds = ["bold", "text", "text", "text", "int", "text", "money_bold", "text", "int", "text", "date", "datetime",
                 "datetime", "datetime", "text", "datetime", "int", "money", "text", "link"]
        rows = [
            [
                plate_label(r), TYPE_LABEL.get(r["plate_type"], r["plate_type"]), r["category"] if r["plate_type"] == "private" else "",
                r["number"], r["digits"], r["pattern"], r["price"], "Yes" if r["call_for_price"] else "", r["views"],
                "Yes" if r["featured"] else "", _local(r["listed_at"]), _local(r["bumped_at"]), _local(r["first_seen"]),
                _local(r["last_seen"]), "Gone" if r["status"] != "active" else "For sale", _local(r["gone_at"]),
                r["price_changes"] or 0, r["first_price"], r["site_id"], r["url"],
            ]
            for r in items
        ]
        last = _table(ws, f, 0, headers, rows, kinds)
        ws.freeze_panes(1, 1)
        ws.autofilter(0, 0, max(last, 1), len(headers) - 1)

    # ---------- Changes ----------
    ws = wb.add_worksheet("Changes")
    events = db.all_events(10_000)
    rows = [
        [_local(e["ts"]), SITE_LABELS.get(e["site"], e["site"]), KIND_LABEL.get(e["kind"], e["kind"]), plate_label(e), e["old_value"], e["new_value"], e["url"]]
        for e in events
    ]
    last = _table(ws, f, 0, [("When", 17), ("Website", 18), ("Change", 14), ("Plate", 16), ("Old price", 13), ("New price", 13), ("Link", 8)], rows,
                  ["datetime", "text", "bold", "bold", "money", "money", "link"])
    ws.freeze_panes(1, 0)
    ws.autofilter(0, 0, max(last, 1), 6)

    # ---------- Kept out ----------
    ws = wb.add_worksheet("Kept out")
    rej = db.rejects(5000)
    rows = [[_local(r["last_ts"]), r["site_label"], r["reason_label"], r["code"] or "", r["number"] or "", r["site_id"], r["url"]] for r in rej]
    last = _table(ws, f, 0, [("Last seen", 17), ("Website", 18), ("Why it was kept out", 30), ("Category shown", 14), ("Number", 10), ("Listing ID", 12), ("Link", 8)], rows,
                  ["datetime", "text", "bold", "text", "text", "text", "link"])
    ws.freeze_panes(1, 0)
    ws.autofilter(0, 0, max(last, 1), 6)

    wb.close()


def workbook_bytes() -> bytes:
    buf = io.BytesIO()
    build_workbook(buf)
    return buf.getvalue()


def view_workbook_bytes(filters: dict, *, with_desk: bool | None = None) -> bytes:
    """Exactly what the Sheet is showing (same filters and sort), as a one-tab workbook."""
    if with_desk is None:
        with_desk = settings.load()["desk"]["show"]
    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"in_memory": True, "strings_to_urls": False, "strings_to_numbers": False})
    wb.set_properties({"title": "PlateWatch · Abu Dhabi plates (filtered view)", "author": "PlateWatch"})
    f = _Formats(wb)
    plates = db.plates(filters, with_desk=with_desk, limit=1_000_000)["rows"]
    _plates_sheet(wb, f, "Plates", plates, with_desk)
    wb.close()
    return buf.getvalue()


def _open_file(path) -> None:
    """Open a file with its default app (Excel for .xlsx)."""
    if sys.platform == "win32":
        os.startfile(str(path))  # noqa: S606 - the user's own workbook
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def plates_csv(site: str | None = None) -> str:
    out = io.StringIO()
    out.write("﻿")
    w = csv.writer(out)
    if site:
        w.writerow(["Plate", "Type", "Category", "Number", "Digits", "Pattern", "Asking (AED)", "Views", "Listed", "First seen", "Last seen", "Status", "Link"])
        for r in db.site_listings(site):
            w.writerow([plate_label(r), TYPE_LABEL.get(r["plate_type"]), r["category"] if r["plate_type"] == "private" else "", r["number"], r["digits"],
                        r["pattern"], r["price"] or "", r["views"] or "", (r["listed_at"] or "")[:10], r["first_seen"], r["last_seen"],
                        "Gone" if r["status"] != "active" else "For sale", r["url"]])
    else:
        w.writerow(["Plate", "Type", "Category", "Number", "Digits", "Pattern", "Lowest asking (AED)", "Websites", "Views", "Listed", "Days listed", "First seen", "Status"])
        for p in db.plates({"status": "active"}, limit=1_000_000)["rows"]:
            w.writerow([plate_label(p), TYPE_LABEL.get(p["plate_type"]), p["category"] if p["plate_type"] == "private" else "", p["number"], p["digits"],
                        p["pattern"], p["price"] or "", " ".join(p["sites"]), p["views"] or "", (p["listed_at"] or "")[:10], p["days_listed"] if p["listed_known"] else "",
                        p["first_seen"], "Gone" if p["gone"] else "For sale"])
    return out.getvalue()


# ---------- when to save ----------

FIRST_SAVE_S = 45  # after starting, let the agents read something first
DEBOUNCE_S = 75  # save this long after the first unsaved change, so a burst of changes becomes one save
MIN_GAP_S = 60  # at most one automatic save a minute
LOCKED_RETRY_S = 120  # while Excel holds the workbook open, try again every two minutes (and nothing more)
TICK_S = 5


class SavePlan:
    """When the auto-saver writes the workbook. Only arithmetic on the clock it is given, so it can be
    tested without waiting.

      * a change (a new plate, a price change, gone, back...) asks for a save DEBOUNCE_S after the first
        change not yet in the workbook
      * never more than one automatic save every MIN_GAP_S
      * the regular save (every N minutes, Settings) stays as a fallback
      * while the workbook is open in Excel, try again every LOCKED_RETRY_S; the changes stay pending
        (the workbook is rebuilt from the database, so nothing is lost) and no dated copies are made
      * after an error, wait for the regular save or a settings change, not for the next change
    """

    def __init__(self, now: float, changes: int = 0):
        self.started = now
        self.saved_changes = changes  # the database's change count the workbook on disk already shows
        self.dirty_since: float | None = None
        self.last_try: float | None = None
        self.state = "waiting"
        self.asked = False

    def see(self, changes: int, now: float) -> None:
        """Note the database's change count (db.change_count())."""
        if changes == self.saved_changes:
            self.dirty_since = None
        elif self.dirty_since is None:
            self.dirty_since = now

    def ask(self) -> None:
        """Save at the next chance (the settings changed)."""
        self.asked = True

    def due(self, now: float, every_s: float) -> str | None:
        """Why to save now, or None."""
        since = None if self.last_try is None else now - self.last_try
        if self.state == "locked":
            return "retry" if since is None or since >= LOCKED_RETRY_S else None
        if since is not None and since < MIN_GAP_S:
            return None
        if self.asked:
            return "asked"
        if self.state != "error" and self.dirty_since is not None and now - self.dirty_since >= DEBOUNCE_S:
            return "changes"
        if since is None:
            return "first" if now - self.started >= FIRST_SAVE_S else None
        return "regular" if since >= every_s else None

    def done(self, now: float, state: str, changes: int) -> None:
        """A save attempt ended. changes: the change count read just before the workbook was built."""
        self.last_try = now
        self.state = state
        self.asked = False
        if state == "saved":
            self.saved_changes = changes
            self.dirty_since = None  # changes that arrived during the save are noticed on the next look


class ExcelSaver(threading.Thread):
    def __init__(self, manager, *, clock=time.monotonic):
        super().__init__(daemon=True, name="excel-saver")
        self.manager = manager
        self.stop_event = threading.Event()
        self.wake = threading.Event()
        self.last_saved = None
        self.state = "waiting"
        self.message = "First save in a moment"
        self.path: Path | None = None
        self.clock = clock
        self._lock = threading.RLock()  # one save at a time: the auto-saver and "Open in Excel"
        self.plan = SavePlan(clock(), db.change_count())

    def status(self) -> dict:
        cfg = settings.load()["excel"]
        return {
            "autosave": cfg["autosave"],
            "every_minutes": cfg["every_minutes"],
            "follows_changes": True,
            "pending": self.plan.dirty_since is not None,
            "path": str(settings.excel_path()),
            "state": self.state,
            "message": self.message,
            "last_saved": iso(self.last_saved),
        }

    def save_now(self) -> dict:
        with self._lock:
            changes = db.change_count()
            target = settings.excel_path()
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.stem + ".saving.xlsx")
            try:
                build_workbook(str(tmp))
                os.replace(tmp, target)
                self.last_saved = now_utc()
                self.state, self.message = "saved", "Saved"
            except PermissionError:
                self.state, self.message = "locked", "The workbook is open in Excel. It will update after you close it."
                try:
                    tmp.unlink()
                except OSError:
                    pass
            except Exception as exc:
                self.state, self.message = "error", f"Could not save: {exc}"
                log.exception("excel save failed")
                try:
                    tmp.unlink()
                except OSError:
                    pass
            self.plan.done(self.clock(), self.state, changes)
        self.manager.bus.publish("excel", self.status())
        return self.status()

    def open_in_excel(self) -> dict:
        """Save a fresh workbook and open it. If the workbook is already open in Excel (locked),
        save a dated copy next to it and open that instead, so the user always sees fresh data."""
        st = self.save_now()
        target = settings.excel_path()
        if st["state"] == "locked":
            target = target.with_name(f"{target.stem} {datetime.now().strftime('%Y-%m-%d %H.%M')}.xlsx")
            try:
                build_workbook(str(target))
            except (PermissionError, FileCreateError):
                if not target.exists():
                    return {**self.status(), "opened": None, "error": "Could not save a copy next to the workbook."}
                # this minute's copy is already open in Excel: just bring it up
            except Exception as exc:
                return {**self.status(), "opened": None, "error": f"Could not save a copy: {exc}"}
        elif st["state"] != "saved":
            return {**self.status(), "opened": None, "error": st["message"]}
        try:
            _open_file(target)
        except Exception as exc:
            return {**self.status(), "opened": None, "error": f"Could not open Excel: {exc}"}
        return {**self.status(), "opened": str(target), "error": None}

    def stop(self) -> None:
        self.stop_event.set()
        self.wake.set()

    def due(self) -> str | None:
        """Look at the data and the clock: why to save now, or None."""
        cfg = settings.load()["excel"]
        with self._lock:
            now = self.clock()
            self.plan.see(db.change_count(), now)
            return self.plan.due(now, cfg["every_minutes"] * 60) if cfg["autosave"] else None

    def run(self) -> None:
        while not self.stop_event.is_set():
            if self.due():
                self.save_now()
                continue
            if self.wake.wait(TICK_S):  # settings changed (or stopping)
                self.wake.clear()
                if not self.stop_event.is_set():
                    with self._lock:
                        self.plan.ask()
