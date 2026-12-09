"""Price an unsold plate using sold auctions as comparables, never as the plate itself."""

from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .clean import AUCTION_PATH, CATEGORY_TITLES, DATA_DIR, _load_sheet
from .features import FEATURE_COLUMNS, category_echo_features, category_prestige, extract_number_features, reasons, type_id
from .inventory import INV_PATH, build_inventory

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "plate_model.joblib"
# Our model kept current (src/live_model.py): used when it is on disk, unless PLATE_LIVE_MODEL=off (tests).
LIVE_ON = os.environ.get("PLATE_LIVE_MODEL", "on").lower() not in ("0", "off", "false", "no")

_ART = None
_BASE_ART = None  # the plain auction model (models/plate_model.joblib)
_SOLD = None
_INV = None
_TREND: dict[tuple, dict] = {}
_SOLD_IX: dict[tuple, np.ndarray] | None = None
_INV_IX: dict[tuple, np.ndarray] | None = None
_SIMILAR_LEFT: dict[tuple, int] = {}


def _plate_key(n, plate_type, category_id) -> tuple[int, str, int]:
    return (int(n), str(plate_type), int(category_id))


def _build_plate_index(df: pd.DataFrame) -> dict[tuple, np.ndarray]:
    nums = df["plate_number"].to_numpy()
    kinds = df["plate_type"].astype(str).to_numpy()
    cats = df["category_id"].to_numpy()
    buckets: dict[tuple, list[int]] = {}
    for i in range(len(df)):
        key = (int(nums[i]), str(kinds[i]), int(cats[i]))
        buckets.setdefault(key, []).append(i)
    return {k: np.asarray(v, dtype=np.intp) for k, v in buckets.items()}


def _rows_for(df: pd.DataFrame, index: dict[tuple, np.ndarray], n, plate_type, category_id) -> pd.DataFrame:
    ix = index.get(_plate_key(n, plate_type, category_id))
    if ix is None or len(ix) == 0:
        return df.iloc[0:0]
    return df.iloc[ix]


def _similar_unsold_count(inv: pd.DataFrame, plate_type: str, category_id: int, n_digits: int) -> int:
    key = (str(plate_type), int(category_id), int(n_digits))
    cached = _SIMILAR_LEFT.get(key)
    if cached is None:
        cached = int(
            (
                (inv["plate_type"] == plate_type)
                & (inv["category_id"] == int(category_id))
                & (inv["n_digits"] == n_digits)
                & (inv["available_for_sale"] == 1)
            ).sum()
        )
        _SIMILAR_LEFT[key] = cached
    return cached


def load_artifacts():
    global _ART, _BASE_ART, _SOLD, _INV, _SOLD_IX, _INV_IX
    from src.mulkiya.patterns import attach_pattern_family

    if _ART is None:
        _BASE_ART = joblib.load(MODEL_PATH)
        _ART = _BASE_ART
        if LIVE_ON:
            from .live_model import load_saved

            live = load_saved()
            if live is not None:
                _ART = live
    if _SOLD is None:
        sold = pd.read_parquet(DATA_DIR / "sold.parquet")
        sold["sale_date"] = pd.to_datetime(sold["sale_date"])
        sold = _attach_auction_proof(sold)
        sold = _merge_manual_sales(sold)
        sold = _annotate_sold_patterns(sold)
        _SOLD = attach_pattern_family(sold)
        _SOLD_IX = _build_plate_index(_SOLD)
    elif "_trend_pattern" not in _SOLD.columns:
        _SOLD = _annotate_sold_patterns(_SOLD)
    if _INV is None:
        if not INV_PATH.exists():
            build_inventory(_SOLD)
        _INV = attach_pattern_family(pd.read_parquet(INV_PATH))
        _INV_IX = _build_plate_index(_INV)
    return _ART, _SOLD, _INV


def base_artifacts():
    """The plain auction model, the sold book and the stock: what our model is retrained from."""
    load_artifacts()
    return (_BASE_ART or _ART), _SOLD, _INV


def use_live(art: dict) -> None:
    """Make a freshly retrained live model the one every estimate uses, from the next estimate on."""
    global _ART
    load_artifacts()
    _ART = art
    _ESTIMATE_CACHE.clear()


def live_info() -> dict | None:
    """When our model last learnt and how it checked out, or None while the plain auction model is in use."""
    art = _ART
    return dict(art["live"]) if isinstance(art, dict) and isinstance(art.get("live"), dict) else None


# Hand-entered sales until ITC sends a feed. Kept beside the sold book, not inside it.
MANUAL_PATH = DATA_DIR / "manual_sales.json"


def _read_manual() -> list[dict]:
    if not MANUAL_PATH.exists():
        return []
    try:
        rows = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    return rows if isinstance(rows, list) else []


def remember_manual_sale(record: dict) -> dict:
    """Keep a hand-entered auction sale and make every page see it on the next request."""
    rows = _read_manual()
    rows.append(record)
    MANUAL_PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    reload_sales()
    return record


def reload_sales() -> None:
    """Forget the sold book and everything derived from it. The next call reads it again."""
    global _SOLD, _SOLD_IX
    _SOLD = None
    _SOLD_IX = None
    for cache in (_ESTIMATE_CACHE, _TREND, _SEASON, _KIND_POOLS, _SIMILAR_LEFT):
        cache.clear()
    try:
        from src import strategy

        strategy._TYPICAL = None
        strategy._TYPICAL_DIGITS = None
    except ImportError:
        pass
    from src.mulkiya import books, history, model

    history.reset_sales()
    books.reset_books()
    model._art = model._sold = model._inv = None


def _manual_frame(rows: list[dict]) -> pd.DataFrame:
    """Give hand-entered rows every column the sold book has, so lists and charts can read them."""
    out = []
    for r in rows:
        try:
            n = int(str(r["plate_number"]).strip())
            kind = str(r.get("plate_type") or "private")
            cid = 0 if kind == "classic" else 1 if kind == "motorcycle" else int(r["category_id"])
            value = int(r["sale_value"])
            day = pd.Timestamp(r["sale_date"]).normalize()
        except (KeyError, TypeError, ValueError):
            continue
        feats = extract_number_features(n)
        echo = category_echo_features(n, cid, kind)
        channel = str(r.get("auction_type") or "").lower()
        out.append(
            {
                "plate_number": n,
                "plate_display": feats["plate_display"],
                "plate_type": kind,
                "category_id": cid,
                "category_title": CATEGORY_TITLES.get(cid, f"Category {cid}"),
                "sale_value": value,
                "sale_date": day,
                "n_digits": feats["n_digits"],
                "is_repdigit": feats["is_repdigit"],
                "is_palindrome": feats["is_palindrome"],
                "is_ascending": feats["is_ascending"],
                "is_descending": feats["is_descending"],
                "trailing_zeros": feats["trailing_zeros"],
                "max_freq": feats["max_freq"],
                "max_run": feats["max_run"],
                "signature": feats["signature"],
                "pattern_id": -1,
                "auction_type": "Electronic Auction" if channel.startswith("electronic") else "Auction",
                "auction_number": int(r.get("auction_number") or 0),
                "distinction_code": 0,
                "cat_prestige": category_prestige(cid, kind),
                "cat_echo_score": echo["cat_echo_score"],
                "cat_wrap": echo["cat_wrap"],
                "cat_repeat": echo["cat_repeat"],
                "plate_source": "Abu Dhabi",
                "color_raw": "",
                "manual": True,
            }
        )
    return pd.DataFrame(out)


def _merge_manual_sales(sold: pd.DataFrame) -> pd.DataFrame:
    extra = _manual_frame(_read_manual())
    if extra.empty:
        return sold
    return pd.concat([sold, extra], ignore_index=True)


def _pattern_id(signature: str, art: dict) -> int:
    return int(art["signature_map"].get(signature, art["other_id"]))


def _bucket(n_digits: int) -> str:
    if n_digits <= 2:
        return "short"
    if n_digits == 3:
        return "d3"
    if n_digits == 4:
        return "d4"
    return "d5"


