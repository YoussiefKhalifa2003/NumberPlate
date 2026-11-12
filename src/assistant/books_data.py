"""Ownership and transfer books for Plate AI, and the headline figures of every page.

The counts are the ones the Ownership Dashboard and the Transfers Dashboard show (src/mulkiya/books.py),
so a number in the chat always matches the page. The books carry no prices.

    stock      the titled list: plates and categories currently titled, no dates
    grants     grant records, dated (1 Sep 2025 onward)
    transfers  one row per move, dated (1 Jan 2023 onward)
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

SOURCES = ("stock", "grants", "transfers")
BOOKS_BY = ("total", "category", "digits", "pattern", "kind", "year", "month")

_LOCK = threading.Lock()
_FACTS: dict[str, Any] = {}


def _desk() -> dict[str, Any]:
    from ..mulkiya.books import ownership_desk

    return ownership_desk()


def _activity() -> dict[str, Any]:
    from ..mulkiya.books import activity

    return activity()


def _move_line(year: int | None = None) -> dict[str, Any]:
    from ..mulkiya.books import move_line

    return move_line(year=year)


def _share(n: int, total: int) -> float:
    return float(round(100.0 * n / total, 1)) if total else 0.0


def _rows(items: list[tuple[str, int]], total: int, limit: int = 10) -> list[dict[str, Any]]:
    rows = [{"key": str(k), "n": int(n), "share": _share(int(n), total)} for k, n in items if int(n) > 0]
    rows.sort(key=lambda r: -r["n"])
    if len(rows) > limit:
        head, tail = rows[: limit - 1], rows[limit - 1 :]
        n_tail = sum(r["n"] for r in tail)
        rows = head + [{"key": "other_tail", "n": n_tail, "share": _share(n_tail, total)}]
    return rows


def books(*, source: str = "stock", by: str = "total", year: int | None = None, repeat: bool = False) -> dict[str, Any]:
    """One answer from the ownership books: a total, a split, or a line over time."""
    source = source if source in SOURCES else "stock"
    by = by if by in BOOKS_BY else "total"
    desk = _desk()
    act = _activity()
    out: dict[str, Any] = {"source": source, "by": by, "year": None, "rows": [], "points": [], "notes": []}
    if source == "stock" and by in ("year", "month"):
        # The titled list has no dates: the split over time is the grant records, said so in the answer.
        out["notes"].append("stock_no_dates")
        source = out["source"] = "grants"
    if source == "stock":
        out["total"] = int(desk.get("stock_n") or 0)
        if year:
            out["notes"].append("stock_no_dates")
        mix = (desk.get("mix") or {}).get("stock") or {}
    elif source == "grants":
        out.update(total=int(desk.get("grant_n") or 0), date_from=desk.get("grant_min"), date_to=desk.get("grant_max"))
        mix = (desk.get("mix") or {}).get("grants") or {}
        if year:
            by_year = {int(r["year"]): r for r in act.get("grants_by_year") or []}
            if int(year) in by_year:
                out["year"] = int(year)
                out["total"] = int(by_year[int(year)]["n"])
                out["partial"] = bool(by_year[int(year)].get("partial"))
            else:
                out["notes"].append("year_not_on_file")
    else:
        out.update(total=int(act.get("transfer_n") or 0), date_from=act.get("transfer_min"), date_to=act.get("transfer_max"))
        out["repeat_n"] = int(act.get("repeat_keys") or 0)
        out["plates_moved"] = int((act.get("overlap") or {}).get("transfer_keys") or 0)
        mix = {}
        if year:
            by_year = {int(r["year"]): r for r in act.get("transfers_by_year") or []}
            if int(year) in by_year:
                out["year"] = int(year)
                out["total"] = int(by_year[int(year)]["n"])
                out["partial"] = bool(by_year[int(year)].get("partial"))
            else:
                out["notes"].append("year_not_on_file")
    if repeat and source == "transfers":
        if by == "total":
            out["repeat"] = True
            return out
        # Plates that moved more than once are one count on file, not split: the split is all transfers, said so.
        out["notes"].append("repeat_no_split")

    total = int(out["total"])
    if by in ("category", "digits", "pattern", "kind"):
        if source == "transfers":
            if out.get("year"):
                out["notes"].append("split_all_years")  # the transfer splits are over the whole file
                total = int(act.get("transfer_n") or 0)
            if by == "category":
                items = [(r["category_id"], r["n"]) for r in act.get("transfers_by_category") or []]
            elif by == "digits":
                items = [(str(r["digit_class"]).split("-")[0], r["n"]) for r in act.get("transfers_by_digits") or []]
            elif by == "kind":
                items = list((act.get("transfers_by_kind") or {}).items())
            else:
                items = []
                out["notes"].append("transfers_no_pattern")
        else:
            key = {"category": "categories", "digits": "digits", "pattern": "patterns", "kind": "types"}[by]
            yk = str(out["year"]) if out.get("year") else None
            items = [(r["id"], (r.get("by_year") or {}).get(yk, 0) if yk else r["n"]) for r in mix.get(key) or []]
        out["rows"] = _rows(items, total)
        out["split_total"] = total
        return out
    if by == "year":
        series = act.get("grants_by_year" if source == "grants" else "transfers_by_year") or []
        out["points"] = [{"x": str(r["year"]), "year": int(r["year"]), "n": int(r["n"]), "partial": bool(r.get("partial"))} for r in series]
        out["year"] = None
        out["total"] = int(desk.get("grant_n") if source == "grants" else act.get("transfer_n") or 0)
        return out
    if by == "month":
        if source == "grants":
            months = [m for m in desk.get("months") or [] if not out.get("year") or int(m["year"]) == int(out["year"])]
            out["points"] = [{"x": f"{m['year']}-{int(m['month']):02d}", "year": int(m["year"]), "month": int(m["month"]), "n": int(m["n"])} for m in months]
        else:
            years = [int(out["year"])] if out.get("year") else None
            if years is None:
                # No year named: the last twelve months on file, across the turn of the year.
                last = str(act.get("transfer_max") or "")[:7]
                ly, lm = (int(last[:4]), int(last[5:7])) if len(last) == 7 else (None, None)
                years = [ly - 1, ly] if ly else []
            pts: list[dict[str, Any]] = []
            for y in years:
                line = _move_line(year=y)
                for p in line.get("points") or []:
                    if "month" in p:
                        pts.append({"x": f"{y}-{int(p['month']):02d}", "year": y, "month": int(p["month"]), "n": int(p["n"])})
            if not out.get("year") and pts:
                end = str(act.get("transfer_max") or "")[:7]
                pts = [p for p in pts if p["x"] <= end][-12:]
            out["points"] = pts
        if out["points"]:
            end = str(out.get("date_to") or "")
            last = out["points"][-1]
            # The month the file stops in is part of a month: marked, never read as a slow month.
            out["partial_last"] = bool(end[:7] == last["x"] and end[8:10] not in ("28", "29", "30", "31"))
        return out
    return out


# ---------------------------------------------------------------------------------------------- page facts


def _strategy_kinds() -> dict[str, Any]:
    from ..strategy import strategy_context

    return strategy_context("all").get("kinds") or {}


def _sold_facts() -> dict[str, Any]:
    from ..predict import load_artifacts

    _, sold, inv = load_artifacts()
    years = sold["sale_date"].dt.year
    by_year = {int(y): int(n) for y, n in years.value_counts().items()}
    auctions = sold[["auction_number"]].assign(y=years).drop_duplicates()
    kinds = inv["plate_type"].astype(str).value_counts().to_dict()
    return {
        "n_sales": int(len(sold)),
        "total": int(sold["sale_value"].sum()),
        "n_auctions": int(len(auctions)),
        "date_from": str(sold["sale_date"].min().date()),
        "date_to": str(sold["sale_date"].max().date()),
        "by_year": by_year,
        "n_unsold": int(len(inv)),
        "unsold_kinds": {str(k): int(v) for k, v in kinds.items()},
    }


def _model_facts() -> dict[str, Any]:
    try:
        m = json.loads((Path(__file__).resolve().parents[2] / "models" / "metrics.json").read_text(encoding="utf-8"))
        o = (m.get("test_2026") or {}).get("overall") or {}
        return {"holdout_n": int(o.get("n") or 0), "holdout_medae": int(round(float(o.get("medae") or 0)))}
    except (OSError, ValueError, TypeError):
        return {"holdout_n": 0, "holdout_medae": 0}


def page_facts(tab: str) -> dict[str, Any] | None:
    """Three or four headline figures for a page, the same ones its own header shows. Cached per run."""
    tab = str(tab or "")
    if tab == "marketplace":
        return _market_facts()  # live: never cached
    with _LOCK:
        if tab in _FACTS:
            return _FACTS[tab]
    facts = _build_facts(tab)
    with _LOCK:
        _FACTS[tab] = facts
    return facts


def _stat(key: str, value: Any, fmt: str = "num", **extra: Any) -> dict[str, Any]:
    return {"k": key, "v": value, "f": fmt, **extra}


def _market_facts() -> dict[str, Any] | None:
    """The marketplace's own three numbers, read live from the feed (no sources: a page card is for everyone)."""
    from .. import marketplace

    s = marketplace.summary(False)
    if not s.get("up"):
        return None
    return {
        "tab": "marketplace",
        "stats": [_stat("mk_for_sale", s["for_sale"]), _stat("mk_new_today", s["new_today"]), _stat("mk_changes_today", s["changes_today"])],
    }


