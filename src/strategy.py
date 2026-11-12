"""Auction lot sheet: unsold stock, historic mix, price model, target pack."""

from __future__ import annotations

import math
import threading
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from .clean import CATEGORY_TITLES
from .predict import (
    estimate_price,
    load_artifacts,
    price_trend,
)

KINDS = ("private", "classic", "motorcycle")
KIND_SET = {"all", *KINDS}
SHORTLIST_CAP = 250
THIN_SALES = 20
MIN_MID = 2000
MIN_TARGET = 50_000
MAX_TARGET = 500_000_000
MIN_LOTS = 8
MAX_LOTS = 200
MAX_SEED = 2_147_483_646
VALID_PATTERNS = ("palindrome", "repdigit", "round", "sequence", "paired", "alternating", "year", "run", "combination")
_PATTERN_RANK = ("combination", "repdigit", "round", "palindrome", "sequence", "paired", "alternating", "year", "run")

_TYPICAL: dict[tuple, int] | None = None
_TYPICAL_DIGITS: dict[tuple, int] | None = None


class StrategyError(ValueError):
    pass


def typical_sold_map() -> dict[tuple, int]:
    """Mean sold price by kind, length, and category. One pass, reused."""
    global _TYPICAL
    if _TYPICAL is None:
        _, sold, _ = load_artifacts()
        g = sold.groupby(["plate_type", "n_digits", "category_id"], dropna=False)["sale_value"].mean()
        out: dict[tuple, int] = {}
        for k, v in g.items():
            if pd.isna(v) or pd.isna(k[1]) or pd.isna(k[2]):
                continue
            out[(str(k[0]), int(k[1]), int(k[2]))] = int(round(float(v)))
        _TYPICAL = out
    return _TYPICAL


def typical_digits_map() -> dict[tuple, int]:
    global _TYPICAL_DIGITS
    if _TYPICAL_DIGITS is None:
        _, sold, _ = load_artifacts()
        g = sold.groupby(["plate_type", "n_digits"], dropna=False)["sale_value"].mean()
        out: dict[tuple, int] = {}
        for k, v in g.items():
            if pd.isna(v) or pd.isna(k[1]):
                continue
            out[(str(k[0]), int(k[1]))] = int(round(float(v)))
        _TYPICAL_DIGITS = out
    return _TYPICAL_DIGITS


def default_seed(month: int, n_lots: int, target_aed: int, day: int = 1) -> int:
    return int(
        (int(month) * 1_000_003 + int(day) * 10_007 + int(n_lots) * 97 + int(target_aed)) % 2_147_483_647
    )


def _parse_auction_date(auction_date: str | None, month: int | None) -> tuple[str, int, int]:
    if auction_date not in (None, ""):
        raw = str(auction_date).strip()[:10]
        try:
            d = date.fromisoformat(raw)
        except ValueError as exc:
            raise StrategyError("Auction date must be a real calendar date") from exc
        return d.isoformat(), d.month, d.day
    try:
        month_i = int(month)
    except (TypeError, ValueError) as exc:
        raise StrategyError("Auction date must be a real calendar date") from exc
    if month_i < 1 or month_i > 12:
        raise StrategyError("Auction date must be a real calendar date")
    today = date.today()
    day = min(today.day, 28)
    try:
        d = date(today.year, month_i, day)
    except ValueError:
        d = date(today.year, month_i, 1)
    return d.isoformat(), month_i, d.day


def parse_params(
    plate_type: str,
    month: int | None = None,
    target_aed: int | None = None,
    n_lots: int | None = None,
    seed: int | None = None,
    lang: str = "en",
    *,
    need_pack: bool = True,
    auction_date: str | None = None,
) -> dict[str, Any]:
    kind = str(plate_type or "all").strip().lower()
    if kind not in KIND_SET:
        raise StrategyError("Kind must be all, private, classic, or motorcycle")
    date_s, month_i, day_i = _parse_auction_date(auction_date, month)
    lang_s = "ar" if str(lang or "en").lower().startswith("ar") else "en"
    out: dict[str, Any] = {
        "plate_type": kind,
        "month": month_i,
        "day": day_i,
        "auction_date": date_s,
        "lang": lang_s,
    }
    if not need_pack:
        return out
    try:
        target_i = int(target_aed)
        lots_i = int(n_lots)
    except (TypeError, ValueError) as exc:
        raise StrategyError("Target and plate count must be whole numbers") from exc
    if target_i < MIN_TARGET or target_i > MAX_TARGET:
        raise StrategyError(f"Target must be {MIN_TARGET:,} to {MAX_TARGET:,} dirhams")
    if lots_i < MIN_LOTS or lots_i > MAX_LOTS:
        raise StrategyError(f"Plate count must be {MIN_LOTS} to {MAX_LOTS}")
    seed_i: int | None
    if seed is None or seed == "":
        seed_i = default_seed(month_i, lots_i, target_i, day_i)
    else:
        try:
            seed_i = int(seed)
        except (TypeError, ValueError) as exc:
            raise StrategyError("Seed must be a whole number") from exc
        if seed_i < 0 or seed_i > MAX_SEED:
            raise StrategyError("Seed is out of range")
    out.update({"target_aed": target_i, "n_lots": lots_i, "seed": seed_i})
    return out


def _pool(inv: pd.DataFrame, plate_type: str) -> pd.DataFrame:
    view = inv[(inv["available_for_sale"] == 1) & (inv["transferable"] == 1)]
    if plate_type != "all":
        view = view[view["plate_type"] == plate_type]
    return view.copy()


def _parse_prefer(raw: Any) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, str):
        items = raw.split(",")
    else:
        items = list(raw)
    out: list[str] = []
    for item in items:
        pat = str(item or "").strip().lower()
        if pat in VALID_PATTERNS and pat not in out:
            out.append(pat)
    return out


def _parse_kind_mix(raw: Any, n_lots: int) -> dict[str, int] | None:
    if not raw or not isinstance(raw, dict):
        return None
    mix: dict[str, int] = {}
    total = 0
    any_set = False
    for kind in KINDS:
        val = raw.get(kind)
        if val in (None, ""):
            mix[kind] = 0
            continue
        any_set = True
        try:
            n = int(val)
        except (TypeError, ValueError) as exc:
            raise StrategyError("Kind split must be whole numbers") from exc
        if n < 0:
            raise StrategyError("Kind split cannot be negative")
        mix[kind] = n
        total += n
    if not any_set:
        return None
    if total != int(n_lots):
        raise StrategyError(f"Kind split must add up to {n_lots} plates")
    return mix


