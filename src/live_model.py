"""Our model, kept current: the auction model retrained with the marketplace's reading of every plate as an input.

The auction history stays the target: sale prices only. The marketplace model (src/market_model.py), which learns
from every listing PlateWatch scrapes, adds one input, `mkt`: what plates like this one ask today (log). The quantile
bank is the same as src/train.py's (p10 / p50 / p90; all, short, 3, 4 and 5 digits), with that one extra column.

Why an input and not more rows: tested on 2026 auction sales the model never saw (and with the listings of those
very plates left out of the marketplace model, so nothing leaks), history plus the marketplace input put 82% of
sales within 25% of the model's mid, against 80% for history alone. Adding the listings as if they were sales
made it worse (69-71%): an asking price is not a sale price. So the listings teach the model through `mkt` only.

Retrained in the background after the marketplace model (src/market_model.py's Trainer), at most every
LIVE_GAP_S, and whenever sales are added. The last one is saved to models/plate_model_live.joblib and predict.py
uses it from the next estimate on. With no marketplace model it falls back to the plain auction model.

Every retrain also writes the data it learnt from to data/live/ (CSV), for the live Excel view: the auction
history and the listings, side by side, with the marketplace's reading of each plate.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import market_model
from .clean import CATEGORY_TITLES, DATA_DIR, ORIGIN
from .features import FEATURE_COLUMNS, category_echo_features, category_prestige, extract_number_features, type_id

log = logging.getLogger("plates.live_model")

ROOT = Path(__file__).resolve().parents[1]
LIVE_PATH = Path(os.environ.get("PLATE_LIVE_MODEL_FILE") or ROOT / "models" / "plate_model_live.joblib")
LIVE_DIR = Path(os.environ.get("PLATE_LIVE_DIR") or DATA_DIR / "live")
VERSION = 1
FEATURES = FEATURE_COLUMNS + ["mkt"]
LIVE_GAP_S = 1800  # at most one retrain every 30 minutes (a retrain is ~20 s of work)
MIN_TEST = 300  # sales held out to check a retrain; fewer and the check says nothing

_LOCK = threading.Lock()
_STATE: dict[str, Any] = {"trained_ts": 0.0, "sales_sig": None, "market_trained_at": None}


# ------------------------------------------------------------------------------------------------ the sales


def _key(n: Any, kind: str, cat: Any) -> str:
    c = "classic" if kind == "classic" else "motorcycle" if kind == "motorcycle" else str(int(cat))
    return f"{kind}:{c}:{int(n)}"


def sales_frame(sold: pd.DataFrame, art: dict) -> pd.DataFrame:
    """Every auction sale (the sold book and hand-entered sales) with the features predict.py builds for an estimate."""
    dmap = art.get("distinction_map") or {}
    sig = art["signature_map"]
    other = art["other_id"]
    rows = []
    for r in sold[["plate_number", "plate_type", "category_id", "sale_value", "sale_date"]].itertuples(index=False):
        n, kind, cat = int(r.plate_number), str(r.plate_type), int(r.category_id)
        f = extract_number_features(n)
        f.update(category_echo_features(n, cat, kind))
        f["pattern_id"] = int(sig.get(f["signature"], other))
        f["category_id"] = cat
        f["type_id"] = type_id(kind)
        f["cat_prestige"] = category_prestige(cat, kind)
        f["distinction_code"] = int(dmap.get(str(n), dmap.get(n, 0)) or 0)
        day = pd.Timestamp(r.sale_date)
        f["months_from_start"] = (day.year - ORIGIN.year) * 12 + (day.month - ORIGIN.month)
        f.update(plate_number=n, plate_type=kind, sale_value=float(r.sale_value), sale_date=day, key=_key(n, kind, cat))
        rows.append(f)
    df = pd.DataFrame(rows)
    df["log_price"] = np.log1p(df["sale_value"])
    return df


def _readings(frame: pd.DataFrame, art_m: dict) -> np.ndarray:
    """The marketplace model's log ask for each plate in the frame."""
    recs = [
        {"plate_key": k, "plate_type": t, "category": ("classic" if t == "classic" else "motorcycle" if t == "motorcycle" else str(int(c))), "number": str(int(n)), "price": market_model.MIN_ASK}
        for k, n, t, c in zip(frame["key"], frame["plate_number"], frame["plate_type"], frame["category_id"])
    ]
    return market_model.readings(recs, art_m)