def _feature_row(number, plate_type: str, category_id: int, art: dict) -> tuple[pd.DataFrame, dict]:
    feats = extract_number_features(number)
    feats.update(category_echo_features(number, category_id, plate_type))
    feats["pattern_id"] = _pattern_id(feats["signature"], art)
    feats["category_id"] = int(category_id)
    feats["type_id"] = type_id(plate_type)
    feats["cat_prestige"] = category_prestige(int(category_id), plate_type)
    dmap = art.get("distinction_map", {})
    n = int(plate_str_safe(number))
    feats["distinction_code"] = int(dmap.get(str(n), dmap.get(n, 0)))
    feats["months_from_start"] = int(art["max_months"])
    cols = art.get("features") or FEATURE_COLUMNS
    if "mkt" in cols:
        # our model reads the marketplace through the same marketplace model it learnt with
        from . import market_model

        mkt = market_model.reading(n, plate_type, category_id, art=art.get("market"))
        if mkt is not None:
            feats["mkt"] = mkt
        else:
            cols = FEATURE_COLUMNS  # no reading: the plain auction model prices it
    row = pd.DataFrame([{k: feats[k] for k in cols}])
    return row, feats


def _predict_quantiles(row: pd.DataFrame, art: dict, n_digits: int) -> dict[str, float]:
    bank = art["models"] if ("mkt" in row.columns or "base_models" not in art) else art["base_models"]
    models = bank.get(_bucket(n_digits), bank["all"]) if "all" in bank else bank
    out = {}
    for name in ("p10", "p50", "p90"):
        logp = float(models[name].predict(row)[0])
        out[name] = float(np.expm1(logp))
    lo, mid, hi = sorted([out["p10"], out["p50"], out["p90"]])
    return {"p10": lo, "p50": mid, "p90": hi}


def _clip_to_bucket(preds: dict, plate_type: str, n_digits: int, art: dict) -> dict:
    # 1 and 2 digit private sales are too scarce to use as hard bounds.
    # A single sale was pinning every 1-digit estimate to the same number.
    if plate_type == "private" and n_digits == 1:
        return {k: float(np.clip(v, 4_000_000, 80_000_000)) for k, v in preds.items()}
    if plate_type == "private" and n_digits == 2:
        return {k: float(np.clip(v, 500_000, 20_000_000)) for k, v in preds.items()}
    key = f"{plate_type}:{n_digits}"
    b = art["bucket_bounds"].get(key)
    if not b:
        return preds
    floor = b["min"] * 0.75
    ceil = b["max"] * 1.15
    return {k: float(np.clip(v, floor, ceil)) for k, v in preds.items()}


def _apply_category_echo(preds: dict, feats: dict) -> tuple[dict, str]:
    """Extra lift when the digits and the category code rhyme. Strongest on 3 and 4 digit plates."""
    score = int(feats.get("cat_echo_score") or 0)
    n = int(feats.get("n_digits") or 0)
    if score < 3 or n > 4:
        return preds, ""
    if score >= 4 and n == 3:
        m = 1.12
        note = "Priced up because the number mirrors the category."
    elif score >= 4 and n == 4:
        m = 1.20
        note = "Priced up because the category is repeated in the number."
    elif n == 4:
        m = 1.12
        note = "Priced up because the number is built from the category."
    else:
        m = 1.06
        note = "Priced up because the number lines up with the category."
    return {k: float(v) * m for k, v in preds.items()}, note


_KIND_POOLS: dict[tuple[int, str], pd.DataFrame] = {}


def _kind_pool(sold: pd.DataFrame, plate_type: str) -> pd.DataFrame:
    key = (id(sold), str(plate_type))
    view = _KIND_POOLS.get(key)
    if view is None:
        view = sold.loc[sold["plate_type"] == plate_type]
        _KIND_POOLS[key] = view
    return view


def find_comps(
    number,
    plate_type: str,
    category_id: int,
    feats: dict,
    sold: pd.DataFrame,
    limit: int = 12,
) -> pd.DataFrame:
    n = int(plate_str_safe(number))
    cid = int(category_id)
    pool = _kind_pool(sold, plate_type)
    pool = pool[~((pool["plate_number"] == n) & (pool["category_id"] == cid))]
    if pool.empty:
        return pool

    # 22 in category 22 is not a fair analog for 55 in category 22.
    if int(feats.get("n_digits") or 0) >= 2 and not int(feats.get("cat_equals") or 0):
        pool = pool[pool["plate_number"] != pool["category_id"]]
        if pool.empty:
            return pool

    same_len = pool["n_digits"] == feats["n_digits"]
    same_cat = pool["category_id"] == cid
    same_rep = pool["is_repdigit"] == feats["is_repdigit"]
    same_sig = pool["signature"] == feats["signature"]
    same_num = pool["plate_number"] == n
    same_pal = pool["is_palindrome"] == feats["is_palindrome"] if "is_palindrome" in pool.columns else False
    echo_q = int(feats.get("cat_echo_score") or 0) >= 3
    echo_p = (pool["cat_echo_score"] >= 3) if "cat_echo_score" in pool.columns else False
    pal_q = bool(feats.get("is_palindrome")) and not bool(feats.get("is_repdigit"))

    ranked = []
    sig = feats.get("signature", "")
    for why, mask in (
        ("same number in another category", same_num),
        ("same category + category echo", same_len & same_cat & echo_p & echo_q),
        (f"same pattern {sig}", same_len & same_sig),
        (f"same category + pattern {sig}", same_len & same_cat & same_sig),
        ("same category + palindrome", same_len & same_cat & same_pal & pal_q),
        ("same category + same repetition", same_len & same_cat & same_rep),
        ("same repetition", same_len & same_rep),
        ("same digit length", same_len),
    ):
        chunk = pool[mask]
        if chunk.empty:
            continue
        chunk = chunk.copy()
        chunk["distance"] = (chunk["plate_number"] - n).abs()
        chunk["same_cat"] = (chunk["category_id"] == cid).astype(int)
        chunk["match_why"] = why
        ranked.append(chunk)

    if not ranked:
        return pool.head(0)

    seen = set()
    frames = []
    for chunk in ranked:
        chunk = chunk[~chunk.index.isin(seen)]
        seen.update(chunk.index)
        frames.append(chunk.sort_values(["distance", "sale_date"], ascending=[True, False]))
    out = pd.concat(frames, ignore_index=True).drop_duplicates(subset=["plate_number", "category_id", "sale_date"])
    return out.head(limit)


def plate_str_safe(number) -> str:
    return str(int(str(number).strip()))


SOURCE_FILE = "Premium numbers sold at auction.xlsx"


def _attach_auction_proof(sold: pd.DataFrame) -> pd.DataFrame:
    """Join auction number, type, emirate, and the Excel colour label onto sold rows."""
    need = [c for c in ("auction_number", "plate_source", "color_raw") if c not in sold.columns]
    if not need:
        return sold
    extra = pd.concat(
        [
            _load_sheet(AUCTION_PATH, "Private", "private"),
            _load_sheet(AUCTION_PATH, "Motorcycles", "motorcycle"),
            _load_sheet(AUCTION_PATH, "Classic", "classic"),
        ],
        ignore_index=True,
    )
    keep = [
        "plate_number",
        "plate_type",
        "category_id",
        "sale_date",
        "auction_number",
        "auction_type",
        "plate_source",
        "color_raw",
    ]
    extra = extra[keep].drop_duplicates(
        subset=["plate_number", "plate_type", "category_id", "sale_date"]
    )
    sold = sold.copy()
    sold["sale_date"] = pd.to_datetime(sold["sale_date"]).dt.normalize()
    extra["sale_date"] = pd.to_datetime(extra["sale_date"]).dt.normalize()
    merged = sold.merge(
        extra,
        on=["plate_number", "plate_type", "category_id", "sale_date"],
        how="left",
        suffixes=("", "_x"),
    )
    for col in ("auction_type", "auction_number", "plate_source", "color_raw"):
        alt = f"{col}_x"
        if alt in merged.columns:
            if col in sold.columns:
                merged[col] = merged[col].where(merged[col].notna(), merged[alt])
            else:
                merged[col] = merged[alt]
            merged = merged.drop(columns=[alt])
    merged.to_parquet(DATA_DIR / "sold.parquet", index=False)
    return merged