def _max_run(s: str) -> int:
    best = run = 1
    for i in range(1, len(s)):
        if s[i] == s[i - 1]:
            run += 1
            best = max(best, run)
        else:
            run = 1
    return best if s else 0


def _row_plate_s(row: dict[str, Any] | pd.Series) -> str:
    raw = row.get("plate_number")
    try:
        s = str(int(raw))
    except (TypeError, ValueError):
        s = str(raw or "")
    try:
        n = int(row.get("n_digits") or 0)
    except (TypeError, ValueError):
        n = 0
    if n > len(s) and s.isdigit():
        return s.zfill(n)
    return s


def _pattern_hits(plate_s: str) -> set[str]:
    from src.mulkiya.words import plate_combo

    s = str(plate_s)
    hits: set[str] = set()
    if plate_combo(s):
        hits.add("combination")
    if s and len(set(s)) == 1:
        hits.add("repdigit")
    if len(s) >= 3 and s == s[::-1]:
        hits.add("palindrome")
    stripped = s.rstrip("0")
    if len(s) - len(stripped or "") >= 3:
        hits.add("round")
    if len(s) >= 3 and s.isdigit():
        digits = [int(c) for c in s]
        diffs = [digits[i + 1] - digits[i] for i in range(len(digits) - 1)]
        if diffs and (all(d == 1 for d in diffs) or all(d == -1 for d in diffs)):
            hits.add("sequence")
    if len(s) == 4:
        a, b, c, d = s[0], s[1], s[2], s[3]
        if a == b and c == d and a != c:
            hits.add("paired")
        if a == c and b == d and a != b:
            hits.add("alternating")
        if s.isdigit() and 1950 <= int(s) <= 2030:
            hits.add("year")
    if _max_run(s) >= 3:
        hits.add("run")
    return hits


def _primary_pattern(hits: set[str], prefer: list[str] | None = None) -> str | None:
    order: list[str] = []
    for pat in list(prefer or []) + list(_PATTERN_RANK):
        if pat and pat != "any" and pat not in order:
            order.append(pat)
    for pat in order:
        if pat in hits:
            return pat
    return None


def _pattern_flags(plate_s: str, prefer: list[str] | None = None) -> dict[str, bool]:
    hits = _pattern_hits(plate_s)
    primary = _primary_pattern(hits, prefer)
    return {pat: pat == primary for pat in VALID_PATTERNS}


def _apply_kind_mix(
    quotas: dict[tuple[str, int], int],
    kind_mix: dict[str, int] | None,
    candidates: pd.DataFrame,
) -> dict[tuple[str, int], int]:
    if not kind_mix:
        return quotas
    out: dict[tuple[str, int], int] = {}
    for kind, n in kind_mix.items():
        if n <= 0:
            continue
        kind_q = {k: v for k, v in quotas.items() if k[0] == kind and v > 0}
        if not kind_q and not candidates.empty:
            lens = candidates.loc[candidates["plate_type"] == kind, "n_digits"]
            if not lens.empty:
                kind_q = {(kind, int(d)): 1 for d in sorted(set(lens.astype(int)))}
        if not kind_q:
            out[(kind, 5)] = n
            continue
        total = float(sum(kind_q.values())) or 1.0
        shares = {k: float(v) / total for k, v in kind_q.items()}
        out.update(_largest_remainder(shares, n))
    return out or quotas


def _cheap_score(pool: pd.DataFrame, seed: int, prefer: list[str] | None = None) -> pd.DataFrame:
    num = pool["plate_number"].astype("int64")
    s = num.astype(str)
    n_digits = pool["n_digits"].astype(int)
    rep = pool["is_repdigit"].fillna(0).astype(int)
    pal = (s == s.str[::-1]).astype(int)
    stripped = s.str.rstrip("0")
    trailing = (s.str.len() - stripped.str.len()).fillna(0).astype(int)
    trailing = trailing.clip(lower=0)
    ptype = pool["plate_type"].astype(str)
    cheap_premium = (
        (n_digits <= 4)
        | (ptype == "classic")
        | (rep == 1)
        | (trailing >= 3)
        | ((pal == 1) & (n_digits == 5))
    )
    score = (
        (6 - n_digits) * 100
        + 80 * rep
        + 40 * ((pal == 1) & (rep != 1)).astype(int)
        + 12 * trailing.clip(upper=4)
        + 20 * (ptype == "classic").astype(int)
        + 15 * ((ptype == "motorcycle") & (n_digits <= 3)).astype(int)
        - 100 * ((n_digits == 5) & (~cheap_premium)).astype(int)
    )
    if prefer:
        want = set(prefer)
        boost = s.map(lambda x: 250 if (_pattern_hits(x) & want) else 0)
        score = score + boost
    out = pool.copy()
    out["plate_s"] = s
    out["cheap_score"] = score.astype(int)
    rng = np.random.default_rng(int(seed))
    out["tie_break"] = rng.random(len(out))
    return out


def _shortlist(scored: pd.DataFrame) -> pd.DataFrame:
    if scored.empty:
        return scored
    parts = []
    for _, g in scored.groupby(["plate_type", "n_digits"], sort=False):
        g = g.sort_values(["cheap_score", "tie_break"], ascending=[False, True])
        parts.append(g.head(SHORTLIST_CAP))
    return pd.concat(parts, ignore_index=True)


