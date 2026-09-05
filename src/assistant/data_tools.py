"""Read-only data tools. Facts only — never free-text answers."""

from __future__ import annotations

import json
from typing import Any

from ..clean import DATA_DIR
from ..predict import load_artifacts
from ..queries import QueryError, available_query, sold_query

SAMPLE_N = 10


def _sample_sold(view) -> list[dict[str, Any]]:
    rows = []
    for r in view.head(SAMPLE_N).itertuples():
        rows.append(
            {
                "plate_number": str(int(r.plate_number)),
                "plate_type": str(r.plate_type),
                "category_id": int(r.category_id),
                "sale_value": int(r.sale_value),
                "sale_date": str(r.sale_date.date()) if hasattr(r.sale_date, "date") else str(r.sale_date)[:10],
            }
        )
    return rows


def _sample_unsold(view) -> list[dict[str, Any]]:
    rows = []
    for r in view.head(SAMPLE_N).itertuples():
        rows.append(
            {
                "plate_number": str(int(r.plate_number)),
                "plate_type": str(r.plate_type),
                "category_id": int(r.category_id),
                "n_digits": int(r.n_digits),
            }
        )
    return rows


def count_unsold(
    *,
    plate_type: str = "private",
    digits: int | None = None,
    q: str | None = None,
    category_id: int | None = None,
) -> dict[str, Any]:
    _, _, inv = load_artifacts()
    view = available_query(
        inv,
        plate_type=plate_type,
        digits=digits,
        category_id=category_id,
        q=q or "",
    )
    return {"total": int(len(view)), "sample": _sample_unsold(view), "exact": True}


def count_sold(
    *,
    plate_type: str = "private",
    digits: int | None = None,
    q: str | None = None,
    auction: str | None = None,
    year: str | None = None,
    channel: str | None = None,
    pattern: str | None = None,
    sort: str | None = None,
    category_id: int | None = None,
) -> dict[str, Any]:
    _, sold, _ = load_artifacts()
    view = sold_query(
        sold,
        plate_type=plate_type,
        digits=digits,
        category_id=category_id,
        channel=channel or "",
        pattern=pattern or "",
        q=q or "",
        auction=auction or "",
        year=year or "",
        sort=sort or "date",
    )
    return {"total": int(len(view)), "sample": _sample_sold(view), "exact": True}


def meta() -> dict[str, Any]:
    path = DATA_DIR / "market.json"
    raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return {
        "date_min": raw.get("date_min"),
        "date_max": raw.get("date_max"),
        "n_sales": raw.get("n_sales"),
        "n_unsold": raw.get("n_unsold"),
    }


def run_data_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    clean = {k: v for k, v in args.items() if k != "name" and v is not None}
    try:
        if name == "data.count_unsold":
            return {"ok": True, "name": name, "result": count_unsold(**clean)}
        if name == "data.count_sold":
            return {"ok": True, "name": name, "result": count_sold(**clean)}
        if name == "data.meta":
            return {"ok": True, "name": name, "result": meta()}
        return {"ok": False, "name": name, "error": "unknown data tool"}
    except (QueryError, TypeError, ValueError) as exc:
        return {"ok": False, "name": name, "error": str(exc)}