def _safe_auction_no(v) -> int:
    try:
        if v is None or pd.isna(v):
            return 0
        return int(v)
    except (TypeError, ValueError):
        return 0


def _safe_str(v, default: str = "") -> str:
    try:
        if v is None or pd.isna(v):
            return default
    except (TypeError, ValueError):
        pass
    s = str(v).strip()
    if not s or s.lower() == "nan":
        return default
    return s


def _auction_label(kind: str) -> str:
    if str(kind).strip() == "Electronic Auction":
        return "Electronic"
    if str(kind).strip() == "Auction":
        return "Live"
    return str(kind).strip() or ""


def _sale_record(row, category_id: int | None = None, extra: dict | None = None) -> dict:
    rec = {
        "plate_number": str(int(row.plate_number)),
        "category_title": row.category_title,
        "category_id": int(row.category_id),
        "plate_type": row.plate_type,
        "sale_value": int(row.sale_value),
        "sale_date": str(pd.Timestamp(row.sale_date).date()),
        "auction_number": _safe_auction_no(getattr(row, "auction_number", 0)),
        "auction_type": _auction_label(getattr(row, "auction_type", "")),
        "plate_source": _safe_str(getattr(row, "plate_source", ""), "Abu Dhabi"),
        "color_in_file": _safe_str(getattr(row, "color_raw", "")),
        "source": SOURCE_FILE,
        "sheet": {"private": "Private", "motorcycle": "Motorcycles", "classic": "Classic"}.get(
            row.plate_type, row.plate_type
        ),
    }
    if category_id is not None:
        rec["same_category"] = int(row.category_id) == int(category_id)
    if extra:
        rec.update(extra)
    return rec


def _weighted_quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    order = np.argsort(values)
    v = values[order]
    w = np.clip(weights[order], 1e-6, None)
    cw = np.cumsum(w)
    cutoff = q * cw[-1]
    i = int(np.searchsorted(cw, cutoff, side="left"))
    return float(v[min(i, len(v) - 1)])


def _blend(model_preds: dict, comps: pd.DataFrame, n_digits: int) -> tuple[dict, str]:
    """Pull the model toward recent similar sales. Blend in log space so millions don't dominate."""
    if comps.empty:
        mid = model_preds["p50"]
        return {
            "p10": mid * (0.55 if n_digits <= 3 else 0.7),
            "p50": mid,
            "p90": mid * (1.7 if n_digits <= 3 else 1.4),
        }, "Few comparable sales, so the range is wide."

    values = comps["sale_value"].to_numpy(dtype=float)
    latest = pd.to_datetime(comps["sale_date"]).max()
    ages = (latest - pd.to_datetime(comps["sale_date"])).dt.days.to_numpy(dtype=float)
    same = comps["same_cat"].to_numpy(dtype=float) if "same_cat" in comps.columns else np.ones(len(comps))
    weights = np.exp(-ages / 400.0) * (1.0 + same)

    c10 = _weighted_quantile(values, weights, 0.10)
    c50 = _weighted_quantile(values, weights, 0.50)
    c90 = _weighted_quantile(values, weights, 0.90)

    tight = 0
    if "signature" in comps.columns:
        # caller may not pass original signature count; use n and same_cat
        tight = int((same == 1).sum())
    n = len(values)
    if n >= 6 and tight >= 3:
        w = 0.62
        note = f"Weighted toward {n} recent similar sales."
    elif n >= 6:
        w = 0.52
        note = f"Midpoint from the model and {n} comparable sales."
    elif n >= 3:
        w = 0.38
        note = f"Shifted toward {n} comparable sales."
    else:
        w = 0.22
        note = f"Only {n} close sales, so this leans on the model."

    def mix(m, c):
        return float(np.expm1((1 - w) * np.log1p(m) + w * np.log1p(max(c, 0))))

    blended = {
        "p10": mix(model_preds["p10"], c10),
        "p50": mix(model_preds["p50"], c50),
        "p90": mix(model_preds["p90"], c90),
    }
    lo, mid, hi = sorted([blended["p10"], blended["p50"], blended["p90"]])
    if n_digits <= 2:
        lo = min(lo, mid * 0.6)
        hi = max(hi, mid * 1.6)
    elif n_digits == 3:
        lo = min(lo, mid * 0.7)
        hi = max(hi, mid * 1.4)

    cites = []
    for r in comps.head(2).itertuples():
        bit = (
            f"{int(r.plate_number)} {r.category_title} sold for "
            f"AED {int(r.sale_value):,} on {pd.Timestamp(r.sale_date).date()}"
        )
        an = _safe_auction_no(getattr(r, "auction_number", 0))
        if an:
            bit += f" (auction #{an})"
        cites.append(bit)
    if cites:
        note += " Proof: " + "; ".join(cites) + "."

    return {"p10": lo, "p50": mid, "p90": hi}, note


def _confidence(n_digits: int, n_comps: int, preds: dict, bucket_n: int, own_age: int | None = None) -> str:
    if own_age is not None and own_age >= 0:
        if own_age <= 180:
            return "high"
        if own_age <= 400:
            return "medium"
    width = (preds["p90"] - preds["p10"]) / max(preds["p50"], 1)
    if n_digits <= 2 or bucket_n < 15:
        return "low"
    if n_digits == 3 and n_comps < 4:
        return "low"
    if n_comps >= 5 and width < 0.7:
        return "high"
    if n_comps >= 3 or (n_digits >= 4 and width < 1.0):
        return "medium"
    return "low"


def _caveats(*, plate_type: str, n_digits: int, conf: str, premium: bool) -> list[str]:
    """Plain-English honesty for the estimate slip. Not model jargon."""
    notes: list[str] = []
    if premium:
        notes.append("The file mixes live (in the room) and online sales.")
        if n_digits <= 2 or plate_type == "motorcycle" or conf == "low":
            notes.append("Few similar sales for this kind of plate. Trust the range, not the mid price.")
    else:
        notes.append(
            "Ordinary plates are not in the premium file. The band is a thousands rule, not a sale of this number."
        )
    return notes


def _latest_sale_age_days(history: list) -> int | None:
    if not history:
        return None
    d = pd.Timestamp(history[0]["sale_date"]).normalize()
    return int((pd.Timestamp.now().normalize() - d).days)


def _anchor_to_own_sale(preds: dict, history: list) -> tuple[dict, str | None, int | None]:
    """A recent sale of this exact plate beats similar plates."""
    if not history:
        return preds, None, None
    sold_price = float(history[0]["sale_value"])
    if sold_price <= 0:
        return preds, None, None
    age = _latest_sale_age_days(history)
    if age is None:
        return preds, None, None
    age = max(0, int(age))
    if age <= 90:
        w = 0.92
    elif age <= 365:
        w = 0.75
    elif age <= 800:
        w = 0.48
    else:
        w = 0.22

    def mix(m):
        return float(np.expm1((1 - w) * np.log1p(max(float(m), 0.0)) + w * np.log1p(sold_price)))

    mid = mix(preds["p50"])
    lo = mix(preds["p10"])
    hi = mix(preds["p90"])
    if age <= 90:
        lo = min(lo, sold_price * 0.90)
        hi = min(max(hi, sold_price * 1.12), sold_price * 1.18)
        mid = float(np.clip(mid, lo, hi))
    lo, mid, hi = sorted([lo, mid, hi])
    date = history[0]["sale_date"]
    note = (
        f"Based on this plate's own sale of AED {int(sold_price):,} on {date}. "
        "Other plates are context, not a reason to ignore that sale."
    )
    return {"p10": lo, "p50": mid, "p90": hi}, note, age