def _trim_for_pricing(
    short: pd.DataFrame,
    quotas: dict[tuple[str, int], int],
    n_lots: int,
    prefer: list[str] | None = None,
) -> pd.DataFrame:
    """Keep enough plates per mix bucket to fill seats and swap. Do not Estimate the whole shortlist.

    With asked-for patterns the score order runs premium to plain (a repdigit before a plain palindrome),
    so taking its head would price only the dearest matches and the list could never come down to the
    target. A spread along that order is priced instead, plus a few plain plates per bucket as backup."""
    if short.empty:
        return short
    reserve = max(8, (int(n_lots) + 3) // 4)
    want = {p for p in (prefer or []) if p and p != "any"}
    if want:
        order = ["cheap_score", "tie_break"]
        hit = short["plate_s"].map(lambda s: bool(_pattern_hits(s) & want))
        seats: dict[str, int] = {}
        for (ptype, _digits), q in quotas.items():
            seats[str(ptype)] = seats.get(str(ptype), 0) + int(q)
        parts = []
        thin: set[str] = {k for k, n in seats.items() if n > 0}
        # Per kind, so a fixed split (say 10 motorcycles) has motorcycle matches priced, not just privates.
        for ptype, g in short[hit].groupby("plate_type", sort=False):
            need = seats.get(str(ptype), 0) + reserve
            size = need + need // 2
            ordered = g.sort_values(order, ascending=[False, True])
            if len(ordered) > size:
                at = np.unique(np.linspace(0, len(ordered) - 1, num=size).round().astype(int))
                ordered = ordered.iloc[at]
            if len(ordered) >= need:
                thin.discard(str(ptype))
            parts.append(ordered)
        # Plain plates as backup: a few per bucket, the usual amount where the matches run short.
        for (ptype, digits), g in short[~hit].groupby(["plate_type", "n_digits"], sort=False):
            quota = int(quotas.get((str(ptype), int(digits)), 0))
            if quota <= 0:
                continue
            keep = max(quota + reserve, quota * 2, reserve) if str(ptype) in thin else reserve
            parts.append(g.sort_values(order, ascending=[False, True]).head(keep))
        if not parts:
            return short.iloc[0:0]
        both = pd.concat(parts, ignore_index=True)
        return both.drop_duplicates(subset=["plate_type", "plate_number", "category_id"]).reset_index(drop=True)
    parts = []
    for (ptype, digits), g in short.groupby(["plate_type", "n_digits"], sort=False):
        quota = int(quotas.get((str(ptype), int(digits)), 0))
        keep = min(len(g), max(quota + reserve, quota * 2, reserve))
        g = g.sort_values(["cheap_score", "tie_break"], ascending=[False, True])
        parts.append(g.head(keep))
    if not parts:
        return short.iloc[0:0]
    return pd.concat(parts, ignore_index=True)


def _price_shortlist(short: pd.DataFrame, on_stage: Any | None = None) -> pd.DataFrame:
    art, sold, inv = load_artifacts()
    rows: list[dict[str, Any]] = []
    total = int(len(short))
    for i, r in enumerate(short.itertuples(index=False), start=1):
        ptype = str(r.plate_type)
        digits = int(r.n_digits)
        cat = int(r.category_id)
        n = int(r.plate_number)
        priced = estimate_price(n, ptype, cat, art=art, sold=sold, inv=inv)
        mid = int(priced["mid"])
        if mid >= MIN_MID:
            rows.append(
                {
                    "uid": f"{ptype}:{n}:{cat}",
                    "plate_number": n,
                    "plate_type": ptype,
                    "category_id": cat,
                    "n_digits": digits,
                    "mid": mid,
                    "premium": bool(priced["premium"]),
                    "cheap_score": int(r.cheap_score),
                    "tie_break": float(r.tie_break),
                    "feats": priced["feats"],
                }
            )
        if on_stage and (i == 1 or i == total or i % 4 == 0):
            on_stage({"stage": "price", "done": i, "of": total, "plate": n, "kind": ptype})
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def _wanted(row: dict[str, Any], want: set[str]) -> bool:
    return bool(want) and bool(_pattern_hits(_row_plate_s(row)) & want)


def _optimize(
    packed: pd.DataFrame,
    priced: pd.DataFrame,
    target: int,
    lock_kind: bool = False,
    prefer: list[str] | None = None,
) -> pd.DataFrame:
    """Swap lots so the mid total sits nearer the sales target, keeping mix when we can.

    A plate with an asked-for pattern is never swapped out for one without it: the patterns are the
    user's instruction, the target is a goal the list may miss."""
    if packed.empty or priced.empty:
        return packed
    chosen = packed.to_dict("records")
    used = {r["uid"] for r in chosen}
    unused = [r for r in priced.to_dict("records") if r["uid"] not in used]
    want = {p for p in (prefer or []) if p and p != "any"}
    if want:
        for r in chosen:
            r["_want"] = _wanted(r, want)
        for r in unused:
            r["_want"] = _wanted(r, want)
    target_i = int(target)
    close = max(25_000, int(target_i * 0.015))

    def tot() -> int:
        return int(sum(int(r["mid"]) for r in chosen))

    for _ in range(160):
        cur = tot()
        gap = abs(target_i - cur)
        if not unused or gap <= close:
            break
        best: tuple[tuple[int, int, int], int, int] | None = None
        for i, a in enumerate(chosen):
            for j, b in enumerate(unused):
                if lock_kind and a["plate_type"] != b["plate_type"]:
                    continue
                if want and a.get("_want") and not b.get("_want"):
                    continue
                new = cur - int(a["mid"]) + int(b["mid"])
                new_gap = abs(target_i - new)
                if new_gap >= gap:
                    continue
                same_kind = int(a["plate_type"] == b["plate_type"])
                same_len = int(int(a["n_digits"]) == int(b["n_digits"]))
                score = (same_kind, same_len, -new_gap)
                if best is None or score > best[0]:
                    best = (score, i, j)
        if best is None:
            break
        _, i, j = best
        chosen[i], unused[j] = unused[j], chosen[i]
    out = pd.DataFrame(chosen)
    if "_want" in out.columns:
        out = out.drop(columns=["_want"])
    return out


def _filter_sold(sold: pd.DataFrame, plate_type: str, month: int | None) -> pd.DataFrame:
    view = sold
    if month is not None:
        view = view[view["sale_date"].dt.month == int(month)]
    if plate_type != "all":
        view = view[view["plate_type"] == plate_type]
    return view


def historic_hint(month: int | None = None, plate_type: str = "all", auction_date: str | None = None) -> dict[str, Any]:
    params = parse_params(plate_type, month, auction_date=auction_date, need_pack=False)
    _, sold, _ = load_artifacts()
    slice_ = _filter_sold(sold, params["plate_type"], params["month"])
    n = int(len(slice_))
    avg = 0
    n_auctions = 0
    by_year: list[dict[str, Any]] = []
    if n:
        m = slice_["sale_value"].mean()
        avg = int(round(float(m))) if pd.notna(m) else 0
        if "auction_number" in slice_.columns:
            n_auctions = int(slice_["auction_number"].nunique())
        for year, g in slice_.groupby(slice_["sale_date"].dt.year):
            by_year.append(
                {
                    "year": int(year),
                    "n": int(len(g)),
                    "mean": int(round(float(g["sale_value"].mean()))),
                    "total": int(g["sale_value"].sum()),
                    "n_auctions": int(g["auction_number"].nunique()) if "auction_number" in g.columns else 0,
                }
            )
        by_year.sort(key=lambda r: r["year"], reverse=True)
    return {
        "by_year": by_year,
        "month": params["month"],
        "auction_date": params["auction_date"],
        "plate_type": params["plate_type"],
        "n_sales": n,
        "mean": avg,
        "median": avg,
        "n_auctions": n_auctions,
        "thin": n < THIN_SALES,
    }


_CTX: dict[str, Any] = {}
_CTX_LOCK = threading.Lock()


def _ctx_base() -> dict[str, Any]:
    """Pattern masks over the saleable stock and the sold book, built once per loaded file set.

    Patterns use the builder's own test (_pattern_hits), so a count on the page is what the builder can draw on."""
    _, sold, inv = load_artifacts()
    key = (id(inv), len(inv), id(sold), len(sold))
    if _CTX.get("key") == key:
        return _CTX["base"]
    with _CTX_LOCK:
        if _CTX.get("key") == key:
            return _CTX["base"]
        return _ctx_build(key, sold, inv)


def _ctx_build(key: tuple, sold: pd.DataFrame, inv: pd.DataFrame) -> dict[str, Any]:
    pool = _pool(inv, "all")
    stock_hits = pool["plate_number"].astype("int64").astype(str).map(_pattern_hits)
    sold_hits = sold["plate_number"].astype("int64").astype(str).map(_pattern_hits)
    base = {
        "stock_kind": pool["plate_type"].astype(str).to_numpy(),
        "stock_masks": {p: stock_hits.map(lambda h, p=p: p in h).to_numpy() for p in VALID_PATTERNS},
        "sold": sold,
        "sold_kind": sold["plate_type"].astype(str).to_numpy(),
        "sold_masks": {p: sold_hits.map(lambda h, p=p: p in h).to_numpy() for p in VALID_PATTERNS},
    }
    _CTX.update(key=key, base=base)
    return base


def _mean(values: pd.Series) -> int | None:
    """Average sale, the figure the rest of the desk quotes (saleAvg prefers the mean)."""
    if values.empty:
        return None
    m = values.mean()
    return int(round(float(m))) if pd.notna(m) else None


def strategy_context(plate_type: str = "all", prefer: Any = None) -> dict[str, Any]:
    """What each step of the wizard decides on, honestly labeled, for every kind at once:

    kinds              - saleable stock, sales in the last 12 months of the sold book, their average
    by_kind[k].patterns - stock of kind k with the pattern, sales on file with it, their average
    by_kind[k].picked   - the chosen patterns together: stock that matches any of them, and their sales
    by_kind[k].auctions - the latest auction nights for kind k (lots sold and money), newest first
    """
    kind = str(plate_type or "all").strip().lower()
    if kind not in KIND_SET:
        raise StrategyError("Kind must be all, private, classic, or motorcycle")
    out: dict[str, Any] = {}
    by_kind: dict[str, Any] = {}
    for k in ("all", *KINDS):
        one = _kind_context(k, prefer)
        by_kind[k] = {"patterns": one["patterns"], "picked": one["picked"], "auctions": one["auctions"]}
        out = one
    return {
        "plate_type": kind,
        "as_of": out["as_of"],
        "since": out["since"],
        "kinds": out["kinds"],
        "by_kind": by_kind,
    }


def _kind_context(kind: str, prefer: Any) -> dict[str, Any]:
    from .dashboard import auction_catalog

    want = [p for p in _parse_prefer(prefer) if p in VALID_PATTERNS]
    base = _ctx_base()
    sold = base["sold"]
    last = pd.Timestamp(sold["sale_date"].max())
    start = last - pd.DateOffset(months=12)
    recent = (sold["sale_date"] > start).to_numpy()
    values = sold["sale_value"]

    def kind_mask(arr, k):
        return arr == k if k != "all" else np.ones(len(arr), dtype=bool)

    kinds: dict[str, Any] = {}
    for k in ("all", *KINDS):
        sm = kind_mask(base["sold_kind"], k) & recent
        kinds[k] = {
            "stock": int(kind_mask(base["stock_kind"], k).sum()),
            "sold_12m": int(sm.sum()),
            "avg_12m": _mean(values[sm]),
        }
    stock_k = kind_mask(base["stock_kind"], kind)
    sold_k = kind_mask(base["sold_kind"], kind)
    patterns: dict[str, Any] = {}
    for p in VALID_PATTERNS:
        sm = base["sold_masks"][p] & sold_k
        patterns[p] = {
            "stock": int((base["stock_masks"][p] & stock_k).sum()),
            "sold": int(sm.sum()),
            "avg": _mean(values[sm]),
        }
    picked = None
    if want:
        any_stock = np.zeros(len(stock_k), dtype=bool)
        any_sold = np.zeros(len(sold_k), dtype=bool)
        for p in want:
            any_stock |= base["stock_masks"][p]
            any_sold |= base["sold_masks"][p]
        sm = any_sold & sold_k
        picked = {
            "patterns": want,
            "stock": int((any_stock & stock_k).sum()),
            # Per kind too: with a fixed split each kind's seats can only take that kind's matches.
            "stock_by_kind": {k: int((any_stock & (base["stock_kind"] == k)).sum()) for k in KINDS},
            "sold": int(sm.sum()),
            "avg": _mean(values[sm]),
        }
    nights_cache = base.setdefault("nights", {})
    if kind not in nights_cache:
        nights_cache[kind] = [
            {
                "auction_number": int(r.get("auction_number") or 0),
                "date": r.get("date"),
                "n": int(r.get("n") or 0),
                "total": int(r.get("total") or 0),
                "avg": int(r.get("mean") or 0),
            }
            for r in auction_catalog(kind)[:6]
        ]
    nights = nights_cache[kind]
    return {
        "plate_type": kind,
        "as_of": str(last.date()),
        "since": str((start + pd.Timedelta(days=1)).date()),
        "kinds": kinds,
        "patterns": patterns,
        "picked": picked,
        "auctions": nights,
    }


def _bucket_shares(sold_view: pd.DataFrame) -> dict[tuple[str, int], float]:
    if sold_view.empty:
        return {}
    counts = sold_view.groupby(["plate_type", "n_digits"]).size()
    total = float(counts.sum()) or 1.0
    return {(str(a), int(b)): float(c) / total for (a, b), c in counts.items()}


def _largest_remainder(shares: dict[tuple[str, int], float], n_lots: int) -> dict[tuple[str, int], int]:
    if not shares or n_lots <= 0:
        return {}
    keys = list(shares.keys())
    raw = {k: shares[k] * n_lots for k in keys}
    q = {k: int(math.floor(raw[k])) for k in keys}
    leftover = n_lots - sum(q.values())
    order = sorted(keys, key=lambda k: (raw[k] - q[k], k[0], k[1]), reverse=True)
    # Round the buckets as often as needed: with all-zero shares the leftover can exceed the bucket count.
    i = 0
    while leftover > 0 and order:
        q[order[i % len(order)]] += 1
        leftover -= 1
        i += 1
    return q


def _quotas_for(sold: pd.DataFrame, plate_type: str, month: int, n_lots: int, candidates: pd.DataFrame) -> tuple[dict[tuple[str, int], int], bool]:
    month_view = _filter_sold(sold, plate_type, month)
    used_all_year = len(month_view) < THIN_SALES
    mix_src = _filter_sold(sold, plate_type, None) if used_all_year else month_view
    shares = _bucket_shares(mix_src)
    if not shares and not candidates.empty:
        buckets = list(candidates.groupby(["plate_type", "n_digits"]).groups.keys())
        n = max(len(buckets), 1)
        shares = {(str(a), int(b)): 1.0 / n for a, b in buckets}
        used_all_year = True
    return _largest_remainder(shares, n_lots), used_all_year


def _pack(
    priced: pd.DataFrame,
    quotas: dict[tuple[str, int], int],
    n_lots: int,
    prefer: list[str] | None = None,
    lock_kind: bool = False,
    target: int | None = None,
) -> pd.DataFrame:
    if priced.empty or n_lots <= 0:
        return priced.iloc[0:0]
    ranked = priced.sort_values(["mid", "cheap_score", "tie_break"], ascending=[False, False, True])
    picked_idx: list[int] = []
    used: set[int] = set()
    want = [p for p in (prefer or []) if p and p != "any"]
    if want:
        if target:
            # Seat first the matches whose value is nearest what each lot has to bring in.
            per_lot = float(target) / float(n_lots)
            gap = (ranked["mid"].astype(float) - per_lot).abs()
            ranked = ranked.assign(_gap=gap).sort_values(["_gap", "cheap_score", "tie_break"], ascending=[True, False, True])
            ranked = ranked.drop(columns=["_gap"])
        return _pack_preferred(ranked, quotas, n_lots, want, lock_kind)
    if len(want) > 1:
        cap = max(1, math.ceil(n_lots / len(want)) + 1)
    elif not want:
        cap = max(4, math.ceil(n_lots / 6))
    else:
        cap = n_lots
    pat_counts: dict[str, int] = {}

    def primary_of(idx: int) -> str | None:
        return _primary_pattern(_pattern_hits(_row_plate_s(ranked.loc[idx])), want or None)

    def try_take(indices, *, use_cap: bool, limit: int | None = None) -> None:
        got = 0
        for idx in indices:
            if len(picked_idx) >= n_lots:
                return
            if limit is not None and got >= limit:
                return
            i = int(idx)
            if i in used:
                continue
            primary = primary_of(i)
            if use_cap and primary and pat_counts.get(primary, 0) >= cap:
                continue
            picked_idx.append(i)
            used.add(i)
            got += 1
            if primary:
                pat_counts[primary] = pat_counts.get(primary, 0) + 1

    for (ptype, digits), quota in quotas.items():
        if quota <= 0 or len(picked_idx) >= n_lots:
            continue
        bucket = ranked[(ranked["plate_type"] == ptype) & (ranked["n_digits"] == digits)]
        try_take(bucket.index, use_cap=True, limit=quota)
        got = 0
        for i in picked_idx:
            row = ranked.loc[i]
            if str(row["plate_type"]) == ptype and int(row["n_digits"]) == digits:
                got += 1
        if got < quota:
            try_take(bucket.index, use_cap=False, limit=quota - got)

    if lock_kind:
        # A fixed split is a promise per kind: a length bucket that ran dry hands its seats to the
        # same kind's other lengths before any other kind may take them.
        seats: dict[str, int] = {}
        for (ptype, _digits), q in quotas.items():
            seats[str(ptype)] = seats.get(str(ptype), 0) + int(q)
        for kind, n in seats.items():
            have = sum(1 for i in picked_idx if str(ranked.loc[i, "plate_type"]) == kind)
            if n - have <= 0:
                continue
            same = ranked[(ranked["plate_type"] == kind) & ~ranked.index.isin(used)]
            try_take(same.index, use_cap=True, limit=n - have)
            have = sum(1 for i in picked_idx if str(ranked.loc[i, "plate_type"]) == kind)
            if n - have > 0:
                same = ranked[(ranked["plate_type"] == kind) & ~ranked.index.isin(used)]
                try_take(same.index, use_cap=False, limit=n - have)
    if len(picked_idx) < n_lots:
        rest = ranked.loc[~ranked.index.isin(used)]
        try_take(rest.index, use_cap=True)
    if len(picked_idx) < n_lots:
        rest = ranked.loc[~ranked.index.isin(used)]
        try_take(rest.index, use_cap=False)

    if not picked_idx:
        return priced.iloc[0:0]
    return priced.loc[picked_idx].copy()


def _uid_series(df: pd.DataFrame) -> pd.Series:
    return (
        df["plate_type"].astype(str)
        + ":"
        + df["plate_number"].astype("int64").astype(str)
        + ":"
        + df["category_id"].astype("int64").astype(str)
    )


def _more_wanted(short: pd.DataFrame, already: pd.DataFrame, want: set[str], under: bool, k: int) -> pd.DataFrame:
    """Unpriced shortlist plates with an asked-for pattern, from the premium end when the list is under
    its target and from the plain end when it is over."""
    if short.empty or k <= 0:
        return short.iloc[0:0]
    hit = short["plate_s"].map(lambda s: bool(_pattern_hits(s) & want))
    pool = short[hit]
    if pool.empty:
        return pool
    have = set(_uid_series(already)) if not already.empty else set()
    pool = pool[~_uid_series(pool).isin(have)]
    return pool.sort_values(["cheap_score", "tie_break"], ascending=[not under, True]).head(int(k))


def _pack_preferred(
    ranked: pd.DataFrame,
    quotas: dict[tuple[str, int], int],
    n_lots: int,
    want: list[str],
    lock_kind: bool,
) -> pd.DataFrame:
    """The user named patterns: those plates take the seats first, then the rest.

    1. Each length bucket fills its share from plates with an asked-for pattern.
    2. Seats a bucket could not fill that way go to asked-for plates of other lengths
       (same kind when the user fixed a kind split).
    3. Only then plates without those patterns, buckets under their share first.
    With two or more patterns a soft cap keeps one from taking every seat while the others have stock."""
    want_set = set(want)
    cap = max(1, math.ceil(n_lots / len(want)) + 1) if len(want) > 1 else n_lots
    hits = {int(i): _pattern_hits(_row_plate_s(ranked.loc[i])) for i in ranked.index}
    primary = {i: _primary_pattern(h, want) for i, h in hits.items()}
    wanted = {i: bool(h & want_set) for i, h in hits.items()}
    ptype_of = {int(i): str(t) for i, t in ranked["plate_type"].items()}
    digits_of = {int(i): int(d) for i, d in ranked["n_digits"].items()}
    picked: list[int] = []
    used: set[int] = set()
    pat_counts: dict[str, int] = {}
    kind_seats: dict[str, int] | None = None
    if lock_kind:
        kind_seats = {}
        for (ptype, _digits), q in quotas.items():
            kind_seats[ptype] = kind_seats.get(ptype, 0) + int(q)
    kind_used: dict[str, int] = {}

    def bucket_count(ptype: str, digits: int) -> int:
        return sum(1 for i in picked if ptype_of[i] == ptype and digits_of[i] == digits)

    def take(indices, *, use_cap: bool, only_wanted: bool, limit: int | None = None, kind_limit: bool = False) -> None:
        got = 0
        for idx in indices:
            if len(picked) >= n_lots or (limit is not None and got >= limit):
                return
            i = int(idx)
            if i in used or (only_wanted and not wanted[i]):
                continue
            kind = ptype_of[i]
            if kind_limit and kind_seats is not None and kind_used.get(kind, 0) >= kind_seats.get(kind, 0):
                continue
            pat = primary[i]
            if use_cap and pat and pat_counts.get(pat, 0) >= cap:
                continue
            picked.append(i)
            used.add(i)
            got += 1
            kind_used[kind] = kind_used.get(kind, 0) + 1
            if pat:
                pat_counts[pat] = pat_counts.get(pat, 0) + 1

    buckets = {
        key: ranked[(ranked["plate_type"] == key[0]) & (ranked["n_digits"] == key[1])].index
        for key, q in quotas.items()
        if q > 0
    }
    for key, idx in buckets.items():
        take(idx, use_cap=True, only_wanted=True, limit=quotas[key])
        short = quotas[key] - bucket_count(*key)
        if short > 0:
            take(idx, use_cap=False, only_wanted=True, limit=short)
    take(ranked.index, use_cap=True, only_wanted=True, kind_limit=True)
    take(ranked.index, use_cap=False, only_wanted=True, kind_limit=True)
    for key, idx in buckets.items():
        short = quotas[key] - bucket_count(*key)
        if short > 0:
            take(idx, use_cap=True, only_wanted=False, limit=short, kind_limit=True)
            short = quotas[key] - bucket_count(*key)
            if short > 0:
                take(idx, use_cap=False, only_wanted=False, limit=short, kind_limit=True)
    take(ranked.index, use_cap=True, only_wanted=False, kind_limit=True)
    take(ranked.index, use_cap=False, only_wanted=False, kind_limit=True)
    # Last resort, a kind with no stock left: any plate rather than a short list.
    take(ranked.index, use_cap=False, only_wanted=False)
    if not picked:
        return ranked.iloc[0:0]
    return ranked.loc[picked].copy()


def _digits_phrase(n: int, ar: bool) -> str:
    if ar:
        if n == 1:
            return "خانة واحدة"
        if n == 2:
            return "خانتان"
        if 3 <= n <= 10:
            return f"{n} خانات"
        return f"{n} خانة"
    if n == 1:
        return "1 digit"
    return f"{n} digits"


def _pattern_tag(feats: dict, ar: bool) -> str | None:
    from src.mulkiya.words import plate_combo

    combo = plate_combo(str(feats.get("plate_display") or ""))
    if combo:
        return f"رقم ذو معنى: {combo['word']}" if ar else f"Meaningful number: {combo['word']}"
    n = int(feats.get("n_digits") or 0)
    sig = str(feats.get("signature") or "")
    if feats.get("is_repdigit") and n >= 2:
        return f"كل الخانات واحدة ({sig or 'XXX'})" if ar else f"Every digit the same ({sig or 'XXX'})"
    if feats.get("is_palindrome") and n >= 3:
        mask = sig or ("XYYX" if n == 4 else "XYX")
        return f"يُقرأ طرداً وعكساً ({mask})" if ar else f"Reads the same both ways ({mask})"
    if int(feats.get("trailing_zeros") or 0) >= 3:
        return f"رقم دائري ({sig or 'X000'})" if ar else f"Round number ({sig or 'X000'})"
    if feats.get("is_aabb"):
        mask = sig or "XXYY"
        return f"أزواج ({mask})" if ar else f"Paired ({mask})"
    if feats.get("is_abab"):
        mask = sig or "XYXY"
        return f"تبادل ({mask})" if ar else f"Alternating ({mask})"
    if feats.get("is_ascending") or feats.get("is_descending"):
        return "تسلسل (1234)" if ar else "Sequence (1234)"
    if feats.get("is_year"):
        return "يشبه سنة" if ar else "Looks like a year"
    if int(feats.get("max_run") or 0) >= 3:
        return f"تكرار متتالٍ ({sig or 'XXXY'})" if ar else f"Run of identical digits ({sig or 'XXXY'})"
    return None


def _why(row: pd.Series, lang: str) -> str:
    ar = lang == "ar"
    feats = row["feats"]
    n = int(row["n_digits"])
    tags: list[str] = []
    if n <= 3:
        tags.append(_digits_phrase(n, ar))
    pat = _pattern_tag(feats, ar)
    if pat:
        tags.append(pat)
    if not bool(row["premium"]):
        tags.append("لوحة عامة، سعر المزاد العادي" if ar else "General lot, ordinary auction price")
    if not tags:
        tags.append("بلا نمط خاص" if ar else "No special pattern")
    return " · ".join(tags)


def _kind_label(plate_type: str, ar: bool) -> str:
    if plate_type == "classic":
        return "كلاسيك" if ar else "Classic"
    if plate_type == "motorcycle":
        return "دراجة نارية" if ar else "Motorcycle"
    return "خصوصي" if ar else "Private"


def _empty_plan(params: dict[str, Any], historic: dict[str, Any], used_all_year: bool) -> dict[str, Any]:
    return {
        "plate_type": params["plate_type"],
        "month": params["month"],
        "auction_date": params.get("auction_date"),
        "target_aed": params["target_aed"],
        "n_lots": params["n_lots"],
        "seed": params["seed"],
        "lang": params["lang"],
        "mid_total": 0,
        "shortfall": True,
        "historic": {**historic, "used_all_year_mix": used_all_year},
        "mix": [],
        "rows": [],
    }


def plan_lots(
    plate_type: str,
    month: int | None,
    target_aed: int,
    n_lots: int,
    seed: int | None = None,
    lang: str = "en",
    auction_date: str | None = None,
    kind_mix: dict[str, int] | None = None,
    prefer_patterns: list[str] | None = None,
    on_stage: Any | None = None,
    exclude: list[str] | None = None,
) -> dict[str, Any]:
    def note(stage: str, **extra: Any) -> None:
        if on_stage:
            on_stage({"stage": stage, **extra})

    params = parse_params(
        plate_type,
        month,
        target_aed,
        n_lots,
        seed,
        lang,
        need_pack=True,
        auction_date=auction_date,
    )
    prefer = _parse_prefer(prefer_patterns)
    kind_split = _parse_kind_mix(kind_mix, params["n_lots"])
    note("stock")
    _, sold, inv = load_artifacts()
    historic = historic_hint(params["month"], params["plate_type"], params["auction_date"])
    pool = _pool(inv, params["plate_type"])
    # Plates the user removed from an earlier list stay off; their seats go to other plates.
    skip = {str(x).strip() for x in (exclude or []) if str(x).strip()}
    if skip and not pool.empty:
        uid = pool["plate_type"].astype(str) + ":" + pool["plate_number"].astype(int).astype(str) + ":" + pool["category_id"].astype(int).astype(str)
        pool = pool[~uid.isin(skip)]
    note("stock", n=int(len(pool)))
    if pool.empty:
        return _empty_plan(params, historic, True)
    scored = _cheap_score(pool, params["seed"], prefer)
    note("score", n=int(len(scored)))
    short = _shortlist(scored)
    note("shortlist", n=int(len(short)))
    quotas, used_all_year = _quotas_for(sold, params["plate_type"], params["month"], params["n_lots"], short)
    quotas = _apply_kind_mix(quotas, kind_split, short)
    note("mix")
    to_price = _trim_for_pricing(short, quotas, params["n_lots"], prefer)
    priced = _price_shortlist(to_price, on_stage=on_stage)
    note("price", done=int(len(to_price)), of=int(len(to_price)))
    packed = _pack(priced, quotas, params["n_lots"], prefer, lock_kind=bool(kind_split), target=params["target_aed"])
    packed = _optimize(packed, priced, params["target_aed"], lock_kind=bool(kind_split), prefer=prefer)
    want_set = {p for p in prefer if p and p != "any"}
    if want_set and not packed.empty:
        total = int(packed["mid"].sum())
        target_i = int(params["target_aed"])
        if abs(total - target_i) > max(25_000, int(target_i * 0.10)):
            # Far off with the patterns kept: price more matches from the side that moves the total
            # toward the target (premium when under, plain when over), then swap again.
            k = int(params["n_lots"]) + max(8, (int(params["n_lots"]) + 3) // 4)
            more = _more_wanted(short, to_price, want_set, under=total < target_i, k=k)
            if not more.empty:
                base_n = int(len(to_price))

                def on_more(ev: dict[str, Any]) -> None:
                    if on_stage and ev.get("stage") == "price":
                        on_stage({**ev, "done": base_n + int(ev.get("done", 0)), "of": base_n + int(ev.get("of", 0))})

                extra = _price_shortlist(more, on_stage=on_more if on_stage else None)
                if not extra.empty:
                    priced = pd.concat([priced, extra], ignore_index=True).drop_duplicates(subset=["uid"]).reset_index(drop=True)
                    packed = _optimize(packed, priced, target_i, lock_kind=bool(kind_split), prefer=prefer)
    if packed.empty:
        return _empty_plan(params, historic, used_all_year)
    packed = packed.sort_values("mid", ascending=False)
    note("pack", n=int(len(packed)))
    rows = []
    total = int(len(packed))
    for i, (_, row) in enumerate(packed.iterrows(), start=1):
        rows.append(
            {
                "plate_number": str(int(row["plate_number"])),
                "plate_type": str(row["plate_type"]),
                "category_id": int(row["category_id"]),
                "n_digits": int(row["n_digits"]),
                "mid": int(row["mid"]),
                "why": _why(row, params["lang"]),
                "premium": bool(row["premium"]),
                "patterns": _pattern_flags(_row_plate_s(row), prefer),
                "trend": price_trend(
                    str(row["plate_type"]),
                    int(row["n_digits"]),
                    int(row["category_id"]),
                    premium=bool(row["premium"]),
                    feats=row.get("feats") if isinstance(row.get("feats"), dict) else None,
                ),
            }
        )
        if on_stage and (i == 1 or i == total or i % 2 == 0):
            on_stage(
                {
                    "stage": "trend",
                    "done": i,
                    "of": total,
                    "plate": int(row["plate_number"]),
                    "kind": str(row["plate_type"]),
                }
            )
    mix_map: dict[tuple[str, int], dict[str, int]] = {}
    for r in rows:
        key = (r["plate_type"], r["n_digits"])
        slot = mix_map.setdefault(key, {"n": 0, "mid": 0})
        slot["n"] += 1
        slot["mid"] += r["mid"]
    mix = [
        {
            "plate_type": a,
            "n_digits": b,
            "n": v["n"],
            "mid": v["mid"],
        }
        for (a, b), v in sorted(mix_map.items(), key=lambda kv: (kv[0][0], kv[0][1]))
    ]
    mid_total = int(sum(r["mid"] for r in rows))
    want = {p for p in prefer if p and p != "any"}
    prefer_hits = sum(1 for r in rows if want and (_pattern_hits(_row_plate_s(r)) & want)) if want else None
    prefer_stock = None
    if want and prefer_hits is not None and prefer_hits < len(rows):
        # Short of matches: say how many the stock holds, so "only 33 of 40" has its reason next to it.
        plate_s = pool["plate_number"].astype("int64").astype(str)
        prefer_stock = int(plate_s.map(lambda s: bool(_pattern_hits(s) & want)).sum())
    return {
        "plate_type": params["plate_type"],
        "month": params["month"],
        "auction_date": params["auction_date"],
        "target_aed": params["target_aed"],
        "n_lots": params["n_lots"],
        "seed": params["seed"],
        "lang": params["lang"],
        "kind_mix": kind_split,
        "prefer_patterns": prefer,
        # How many lots carry an asked-for pattern; the window says it when it is not all of them.
        "prefer_hits": prefer_hits,
        "prefer_stock": prefer_stock,
        "mid_total": mid_total,
        "shortfall": mid_total < params["target_aed"],
        "overshoot": mid_total > int(params["target_aed"] * 1.12),
        "historic": {
            "n_sales": historic["n_sales"],
            "mean": historic.get("mean", historic.get("median")),
            "median": historic.get("mean", historic.get("median")),
            "n_auctions": historic["n_auctions"],
            "thin": historic["thin"],
            "used_all_year_mix": used_all_year,
        },
        "mix": mix,
        "rows": rows,
    }


def _trend_basis_csv(tr: dict[str, Any], n_digits: int, plate_type: str, ar: bool) -> str:
    del n_digits, plate_type
    if not tr:
        return ""
    if tr.get("reason") == "general":
        return "لا مسار في ملف المزاد المميز" if ar else "No path in the premium file"
    n_r = int(tr.get("n_recent") or 0)
    n_p = int(tr.get("n_prior") or 0)
    if str(tr.get("direction") or "unclear") == "unclear":
        counts = f"غير كافٍ ({n_r} مقابل {n_p})" if ar else f"not enough ({n_r} vs {n_p})"
    else:
        counts = f"{n_r} مقابل {n_p} عملية بيع" if ar else f"{n_r} vs {n_p} sales"
    scope = str(tr.get("scope") or "pattern")
    if scope == "family":
        head = "مجموعة أنماط أوسع" if ar else "Wider patterned set"
        return f"{head} · {counts}"
    if scope == "signature":
        sig = str(tr.get("signature") or "")
        head = f"قالب {sig}" if ar else f"Template {sig}"
        return f"{head} · {counts}"
    return counts


_KIND_RANK = {"private": 0, "classic": 1, "motorcycle": 2}
_PAT_LABEL_EN = {
    "palindrome": "Palindrome (XYYX)",
    "repdigit": "Same digits (XXX)",
    "round": "Round (X000)",
    "sequence": "Sequence (1234)",
    "paired": "Paired (XXYY)",
    "alternating": "Alternating (XYXY)",
    "year": "Year",
    "run": "Run (XXXY)",
    "combination": "Meaningful numbers",
}
_PAT_LABEL_AR = {
    "palindrome": "طردي عكسي (XYYX)",
    "repdigit": "متماثل (XXX)",
    "round": "دائري (X000)",
    "sequence": "تسلسل (1234)",
    "paired": "أزواج (XXYY)",
    "alternating": "تبادل (XYXY)",
    "year": "سنة",
    "run": "تكرار (XXXY)",
    "combination": "أرقام ذات معنى",
}


def _catalog_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        rows,
        key=lambda r: (
            _KIND_RANK.get(str(r.get("plate_type")), 3),
            int(r.get("category_id") or 0),
            int(r.get("plate_number") or 0),
        ),
    )


def export_csv(payload: dict[str, Any]) -> tuple[str, str]:
    ar = payload.get("lang") == "ar"
    yes = "نعم" if ar else "YES"
    no = "لا" if ar else "NO"
    labels = _PAT_LABEL_AR if ar else _PAT_LABEL_EN

    def cell(value: Any) -> str:
        text = "" if value is None else str(value)
        if any(ch in text for ch in ",\"\n\r"):
            return '"' + text.replace('"', '""') + '"'
        return text

    def yn(flag: bool) -> str:
        return yes if flag else no

    rows = _catalog_rows(list(payload.get("rows") or []))
    mid_total = int(payload.get("mid_total") or sum(int(r.get("mid") or 0) for r in rows))
    header = [
        "رقم" if ar else "Lot",
        "اللوحة" if ar else "Plate",
        "النوع" if ar else "Kind",
        "الفئة" if ar else "Category",
        "الخانات" if ar else "Digits",
        "القيمة التقديرية" if ar else "Estimated value",
        "النصيب %" if ar else "Share %",
        "مميز" if ar else "Premium",
        *[labels[p] for p in VALID_PATTERNS],
        "الاتجاه" if ar else "Trend",
        "التغير %" if ar else "Change %",
        "السبب" if ar else "Why",
    ]
    lines = [",".join(cell(h) for h in header)]

    for i, r in enumerate(rows, start=1):
        ptype_r = str(r["plate_type"])
        cat = ""
        if ptype_r == "private":
            cat = str(int(r["category_id"]))
        flags = r.get("patterns") if isinstance(r.get("patterns"), dict) else _pattern_flags(_row_plate_s(r))
        mid = int(r.get("mid") or 0)
        share = "" if not mid_total else f"{(100.0 * mid / mid_total):.1f}"
        tr = r.get("trend") or {}
        direction = str(tr.get("direction") or "unclear")
        if ar:
            trend_word = {"up": "صاعدة", "down": "هابطة", "steady": "ثابتة"}.get(direction, "غير واضح")
        else:
            trend_word = {"up": "Rising", "down": "Falling", "steady": "Steady"}.get(direction, "Not enough")
        pct = tr.get("pct")
        pct_s = "" if pct is None else f"{pct}"
        lines.append(
            ",".join(
                [
                    cell(i),
                    cell(r["plate_number"]),
                    cell(_kind_label(ptype_r, ar)),
                    cell(cat),
                    cell(r["n_digits"]),
                    cell(mid),
                    cell(share),
                    cell(yn(bool(r.get("premium")))),
                    *[cell(yn(bool(flags.get(p)))) for p in VALID_PATTERNS],
                    cell(trend_word),
                    cell(pct_s),
                    cell(r.get("why") or ""),
                ]
            )
        )
    month = int(payload.get("month") or 1)
    ptype = str(payload.get("plate_type") or "all")
    day = str(payload.get("auction_date") or f"m{month:02d}")
    filename = f"auction-strategy-{day}-{ptype}.csv"
    return "\ufeff" + "\r\n".join(lines) + "\r\n", filename