# ------------------------------------------------------------------------------------------------ training


def _fit_bank(frame: pd.DataFrame, features: list[str]) -> dict:
    import lightgbm as lgb

    from .train import CAT_FEATURES, LGB_PARAMS

    def fit(g: pd.DataFrame, extra: dict | None = None) -> dict:
        params = dict(LGB_PARAMS, n_jobs=2)
        params.update(extra or {})
        out = {}
        for name, alpha in (("p10", 0.10), ("p50", 0.50), ("p90", 0.90)):
            m = lgb.LGBMRegressor(objective="quantile", alpha=alpha, **params)
            m.fit(g[features], g["log_price"], categorical_feature=CAT_FEATURES)
            out[name] = m
        return out

    bank = {"all": fit(frame)}
    extras = {
        "short": dict(min_child_samples=8, num_leaves=8, n_estimators=200),
        "d3": dict(min_child_samples=12, num_leaves=16),
        "d4": dict(num_leaves=24),
        "d5": dict(num_leaves=24),
    }
    for key, mask in (("short", frame.n_digits <= 2), ("d3", frame.n_digits == 3), ("d4", frame.n_digits == 4), ("d5", frame.n_digits == 5)):
        g = frame[mask]
        if len(g) >= 40:
            bank[key] = fit(g, extras[key])
    return bank


def _bucket(n: int) -> str:
    return "short" if n <= 2 else "d3" if n == 3 else "d4" if n == 4 else "d5"


def _score(bank: dict, test: pd.DataFrame, features: list[str]) -> dict[str, Any]:
    """How close the mid comes to sales it never saw: share within 25%, mean error, typical miss in dirhams."""
    pred = np.empty(len(test))
    for key, g in test.groupby(test.n_digits.map(_bucket)):
        pred[test.index.get_indexer(g.index)] = bank.get(key, bank["all"])["p50"].predict(g[features])
    y = test["sale_value"].to_numpy()
    p = np.expm1(pred)
    ape = np.abs(p - y) / y
    return {
        "n": int(len(y)),
        "within_25": round(float(np.mean(ape <= 0.25)), 3),
        "mean_error": round(float(ape.mean()), 3),
        "typical_miss": int(np.median(np.abs(p - y))),
    }