def _round_money(value: float) -> int:
    v = max(0, float(value))
    if v >= 1_000_000:
        return int(round(v / 50_000) * 50_000)
    if v >= 100_000:
        return int(round(v / 5000) * 5000)
    if v >= 20_000:
        return int(round(v / 1000) * 1000)
    return int(round(v / 100) * 100)


TREND_MIN_SIDE = 8
TREND_STEADY = 0.08
TREND_MONTHS = 12
FAMILY_PATTERNS = frozenset(
    {
        "repdigit",
        "round",
        "ascending",
        "descending",
        "aabb",
        "abab",
        "abba",
        "palindrome",
        "year",
        "run",
    }
)
_GENERIC_SIGNATURES = frozenset({"X", "XY", "XYZ", "XYZW", "XYZKW", "XYZKWV"})


def _flag(feats: dict | None, key: str) -> bool:
    if not feats:
        return False
    try:
        return int(feats.get(key) or 0) == 1
    except (TypeError, ValueError):
        return bool(feats.get(key))


def _display_of(feats: dict | None) -> str:
    if not feats:
        return ""
    if feats.get("plate_display"):
        return str(feats["plate_display"])
    raw = feats.get("plate_number")
    if raw is None or raw == "":
        return ""
    try:
        return str(int(str(raw).strip()))
    except (TypeError, ValueError):
        return str(raw).strip()


def _paired_aabb_abab_abba(s: str) -> tuple[bool, bool, bool]:
    if len(s) != 4:
        return False, False, False
    a, b, c, d = s[0], s[1], s[2], s[3]
    return (
        a == b and c == d and a != c,
        a == c and b == d and a != b,
        a == d and b == c and a != b,
    )


def signature_is_structured(sig: str | None) -> bool:
    """Tight templates only: zeros (X0000) or a single repeated letter (XXX)."""
    s = str(sig or "")
    if not s or s in _GENERIC_SIGNATURES:
        return False
    if "0" in s:
        return True
    letters = [ch for ch in s if ch != "0"]
    return bool(letters) and len(set(letters)) == 1


def _plate_pattern(feats: dict | None) -> str:
    """One exclusive class per plate. First match wins."""
    if not feats:
        return "none"
    s = _display_of(feats)
    n = int(feats.get("n_digits") or len(s) or 0)
    aabb, abab, abba = _paired_aabb_abab_abba(s)
    if _flag(feats, "is_786") or s == "786":
        return "786"
    if _flag(feats, "is_repdigit"):
        return "repdigit"
    try:
        trailing = int(feats.get("trailing_zeros") or 0)
    except (TypeError, ValueError):
        trailing = 0
    if trailing >= 3:
        return "round"
    if _flag(feats, "is_ascending"):
        return "ascending"
    if _flag(feats, "is_descending"):
        return "descending"
    if _flag(feats, "is_aabb") or aabb:
        return "aabb"
    if _flag(feats, "is_abab") or abab:
        return "abab"
    if _flag(feats, "is_abba") or abba:
        return "abba"
    if _flag(feats, "is_palindrome") and n >= 3:
        return "palindrome"
    if _flag(feats, "is_year"):
        return "year"
    if n == 4:
        try:
            year_val = int(s)
        except (TypeError, ValueError):
            year_val = -1
        if 1950 <= year_val <= 2030:
            return "year"
    try:
        run = int(feats.get("max_run") or 0)
    except (TypeError, ValueError):
        run = 0
    if run >= 3:
        return "run"
    return "none"


def _col_num(df: pd.DataFrame, col: str, default: float = 0) -> pd.Series:
    if col not in df.columns:
        return pd.Series(default, index=df.index, dtype=float)
    return pd.to_numeric(df[col], errors="coerce").fillna(default)


def _annotate_sold_patterns(sold: pd.DataFrame) -> pd.DataFrame:
    """Same exclusive classes as _plate_pattern, vectorized for the sold book."""
    if sold is None or sold.empty:
        out = sold.copy() if sold is not None else pd.DataFrame()
        if not out.empty:
            out["_trend_pattern"] = "none"
        return out
    out = sold
    if "plate_display" in out.columns:
        disp = out["plate_display"].astype(str)
    else:
        disp = out["plate_number"].astype(int).astype(str)
    n = _col_num(out, "n_digits", 0).astype(int)
    if "n_digits" not in out.columns:
        n = disp.str.len().astype(int)
    n4 = n.eq(4)
    a, b, c, d = disp.str[0], disp.str[1], disp.str[2], disp.str[3]
    aabb = n4 & a.eq(b) & c.eq(d) & a.ne(c)
    abab = n4 & a.eq(c) & b.eq(d) & a.ne(b)
    abba = n4 & a.eq(d) & b.eq(c) & a.ne(b)
    nums = pd.to_numeric(out["plate_number"], errors="coerce")
    is_786 = disp.eq("786") | nums.eq(786)
    year_val = pd.to_numeric(disp, errors="coerce")
    is_year = n.eq(4) & year_val.ge(1950) & year_val.le(2030)
    conditions = [
        is_786,
        _col_num(out, "is_repdigit") == 1,
        _col_num(out, "trailing_zeros") >= 3,
        _col_num(out, "is_ascending") == 1,
        _col_num(out, "is_descending") == 1,
        aabb,
        abab,
        abba,
        (_col_num(out, "is_palindrome") == 1) & (n >= 3),
        is_year,
        _col_num(out, "max_run") >= 3,
    ]
    choices = [
        "786",
        "repdigit",
        "round",
        "ascending",
        "descending",
        "aabb",
        "abab",
        "abba",
        "palindrome",
        "year",
        "run",
    ]
    out = out.copy()
    out["_trend_pattern"] = np.select(conditions, choices, default="none")
    return out


def _empty_trend(
    reason: str = "thin",
    *,
    pattern: str = "none",
    scope: str | None = None,
    signature: str | None = None,
    fallback: bool = False,
    n_recent: int = 0,
    n_prior: int = 0,
    months: int | None = None,
) -> dict:
    return {
        "direction": "unclear",
        "reason": reason,
        "pct": None,
        "recent_median": None,
        "prior_median": None,
        "n_recent": int(n_recent),
        "n_prior": int(n_prior),
        "months": months,
        "scope": scope,
        "pattern": pattern,
        "signature": signature,
        "fallback": bool(fallback),
        "years": [],
    }


def _trend_years(pool: pd.DataFrame) -> list[dict]:
    out = []
    if pool is None or pool.empty:
        return out
    for y, g in pool.groupby(pool["sale_date"].dt.year):
        if len(g) < 5:
            continue
        avg = g["sale_value"].mean()
        if pd.isna(avg):
            continue
        val = int(round(float(avg)))
        out.append({"year": int(y), "mean": val, "median": val, "n": int(len(g))})
    return out


def _evaluate_trend_pool(
    view: pd.DataFrame,
    *,
    pattern: str,
    scope: str,
    signature: str | None,
    fallback: bool,
) -> dict:
    """12-month mean ratio. Always returns counts, even when the pool is too thin."""
    meta = {
        "pattern": pattern,
        "scope": scope,
        "signature": signature,
        "fallback": bool(fallback),
        "months": TREND_MONTHS,
    }
    if view is None or view.empty:
        return _empty_trend("thin", n_recent=0, n_prior=0, **meta)
    end = pd.Timestamp(view["sale_date"].max())
    recent_cut = end - pd.DateOffset(months=TREND_MONTHS)
    prior_cut = end - pd.DateOffset(months=TREND_MONTHS * 2)
    recent = view[view["sale_date"] > recent_cut]
    prior = view[(view["sale_date"] <= recent_cut) & (view["sale_date"] > prior_cut)]
    n_recent = int(len(recent))
    n_prior = int(len(prior))
    if n_recent < TREND_MIN_SIDE or n_prior < TREND_MIN_SIDE:
        return _empty_trend("thin", n_recent=n_recent, n_prior=n_prior, **meta)
    recent_avg = float(recent["sale_value"].mean())
    prior_avg = float(prior["sale_value"].mean())
    if not np.isfinite(recent_avg) or not np.isfinite(prior_avg) or prior_avg <= 0:
        return _empty_trend("thin", n_recent=n_recent, n_prior=n_prior, **meta)
    pct = (recent_avg - prior_avg) / prior_avg
    if abs(pct) < TREND_STEADY:
        direction = "steady"
    elif pct > 0:
        direction = "up"
    else:
        direction = "down"
    return {
        "direction": direction,
        "reason": "similar",
        "pct": round(pct * 100, 1),
        "recent_median": int(round(recent_avg)),
        "prior_median": int(round(prior_avg)),
        "n_recent": n_recent,
        "n_prior": n_prior,
        "months": TREND_MONTHS,
        "scope": scope,
        "pattern": pattern,
        "signature": signature,
        "fallback": bool(fallback),
        "years": _trend_years(view),
    }