def _build_facts(tab: str) -> dict[str, Any] | None:
    if tab in ("market", "book", "compare", "available", "value"):
        s = _sold_facts()
    if tab == "market":
        return {"tab": tab, "stats": [_stat("sales", s["n_sales"]), _stat("money", s["total"], "money"), _stat("auctions", s["n_auctions"])], "date_from": s["date_from"], "date_to": s["date_to"]}
    if tab == "book":
        return {"tab": tab, "stats": [_stat("sales", s["n_sales"]), _stat("auctions", s["n_auctions"]), _stat("latest_sale", s["date_to"], "date")], "date_from": s["date_from"], "date_to": s["date_to"]}
    if tab == "available":
        k = s["unsold_kinds"]
        return {"tab": tab, "stats": [_stat("unsold", s["n_unsold"]), _stat("private", k.get("private", 0)), _stat("motorcycle", k.get("motorcycle", 0)), _stat("classic", k.get("classic", 0))]}
    if tab == "compare":
        full = sorted(y for y in s["by_year"] if y < int(s["date_to"][:4]))
        if len(full) >= 2:
            a, b = full[-2], full[-1]
            na, nb = s["by_year"][a], s["by_year"][b]
            return {"tab": tab, "stats": [_stat("year_sales", na, year=a), _stat("year_sales", nb, year=b), _stat("change", round(100.0 * (nb - na) / na, 1) if na else 0, "pct")]}
        return {"tab": tab, "stats": []}
    if tab == "value":
        m = _model_facts()
        return {"tab": tab, "stats": [_stat("trained_on", s["n_sales"]), _stat("holdout_n", m["holdout_n"]), _stat("holdout_medae", m["holdout_medae"], "money")]}
    if tab == "pattern":
        k = _strategy_kinds()
        return {"tab": tab, "stats": [_stat("stock_" + kind, int((k.get(kind) or {}).get("stock") or 0)) for kind in ("private", "classic", "motorcycle")]}
    if tab == "odesk":
        d = _desk()
        return {"tab": tab, "stats": [_stat("titled", d.get("stock_n")), _stat("grants", d.get("grant_n")), _stat("in_both", d.get("on_both"))], "date_from": d.get("grant_min"), "date_to": d.get("grant_max")}
    if tab == "books":
        a = _activity()
        return {
            "tab": tab,
            "stats": [_stat("transfers", a.get("transfer_n")), _stat("plates_moved", (a.get("overlap") or {}).get("transfer_keys")), _stat("moved_twice", a.get("repeat_keys"))],
            "date_from": a.get("transfer_min"),
            "date_to": a.get("transfer_max"),
        }
    if tab == "own":
        return {"tab": tab, "stats": [], "steps": ["evaluator", "committee", "dg", "company", "itc"]}
    return None


def page_card(tab: str) -> dict[str, Any] | None:
    facts = page_facts(tab)
    if not facts:
        return None
    return {"type": "page", **facts}


def warm() -> None:
    """The books take seconds to read once; pay that at startup, not on the first question."""
    for tab in ("market", "odesk", "books", "pattern", "available", "value", "compare", "book", "own"):
        try:
            page_facts(tab)
        except Exception:
            pass
    try:
        books(source="transfers", by="month")
    except Exception:
        pass