def _split(sales: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Train on everything before the latest calendar year, test on that year (the way src/train.py does it); with
    too few sales in it, test on the latest fifth instead."""
    cut = pd.Timestamp(year=int(sales.sale_date.max().year), month=1, day=1)
    test = sales[sales.sale_date >= cut]
    if len(test) < MIN_TEST:
        cut = sales.sale_date.sort_values().iloc[int(len(sales) * 0.8)]
        test = sales[sales.sale_date >= cut]
    return sales[sales.sale_date < cut].reset_index(drop=True), test.reset_index(drop=True)


def train(listing_rows: list[dict] | None = None, *, save: bool = True) -> dict[str, Any]:
    """Retrain our model on the auction history with the marketplace's reading as an input, check it on the latest
    sales it did not see, and make it the model every estimate uses."""
    from . import predict

    started = time.monotonic()
    base, sold, _ = predict.base_artifacts()
    art_m = market_model.current()
    if art_m is None:
        raise market_model.TooFewListings("no marketplace model yet")
    rows = listing_rows if listing_rows is not None else market_model.last_rows()
    if listing_rows is None and not rows:
        try:
            rows = market_model.fetch_rows()  # a fresh desk has not read the listings yet
        except Exception:  # noqa: BLE001 - PlateWatch down: learn without the check against listings
            rows = []
    sales = sales_frame(sold, base)
    learn, test = _split(sales)

    # the check: the latest sales, scored by a model that saw neither them nor the listings of those plates
    held = set(test["key"])
    check = {}
    if rows:
        art_check = market_model.train([r for r in rows if r.get("plate_key") not in held], save=False, install=False)
        learn = learn.assign(mkt=_readings(learn, art_check))
        test = test.assign(mkt=_readings(test, art_check))
        check["with_market"] = _score(_fit_bank(learn, FEATURES), test, FEATURES)
    check["history_only"] = _score(_fit_bank(learn, FEATURE_COLUMNS), test, FEATURE_COLUMNS)

    sales = sales.assign(mkt=_readings(sales, art_m))
    bank = _fit_bank(sales, FEATURES)
    now = datetime.now(timezone.utc)
    art = {
        **{k: v for k, v in base.items() if k not in ("models",)},
        "models": bank,
        "features": FEATURES,
        "base_models": base["models"],
        "market": art_m,  # the marketplace model it learnt with: pricing reads the same one
        "live": {
            "version": VERSION,
            "trained_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "trained_ts": now.timestamp(),
            "n_sales": int(len(sales)),
            "n_listings": int(art_m.get("n_train") or 0),
            "market_trained_at": art_m.get("trained_at"),
            "check": check,
            "test_from": str(test.sale_date.min().date()) if len(test) else None,
            "seconds": round(time.monotonic() - started, 1),
        },
    }
    if save:
        _save(art)
    predict.use_live(art)
    with _LOCK:
        _STATE.update(trained_ts=now.timestamp(), sales_sig=sales_signature(sold), market_trained_at=art_m.get("trained_at"))
    try:
        write_document(sales, rows or [], art)
    except OSError as exc:  # the Excel view holding the file for a moment must never stop a retrain
        log.warning("live data document not written: %s", exc)
    return art


def _save(art: dict) -> None:
    import joblib

    LIVE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = LIVE_PATH.with_suffix(f".{os.getpid()}.tmp")
    joblib.dump(art, tmp)
    os.replace(tmp, LIVE_PATH)


def load_saved() -> dict | None:
    """The last live model on disk, when it matches this code."""
    if not LIVE_PATH.exists():
        return None
    try:
        import joblib

        art = joblib.load(LIVE_PATH)
    except Exception as exc:  # noqa: BLE001 - a damaged file means "retrain", not "crash"
        log.warning("live model on disk could not be read: %s", exc)
        return None
    if not isinstance(art, dict) or (art.get("live") or {}).get("version") != VERSION or art.get("features") != FEATURES:
        return None
    return art


def sales_signature(sold: pd.DataFrame) -> tuple:
    """Changes when a sale is added or the book is reloaded."""
    if sold is None or not len(sold):
        return (0,)
    return (int(len(sold)), str(pd.Timestamp(sold["sale_date"].max()).date()), int(sold["sale_value"].sum()))


def due(art_m: dict | None) -> bool:
    """A retrain is due when the marketplace model or the sales changed, at most every LIVE_GAP_S."""
    from . import predict

    if art_m is None:
        return False
    live = predict.live_info()
    if live is None:
        return True
    _, sold, _ = predict.base_artifacts()
    with _LOCK:
        changed_sales = _STATE.get("sales_sig") not in (None, sales_signature(sold))
        last = _STATE.get("trained_ts") or float(live.get("trained_ts") or 0)
        changed_market = (live.get("market_trained_at") or _STATE.get("market_trained_at")) != art_m.get("trained_at")
    if changed_sales:
        return True
    return changed_market and time.time() - last >= LIVE_GAP_S


def status() -> dict | None:
    from . import predict

    return predict.live_info()


# ------------------------------------------------------------------------------------------------ the live data document


def _cat_title(cat, kind) -> str:
    if kind != "private":
        return str(kind).title()
    return CATEGORY_TITLES.get(int(cat)) or f"Category {int(cat)}"


def write_document(sales: pd.DataFrame, rows: list[dict], art: dict) -> None:
    """The data our model learns from, for the live Excel view (it re-reads these files every minute):

    plates_live_data.csv   every auction sale and every priced listing, side by side, with the marketplace's
                           reading of each plate (what plates like it ask today).
    plates_live_model.csv  one line per fact: when it last learnt, from how much, and how close it gets."""
    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    art_m = market_model.current()
    out = pd.DataFrame(
        {
            "Source": "Auction history",
            "Plate": sales["plate_number"].astype(int),
            "Kind": sales["plate_type"].str.title(),
            "Category": [_cat_title(c, t) for c, t in zip(sales["category_id"], sales["plate_type"])],
            "Digits": sales["n_digits"].astype(int),
            "Price (AED)": sales["sale_value"].round().astype(int),
            "Price is": "Sold at auction",
            "Date": sales["sale_date"].dt.strftime("%Y-%m-%d"),
            "Market reading (AED)": np.round(np.exp(sales["mkt"].to_numpy()), -2).astype(int) if "mkt" in sales else 0,
        }
    )
    if rows:
        listed = market_model.frame(rows)
        if len(listed):
            lk = [r for r in rows if r.get("price") and float(r["price"]) >= market_model.MIN_ASK]
            dates = {str(r.get("plate_key")): str(r.get("listed_at") or r.get("first_seen") or "")[:10] for r in lk}
            reading = market_model.readings(rows, art_m) if art_m else np.full(len(listed), np.nan)
            reading = reading[: len(listed)] if len(reading) >= len(listed) else np.full(len(listed), np.nan)
            out_l = pd.DataFrame(
                {
                    "Source": "Marketplace listing",
                    "Plate": listed["plate_key"].str.split(":").str[-1].astype(int),
                    "Kind": listed["kind"].str.title(),
                    "Category": [_cat_title(c, k) for c, k in zip(listed["category_id"], listed["kind"])],
                    "Digits": listed["n_digits"].astype(int),
                    "Price (AED)": np.round(np.exp(listed["y"].to_numpy())).astype(int),
                    "Price is": "Asking",
                    "Date": [dates.get(k, "") for k in listed["plate_key"]],
                    "Market reading (AED)": np.where(np.isfinite(reading), np.round(np.exp(reading), -2), 0).astype(int),
                }
            )
            out = pd.concat([out, out_l], ignore_index=True)
    _atomic_csv(out, LIVE_DIR / "plates_live_data.csv")

    live = art["live"]
    check = live.get("check") or {}
    wm, ho = check.get("with_market") or {}, check.get("history_only") or {}
    facts = [
        ("Our model last learnt", live["trained_at"].replace("T", " ").replace("Z", " UTC")),
        ("Auction sales it learns from", f"{live['n_sales']:,}"),
        ("Listings it reads the market from", f"{live['n_listings']:,}"),
        ("Marketplace model last learnt", (live.get("market_trained_at") or "").replace("T", " ").replace("Z", " UTC")),
        ("Checked on sales it never saw, from", live.get("test_from") or ""),
        ("Within 25% of the real sale, with the market", f"{round(100 * wm['within_25'])}%" if wm else ""),
        ("Within 25% of the real sale, history only", f"{round(100 * ho['within_25'])}%" if ho else ""),
        ("Typical miss, with the market (AED)", f"{wm.get('typical_miss', 0):,}" if wm else ""),
        ("Rows in this view", f"{len(out):,}"),
        ("This view written", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")),
    ]
    if art_m:
        acc = (art_m.get("accuracy") or {}).get("overall") or {}
        facts.insert(4, ("Marketplace model: asks within 25% of its figure", f"{round(100 * acc.get('within_25', 0))}%"))
    _atomic_csv(pd.DataFrame(facts, columns=["What", "Now"]), LIVE_DIR / "plates_live_model.csv")


def _atomic_csv(df: pd.DataFrame, path: Path) -> None:
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    df.to_csv(tmp, index=False, encoding="utf-8-sig")
    for attempt in range(10):  # Excel reads the file for a moment each minute; try again rather than fail
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.5 * (attempt + 1))
    tmp.unlink(missing_ok=True)
    raise PermissionError(f"{path} stayed locked")