def _thick(tr: dict) -> bool:
    return str(tr.get("direction") or "unclear") != "unclear"


def price_trend(
    plate_type: str,
    n_digits: int,
    category_id: int | None = None,
    *,
    premium: bool = True,
    feats: dict | None = None,
) -> dict:
    """Direction of similar sold prices, by pattern then length.

    Same kind, same digit length, named pattern class. Category is not used.
    Ordinary general lots have no path in the premium file.
    """
    del category_id  # kept on the signature so callers do not change
    pattern = _plate_pattern(feats)
    raw_sig = str((feats or {}).get("signature") or "")
    sig = raw_sig if signature_is_structured(raw_sig) else ""
    if not premium:
        return _empty_trend("general", pattern=pattern, signature=sig or None)

    kind = str(plate_type).strip().lower()
    digits = int(n_digits)
    key = (kind, digits, pattern, sig)
    cached = _TREND.get(key)
    if cached is not None:
        return dict(cached)

    _, sold, _ = load_artifacts()
    if sold is None or sold.empty:
        out = _empty_trend("thin", pattern=pattern, signature=sig or None, months=TREND_MONTHS)
        _TREND[key] = out
        return dict(out)
    if "_trend_pattern" not in sold.columns:
        sold = _annotate_sold_patterns(sold)

    base = sold[(sold["plate_type"] == kind) & (sold["n_digits"] == digits)]
    if base.empty:
        out = _empty_trend("thin", pattern=pattern, signature=sig or None, months=TREND_MONTHS)
        _TREND[key] = out
        return dict(out)

    if pattern == "none":
        out = _evaluate_trend_pool(base, pattern=pattern, scope="length", signature=None, fallback=False)
        _TREND[key] = out
        return dict(out)

    thin_primary = None
    if sig:
        by_sig = base[base["signature"].astype(str) == sig] if "signature" in base.columns else base.iloc[0:0]
        out = _evaluate_trend_pool(by_sig, pattern=pattern, scope="signature", signature=sig, fallback=False)
        if _thick(out):
            _TREND[key] = out
            return dict(out)

    by_pat = base[base["_trend_pattern"] == pattern]
    out = _evaluate_trend_pool(
        by_pat,
        pattern=pattern,
        scope="pattern",
        signature=None,
        fallback=bool(sig),
    )
    if _thick(out):
        # Signature was not used (or not allowed). Primary class is the headline pool.
        if not sig:
            out["fallback"] = False
        _TREND[key] = out
        return dict(out)
    thin_primary = out

    # 786 is an exact number, not a family. Do not borrow palindromes.
    if pattern != "786":
        by_fam = base[base["_trend_pattern"].isin(FAMILY_PATTERNS)]
        out = _evaluate_trend_pool(by_fam, pattern=pattern, scope="family", signature=None, fallback=True)
        if _thick(out):
            _TREND[key] = out
            return dict(out)

    chosen = thin_primary or _empty_trend(
        "thin",
        pattern=pattern,
        scope="pattern",
        signature=None,
        fallback=bool(sig),
        months=TREND_MONTHS,
    )
    _TREND[key] = chosen
    return dict(chosen)


ASOF_MIN_FACTOR = 0.70
ASOF_MAX_FACTOR = 1.35
ASOF_SEASON_THIN = 20
_SEASON: dict[tuple, dict] = {}


def parse_iso_date(value) -> pd.Timestamp:
    """Strict YYYY-MM-DD. Raises ValueError on anything else."""
    s = str(value or "").strip()
    if len(s) != 10 or s[4] != "-" or s[7] != "-":
        raise ValueError("Date must be YYYY-MM-DD")
    try:
        ts = pd.Timestamp(s)
    except (ValueError, TypeError) as exc:
        raise ValueError("Date must be a real calendar date") from exc
    if pd.isna(ts):
        raise ValueError("Date must be a real calendar date")
    return ts.normalize()


def _months_between(start: pd.Timestamp, end: pd.Timestamp) -> int:
    """Whole calendar months from start to end, never negative."""
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    return max(0, int(months))


def season_context(plate_type: str, n_digits: int, month: int, sold: pd.DataFrame | None = None) -> dict:
    """What this calendar month usually looks like for the same kind and length."""
    kind = str(plate_type).strip().lower()
    digits = int(n_digits)
    month = int(month)
    key = (kind, digits, month)
    use_cache = sold is None  # only the loaded artifact is stable enough to cache
    if use_cache:
        cached = _SEASON.get(key)
        if cached is not None:
            return dict(cached)
        _, sold, _ = load_artifacts()
    out = {"month": month, "mean": None, "median": None, "n": 0, "n_all": 0, "all_mean": None, "all_median": None, "thin": True}
    if sold is not None and not sold.empty:
        base = sold[(sold["plate_type"] == kind) & (sold["n_digits"] == digits)]
        pool = base[base["sale_date"].dt.month == month]
        out["n_all"] = int(len(base))
        out["n"] = int(len(pool))
        if not base.empty:
            all_avg = base["sale_value"].mean()
            if pd.notna(all_avg):
                out["all_mean"] = int(round(float(all_avg)))
                out["all_median"] = out["all_mean"]
        if not pool.empty:
            avg = pool["sale_value"].mean()
            if pd.notna(avg):
                out["mean"] = int(round(float(avg)))
                out["median"] = out["mean"]
        out["thin"] = out["n"] < ASOF_SEASON_THIN
    if use_cache:
        _SEASON[key] = out
    return dict(out)


def as_of_estimate(
    base: dict,
    trend: dict,
    plate_type: str,
    n_digits: int,
    target_date,
    sold: pd.DataFrame | None = None,
) -> dict:
    """Carry today's estimate forward to a buy date using the 12-month trend.

    The quantile model cannot extrapolate in time (trees hold the last month flat),
    so the only honest signal is the observed trend for similar plates. It is
    compounded per year and clamped. Season is reported, never multiplied in.
    """
    ts = parse_iso_date(target_date)
    if sold is None:
        _, sold, _ = load_artifacts()
    last_sale = None
    if sold is not None and not sold.empty:
        last_sale = pd.Timestamp(sold["sale_date"].max()).normalize()
    if last_sale is None or pd.isna(last_sale):
        last_sale = pd.Timestamp.now().normalize()
    months_ahead = _months_between(last_sale, ts)

    pct = trend.get("pct") if trend else None
    thick = bool(trend) and str(trend.get("direction") or "unclear") != "unclear" and pct is not None
    factor = 1.0
    basis = "flat"
    if thick and months_ahead > 0:
        rate = float(pct) / 100.0
        factor = (1.0 + rate) ** (months_ahead / 12.0)
        factor = min(ASOF_MAX_FACTOR, max(ASOF_MIN_FACTOR, factor))
        basis = "trend"
    elif thick:
        basis = "trend"

    def _apply(v) -> int:
        return _round_money(float(v) * factor)

    mid = _apply(base["mid"])
    low = _apply(base["low"])
    high = _apply(base["high"])
    if low >= mid:
        low = _round_money(mid * 0.75)
    if high <= mid:
        high = _round_money(mid * 1.25)

    return {
        "date": str(ts.date()),
        "month": int(ts.month),
        "year": int(ts.year),
        "months_ahead": months_ahead,
        "from_date": str(last_sale.date()),
        "factor": round(float(factor), 4),
        "pct_year": float(pct) if thick else None,
        "basis": basis,
        "thin": not thick,
        "n_recent": int((trend or {}).get("n_recent") or 0),
        "scope": (trend or {}).get("scope"),
        "mid": int(mid),
        "low": int(low),
        "high": int(high),
        "season": season_context(plate_type, n_digits, int(ts.month), sold),
    }


def _strong_premium_pattern(feats: dict) -> bool:
    """Patterns that belong on the distinctive / premium list even as 5-digit plates."""
    if feats["n_digits"] <= 4:
        return True
    return bool(
        feats["is_repdigit"]
        or feats["trailing_zeros"] >= 3
        or feats["is_ascending"]
        or feats["is_descending"]
        or feats["is_786"]
        or feats["max_run"] >= 4
        or (feats["is_palindrome"] and feats["max_freq"] >= 3)
    )


# A 5-digit shape (XXYZY, XYYXY, ...) that sold this often at premium auctions is priced from those sales by the
# model, not by the general-lot rule. Only shapes of three digits or fewer: plain-looking plates keep the rule.
PREMIUM_SHAPE_MIN = 10
_SHAPES: dict[int, Counter] = {}


def _shape_sales(signature: str) -> int:
    """How many private 5-digit plates of this shape are in the premium sold book."""
    sold = _SOLD
    if sold is None:
        return 0
    counts = _SHAPES.get(id(sold))
    if counts is None:
        five = sold[(sold["plate_type"] == "private") & (sold["n_digits"] == 5)]
        counts = Counter(five["signature"].astype(str))
        _SHAPES.clear()
        _SHAPES[id(sold)] = counts
    return int(counts.get(str(signature), 0))


def _is_premium_lot(feats: dict, listing: dict, plate_type: str) -> bool:
    """
    Premium workbook lots vs ordinary 5-digit general-auction plates.

    Being in the distinctive-pattern inventory is not enough: many of those
    5-digit templates still sell on the general live auction for a few thousand.
    Premium prices are for short plates, numbers that actually sold in the
    premium file, patterns that only appear as expensive lots (repdigits,
    round numbers, full sequences), and 5-digit shapes of three digits or fewer
    that keep selling at premium auctions (PREMIUM_SHAPE_MIN sales or more):
    those are priced from those sales, which the general-lot rule never read.
    """
    if plate_type == "classic":
        return True
    if feats["n_digits"] <= 4:
        return True
    if listing.get("sold_history"):
        return True
    if _strong_premium_pattern(feats):
        return True
    return (
        plate_type == "private"
        and int(feats.get("unique_digits") or 9) <= 3
        and _shape_sales(str(feats.get("signature") or "")) >= PREMIUM_SHAPE_MIN
    )


REFERENCE_CATEGORY = 15
_BAND_KEYS = (1, 5, 10, 15, 20, 25, 50)
_BAND_MULT = {
    1: (2.80, 2.10, 1.45, 1.00, 0.88, 0.68, 0.55),
    2: (1.90, 1.55, 1.25, 1.00, 0.90, 0.75, 0.62),
    3: (2.05, 1.48, 1.18, 1.00, 0.90, 0.76, 0.64),
    4: (1.38, 1.20, 1.10, 1.00, 0.94, 0.84, 0.76),
    5: (1.26, 1.14, 1.07, 1.00, 0.95, 0.88, 0.82),
}


def _category_tier(category_id: int) -> str:
    cid = int(category_id)
    if cid <= 0:
        return ""
    if cid <= 10:
        return "elite"
    if cid <= 20:
        return "moderate"
    return "standard"


def _band_multiplier(n_digits: int, category_id: int) -> float:
    """Price relative to a typical mid-series plate (category 15)."""
    n = min(max(int(n_digits), 1), 5)
    cid = int(category_id)
    if cid <= 0:
        return 1.0
    keys = _BAND_KEYS
    vals = _BAND_MULT[n]
    if cid >= 50:
        return float(vals[-1])
    if cid <= 1:
        return float(vals[0])
    for i in range(len(keys) - 1):
        a, b = keys[i], keys[i + 1]
        if a <= cid <= b:
            t = (cid - a) / float(b - a)
            return float(vals[i] * (1.0 - t) + vals[i + 1] * t)
    return 1.0


def _category_mirror_factor(feats: dict, category_id: int) -> tuple[float, list[str]]:
    """Lift when the category digits actually live in the plate. Can beat elite on a high series."""
    cid = int(category_id)
    if cid <= 0:
        return 1.0, []
    c = str(cid)
    p = str(feats.get("plate_display") or "")
    n = int(feats.get("n_digits") or len(p) or 0)
    echo = int(feats.get("cat_echo_score") or 0)
    if not p:
        return 1.0, []

    notes: list[str] = []
    factor = 1.0
    rest = p[len(c) :] if p.startswith(c) else None
    round_cat = rest is not None and rest != "" and set(rest) <= {"0"}

    if p == c:
        factor = 1.28 if n <= 3 else 1.20
        notes.append(f"The number is category {c}")
    elif round_cat:
        if n == 5:
            factor = 1.70
        elif cid >= 21:
            factor = 1.32
        else:
            factor = 1.12
        notes.append(f"The number is category {c} with trailing zeros")
    elif n == 5 and p.startswith(c) and len(c) >= 2:
        factor = 1.62
        notes.append(f"Starts with category {c}")
    elif n == 5 and p.endswith(c) and len(c) >= 2:
        factor = 1.22
        notes.append(f"Ends with category {c}")
    elif n == 5 and p.startswith(c) and len(c) == 1:
        if len(p) >= 2 and p[1] == c:
            factor = 1.16
            notes.append(f"Opens with category {c} twice")
        else:
            factor = 1.08
            notes.append(f"Starts with category {c}")
    elif n == 5 and p.endswith(c) and len(c) == 1:
        factor = 1.10
        notes.append(f"Ends with category {c}")
    elif echo >= 4:
        factor = 1.14 if n == 3 else 1.18
        notes.append(f"The number mirrors category {c}")
    elif echo >= 3:
        factor = 1.08
        notes.append(f"The number is built around category {c}")
    elif n == 5 and len(c) == 2 and c in p:
        factor = 1.10
        notes.append(f"Category {c} appears in the number")
    elif n == 5 and len(c) == 1 and c in p:
        factor = 1.03
        notes.append(f"Category {c} appears in the number")
    return factor, notes


def _tier_notes(n_digits: int, category_id: int, match: float) -> list[str]:
    cid = int(category_id)
    tier = _category_tier(cid)
    notes: list[str] = []
    if tier == "elite":
        if cid == 1 and n_digits <= 3:
            notes.append("Category 1 premium: often 2x to 4x the same number in category 20 or higher")
        elif cid == 1:
            notes.append("Category 1 still carries a premium, smaller than on 1 to 3 digit plates")
        else:
            notes.append("Elite category (1 to 10): pedigree and scarcity")
    elif tier == "moderate":
        notes.append("Moderate category (11 to 20)")
    elif tier == "standard":
        notes.append("Standard category (21 to 50)")
        if cid == 50:
            notes.append("Category 50 is a common commemorative series")
    band = _band_multiplier(n_digits, cid)
    elite = _band_multiplier(n_digits, 1)
    if cid >= 21 and match * band > elite * 0.98:
        notes.append("Category digits match the plate, so this series can outprice Category 1")
    return notes


def _clip_after_band(
    preds: dict, plate_type: str, n_digits: int, category_id: int, art: dict, match: float
) -> dict:
    cid = int(category_id)
    if plate_type == "private" and n_digits == 1:
        return {k: float(np.clip(v, 4_000_000, 80_000_000)) for k, v in preds.items()}
    if plate_type == "private" and n_digits == 2:
        return {k: float(np.clip(v, 500_000, 20_000_000)) for k, v in preds.items()}
    key = f"{plate_type}:{n_digits}"
    b = art["bucket_bounds"].get(key)
    if not b:
        return preds
    floor = b["min"] * (0.55 if n_digits <= 3 else 0.75)
    ceil = b["max"] * (1.85 if cid <= 5 and n_digits <= 3 else 1.15)
    if match >= 1.25:
        ceil = max(ceil, b["max"] * 1.35)
    return {k: float(np.clip(v, floor, ceil)) for k, v in preds.items()}


def _price_from_mid_series(
    n: int, plate_type: str, category_id: int, feats: dict, art: dict, sold: pd.DataFrame
) -> tuple[dict, str, list[str], pd.DataFrame]:
    """Value the number at a mid-series baseline, then apply elite/moderate/standard bands."""
    n_digits = int(feats["n_digits"])
    ref_row, ref_feats = _feature_row(n, plate_type, REFERENCE_CATEGORY, art)
    raw = _predict_quantiles(ref_row, art, n_digits)
    raw = _clip_to_bucket(raw, plate_type, n_digits, art)

    if n_digits <= 1:
        mid = raw["p50"]
        blended = {"p10": mid * 0.62, "p50": mid, "p90": mid * 1.55}
        blend_note = (
            "One-digit sales are too scarce to use as comps. "
            "The figure follows the category band from a mid-series baseline."
        )
    else:
        comps_ref = find_comps(n, plate_type, REFERENCE_CATEGORY, ref_feats, sold)
        comps_ref = comps_ref[comps_ref["plate_number"] != n]
        blended, blend_note = _blend(raw, comps_ref, n_digits)

    band = _band_multiplier(n_digits, category_id)
    match, match_notes = _category_mirror_factor(feats, category_id)
    factor = band * match
    blended = {k: float(v) * factor for k, v in blended.items()}
    blended = _clip_after_band(blended, plate_type, n_digits, category_id, art, match)

    extra = _tier_notes(n_digits, category_id, match)
    extra.extend(match_notes)
    blend_note = (
        f"{blend_note} "
        f"Category band: {_category_tier(category_id) or 'n/a'} "
        f"(1 to 10 elite, 11 to 20 moderate, 21 to 50 standard). "
        "Shorter plates move much more with category than 5-digit plates."
    ).strip()

    comps = find_comps(n, plate_type, category_id, feats, sold)
    return blended, blend_note, extra, comps


def _general_market_price(feats: dict, category_id: int = 17) -> tuple[dict, str, list[str]]:
    """
    Ordinary 5-digit plates sell on the general live auction, not the premium book.
    Elite about 4.5k to 12k, moderate 3.5k to 8k, standard 2.5k to 5k.
    Category alone should not move an ordinary 5-digit by more than about AED 2,000.
    """
    interest = 0.10
    if feats["max_freq"] >= 2:
        interest += 0.12
    if feats["max_freq"] >= 3:
        interest += 0.16
    if feats["max_run"] >= 2:
        interest += 0.08
    if feats["max_run"] >= 3:
        interest += 0.12
    if feats["n_zeros"] >= 1:
        interest += 0.06
    if feats["n_zeros"] >= 2:
        interest += 0.08
    if feats["trailing_zeros"] >= 1:
        interest += 0.08
    if feats["trailing_zeros"] >= 2:
        interest += 0.12
    if feats["is_palindrome"]:
        interest += 0.16
    if feats["unique_digits"] <= 3:
        interest += 0.10
    interest += 0.03 * min(int(feats["n_sevens"]) + int(feats["n_eights"]), 3)
    interest = float(min(max(interest, 0.0), 1.0))

    base = 1600 + interest * 5200
    cid = int(category_id)
    band = _band_multiplier(5, cid)
    match, match_notes = _category_mirror_factor(feats, cid)
    mid = base * band * match

    if match < 1.15:
        delta = mid - base
        cap = 2000.0
        if abs(delta) > cap:
            mid = base + (cap if delta > 0 else -cap)

    if match >= 1.25:
        floor, ceil = 2200.0, 12000.0
    elif cid <= 10:
        floor, ceil = 2800.0, 12000.0
    elif cid <= 20:
        floor, ceil = 2500.0, 8000.0
    else:
        floor, ceil = 2200.0, 5000.0
    mid = float(min(max(mid, floor), ceil))
    lo = max(1200.0, mid * 0.72)
    hi = min(ceil, max(mid * 1.50, mid + 800))

    note = (
        "This number is not a distinctive premium lot. "
        "Priced like a general 5-digit auction. "
        "Category only shifts that by a little unless the category digits show up in the number."
    )
    extra_why = _tier_notes(5, cid, match)
    extra_why.extend(match_notes)
    if match < 1.15:
        extra_why.append("On a 5-digit plate, category only shifts the price a little")
    return {"p10": lo, "p50": mid, "p90": hi}, note, extra_why


def _listing_status(n: int, plate_type: str, category_id: int, n_digits: int, sold: pd.DataFrame, inv: pd.DataFrame, feats: dict | None = None) -> dict:
    sold_ix = _SOLD_IX if _SOLD_IX is not None and sold is _SOLD else None
    inv_ix = _INV_IX if _INV_IX is not None and inv is _INV else None
    if sold_ix is not None:
        sold_hits = _rows_for(sold, sold_ix, n, plate_type, category_id)
        if not sold_hits.empty:
            sold_hits = sold_hits.sort_values("sale_date", ascending=False)
    else:
        sold_hits = sold[
            (sold["plate_number"] == n)
            & (sold["plate_type"] == plate_type)
            & (sold["category_id"] == int(category_id))
        ].sort_values("sale_date", ascending=False)
    if inv_ix is not None:
        inv_hits = _rows_for(inv, inv_ix, n, plate_type, category_id)
    else:
        inv_hits = inv[
            (inv["plate_number"] == n)
            & (inv["plate_type"] == plate_type)
            & (inv["category_id"] == int(category_id))
        ]

    history = [_sale_record(r) for r in sold_hits.itertuples()]

    listed = not inv_hits.empty
    transferable = True
    distinction_grade = None
    if listed:
        transferable = bool(int(inv_hits.iloc[0]["transferable"]))
        distinction_grade = str(inv_hits.iloc[0]["distinction_grade"])

    # DMT (Sept 2025): all 1 to 4 digit plates are distinguished; only some 5-digit plates are.
    distinguished = n_digits <= 4 or listed or (feats is not None and _strong_premium_pattern(feats))

    if history and listed:
        status = "sold_but_listed"
        headline = "Estimated current market value. This plate also appears in past auctions; that old sale price is shown below."
    elif history:
        status = "already_sold"
        age = _latest_sale_age_days(history)
        if age is not None and age <= 180:
            headline = (
                "This exact plate already sold. The estimate is based on that sale, "
                "not on more expensive similar plates in the same category."
            )
        else:
            headline = (
                "This exact plate sold before. The estimate starts from that sale, "
                "not something to ignore."
            )
    elif listed and not transferable:
        status = "not_transferable"
        headline = "This number is in stock but marked not transferable, so it may not be issuable."
    elif listed:
        status = "available"
        headline = "Estimated market value for this plate."
    elif distinguished:
        status = "not_listed"
        headline = "Estimated market value. Not in the unsold stock file; 1 to 4 digit plates are still distinguished under Abu Dhabi rules."
    else:
        status = "ordinary"
        headline = "Ordinary 5-digit plate, not a distinctive premium number. Priced like a general live auction, which usually stays in the low thousands."

    similar_left = _similar_unsold_count(inv, plate_type, int(category_id), int(n_digits))

    return {
        "status": status,
        "headline": headline,
        "distinguished": distinguished,
        "in_inventory": listed,
        "transferable": transferable,
        "distinction_grade": distinction_grade,
        "sold_history": history,
        "similar_unsold": similar_left,
    }


_ESTIMATE_CACHE: dict[tuple[int, str, int], dict] = {}


def _normalize_kind(plate_type: str, category_id: int) -> tuple[str, int]:
    plate_type = str(plate_type).lower().strip()
    if plate_type not in {"private", "motorcycle", "classic"}:
        raise ValueError("plate_type must be private, motorcycle, or classic")
    if plate_type == "classic":
        return plate_type, 0
    if plate_type == "motorcycle":
        return plate_type, 1
    return plate_type, int(category_id)


def estimate_price(
    number,
    plate_type: str = "private",
    category_id: int = 17,
    *,
    art: dict | None = None,
    sold: pd.DataFrame | None = None,
    inv: pd.DataFrame | None = None,
) -> dict:
    """Low / mid / high from the same path as the Estimate tab."""
    if art is None or sold is None or inv is None:
        art, sold, inv = load_artifacts()
    plate_type, category_id = _normalize_kind(plate_type, category_id)
    n = int(plate_str_safe(number))
    cache_key = (n, plate_type, category_id)
    hit = _ESTIMATE_CACHE.get(cache_key)
    if hit is not None:
        out = dict(hit)
        out["listing"] = dict(hit["listing"])
        out["blended"] = dict(hit["blended"])
        extra = hit.get("extra_why") or []
        out["extra_why"] = list(extra)
        return out
    row, feats = _feature_row(n, plate_type, category_id, art)
    listing = _listing_status(n, plate_type, category_id, feats["n_digits"], sold, inv, feats)
    premium = _is_premium_lot(feats, listing, plate_type)

    extra_why: list[str] = []
    if premium and plate_type == "private" and int(category_id) > 0:
        blended, blend_note, extra_why, comps = _price_from_mid_series(
            n, plate_type, int(category_id), feats, art, sold
        )
        conf_bucket = art["bucket_bounds"].get(f"{plate_type}:{feats['n_digits']}", {"n": 0})
    elif premium:
        raw = _predict_quantiles(row, art, feats["n_digits"])
        raw = _clip_to_bucket(raw, plate_type, feats["n_digits"], art)
        comps = find_comps(n, plate_type, category_id, feats, sold)
        blended, blend_note = _blend(raw, comps, feats["n_digits"])
        blended, echo_note = _apply_category_echo(blended, feats)
        if echo_note:
            blend_note = f"{blend_note} {echo_note}".strip()
        blended = _clip_to_bucket(blended, plate_type, feats["n_digits"], art)
        conf_bucket = art["bucket_bounds"].get(f"{plate_type}:{feats['n_digits']}", {"n": 0})
    else:
        comps = sold.head(0)
        blended, blend_note, extra_why = _general_market_price(feats, category_id)
        conf_bucket = {"n": 0}

    own_age = None
    if listing.get("sold_history"):
        blended, own_note, own_age = _anchor_to_own_sale(blended, listing["sold_history"])
        if own_note:
            blend_note = f"{own_note} {blend_note}".strip()
            extra_why = [
                "This plate's own past sale is the main proof",
                *extra_why,
            ]

    blended = {k: _round_money(v) for k, v in blended.items()}
    if blended["p10"] >= blended["p50"]:
        blended["p10"] = _round_money(blended["p50"] * 0.75)
    if blended["p90"] <= blended["p50"]:
        blended["p90"] = _round_money(blended["p50"] * 1.25)

    result = {
        "plate_type": plate_type,
        "category_id": int(category_id),
        "n_digits": int(feats["n_digits"]),
        "premium": bool(premium),
        "feats": feats,
        "listing": listing,
        "blended": blended,
        "mid": int(blended["p50"]),
        "low": int(blended["p10"]),
        "high": int(blended["p90"]),
        "blend_note": blend_note,
        "extra_why": extra_why,
        "comps": comps,
        "conf_bucket": conf_bucket,
        "own_age": own_age,
    }
    _ESTIMATE_CACHE[cache_key] = result
    return result


def predict_plate(
    number,
    plate_type: str = "private",
    category_id: int = 17,
    target_date: str | None = None,
) -> dict:
    priced = estimate_price(number, plate_type, category_id)
    plate_type = priced["plate_type"]
    category_id = priced["category_id"]
    feats = priced["feats"]
    listing = priced["listing"]
    premium = priced["premium"]
    blended = priced["blended"]
    blend_note = priced["blend_note"]
    extra_why = priced["extra_why"]
    comps = priced["comps"]
    conf_bucket = priced["conf_bucket"]
    own_age = priced["own_age"]
    art, _, _ = load_artifacts()
    if not premium:
        listing["headline"] = (
            "This is not a premium-auction number. "
            "Priced like a general 5-digit live lot, usually a few thousand dirhams."
        )

    key = f"{plate_type}:{feats['n_digits']}"
    bucket = art["bucket_bounds"].get(key, {"n": 0})
    n_comps = int(len(comps))
    conf = (
        "low"
        if not premium
        else _confidence(
            feats["n_digits"],
            n_comps,
            blended,
            int(conf_bucket.get("n", 0)),
            own_age,
        )
    )

    why = reasons(feats)
    if plate_type == "classic":
        title = "Classic"
        why.append("Classic red plate")
    elif plate_type == "motorcycle":
        title = "Motorcycle"
        why.append("Motorcycle")
    else:
        title = CATEGORY_TITLES.get(int(category_id), f"Category {category_id}")
        why.append(title)
    if listing["distinction_grade"] and listing["distinction_grade"] not in {"", "nan"}:
        why.append(f"Official pattern {listing['distinction_grade']}")
    if extra_why:
        why.extend(extra_why)
    if not premium:
        why.append("Not in the distinctive stock list")
        why.append("General auction lot, not a premium sale")

    comps_out = [
        _sale_record(
            r,
            category_id,
            extra={"match_why": getattr(r, "match_why", "similar plate")},
        )
        for r in comps.itertuples()
    ]

    trend = price_trend(
        plate_type,
        int(feats["n_digits"]),
        int(category_id),
        premium=premium,
        feats=feats,
    )
    base = {"mid": blended["p50"], "low": blended["p10"], "high": blended["p90"]}
    as_of = None
    if target_date:
        _, sold_df, _ = load_artifacts()
        as_of = as_of_estimate(base, trend, plate_type, int(feats["n_digits"]), target_date, sold_df)

    comp_mean = None
    if n_comps:
        avg = comps["sale_value"].mean()
        if pd.notna(avg):
            comp_mean = int(round(float(avg)))
    last_comp = None
    if n_comps and "sale_date" in comps.columns:
        mx = comps["sale_date"].max()
        if pd.notna(mx):
            last_comp = str(pd.Timestamp(mx).date())
    signals = {
        "sold": {
            "n_comps": n_comps,
            "mean": comp_mean,
            "median": comp_mean,
            "last_sale": last_comp,
            "own_sales": len(listing.get("sold_history") or []),
            "trend_direction": trend.get("direction"),
            "trend_pct": trend.get("pct"),
        },
        "stock": {
            "in_inventory": bool(listing.get("in_inventory")),
            "transferable": bool(listing.get("transferable", True)),
            "similar_unsold": int(listing.get("similar_unsold") or 0),
            "distinguished": bool(listing.get("distinguished")),
        },
        "calendar": (
            {
                "date": as_of["date"],
                "months_ahead": as_of["months_ahead"],
                "basis": as_of["basis"],
                "mid": as_of["mid"],
                "season_mean": as_of["season"].get("mean", as_of["season"].get("median")),
                "season_median": as_of["season"].get("mean", as_of["season"].get("median")),
                "season_n": as_of["season"]["n"],
            }
            if as_of
            else None
        ),
    }

    return {
        "plate": feats["plate_display"],
        "plate_type": plate_type,
        "category_id": int(category_id),
        "category_title": title,
        "n_digits": feats["n_digits"],
        "signature": feats["signature"],
        "low": blended["p10"],
        "mid": blended["p50"],
        "high": blended["p90"],
        "confidence": conf,
        "caveats": _caveats(
            plate_type=plate_type,
            n_digits=int(feats["n_digits"]),
            conf=conf,
            premium=premium,
        ),
        "blend_note": blend_note,
        "reasons": why,
        "comps": comps_out,
        "n_comps": n_comps,
        "book_for_length": bucket,
        "market": "premium" if premium else "general",
        "trend": trend,
        "as_of": as_of,
        "signals": signals,
        **listing,
    }
