"""The marketplace model: what sellers ask for a plate like this one.

It learns from every priced listing PlateWatch holds, across all the websites, with the same number features the
auction model reads (length, runs, pairs, palindromes, round zeros, the category echo, ...). A trainer thread
watches PlateWatch's feed and retrains when a plate is listed, re-priced, back or gone (at most every
RETRAIN_GAP_S, and at least every REFRESH_S), so the marketplace price follows the websites within minutes.

How a figure is made, with no medians anywhere:

- Target: the log of the asking price. Loss: Huber, so one absurd ask pulls the fit very little.
- Two passes. The first finds asks far off what every other listing says about plates like them (a typo such
  as AED 5,850,000 for a plain 4-digit plate) and leaves them out; the second pass is the model. A rare plate is
  never dropped only for being rare (see _plausible).
- The range comes from the model's own errors on listings it did not train on (5 folds), per kind and length:
  the 10th to the 90th percentile of those errors, so about 8 in 10 listings like this one ask inside it.

Asking prices are not sale prices. The auction model (src/train.py) learns from the sold book and never from
asks; the two meet only in src/price_sources.py, where each is weighed by how sure it is.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import threading
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import marketplace
from .features import FEATURE_COLUMNS, category_echo_features, category_prestige, extract_number_features, type_id

log = logging.getLogger("plates.market_model")

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = Path(os.environ.get("MARKET_MODEL_FILE") or ROOT / "models" / "market_model.joblib")  # tests point it elsewhere
VERSION = 1

MIN_ASK = marketplace.MIN_ASK
MIN_TRAIN = 200  # fewer priced listings than this is not enough to learn from
MIN_LIKE = 20  # listings of the same kind and length before the model prices a plate of that kind and length
MIN_FAMILY = 3  # and listings of the same kind, length and pattern family: under this the pattern is unknown to it
WIDE_AT = 30  # under this many listings like it, its range widens (see value)
TRIM = 1.2  # log distance: an ask more than e^1.2 (about 3.3 times) off what the other listings say is left out
FOLDS = 5
CHECK_S = 120  # how often the trainer looks at PlateWatch's feed
RETRAIN_GAP_S = 600  # at most one retrain every 10 minutes
REFRESH_S = 6 * 3600  # and at least one every 6 hours, news or not
PAGE = 500

CAT_FEATURES = ["pattern_id", "category_id", "type_id", "first_digit", "last_digit", "distinction_code"]
EXTRA_FEATURES = [
    *(f"n_d{d}" for d in range(10)),
    "lead2_same",
    "tail2_same",
    "lead3_same",
    "tail3_same",
    "pairs",
    "digit_sum",
    "mirror_tail",
    "repeat_head",
]
COLUMNS = [c for c in FEATURE_COLUMNS if c != "months_from_start"] + EXTRA_FEATURES

LGB_PARAMS = dict(
    objective="huber",
    alpha=0.9,
    n_estimators=600,
    learning_rate=0.04,
    num_leaves=31,
    min_child_samples=12,
    subsample=0.85,
    subsample_freq=1,
    colsample_bytree=0.85,
    verbosity=-1,
    random_state=7,
    n_jobs=2,
)

_ART: dict[str, Any] | None = None
_ART_LOCK = threading.Lock()
_LAST_ROWS: list[dict[str, Any]] = []  # the listings the current model learnt from (src/live_model.py reuses them)


class TooFewListings(Exception):
    """Not enough priced listings to learn from."""


# ------------------------------------------------------------------------------------------------ rows and features


def _kind_cat(plate_type: Any, category: Any) -> tuple[str, int] | None:
    kind = str(plate_type or "").lower()
    if kind == "classic":
        return kind, 0
    if kind == "motorcycle":
        return kind, 1
    if kind == "private":
        s = str(category or "")
        return (kind, int(s)) if s.isdigit() and int(s) > 0 else None
    return None


def _digits(number: Any) -> str:
    s = "".join(ch for ch in str(number or "") if ch.isdigit()).lstrip("0")
    return s if 0 < len(s) <= 5 else ""


def bucket_of(kind: str, n_digits: int) -> str:
    """The group a plate's range is read from: kind and length (classic and motorcycle as one group each)."""
    return kind if kind in ("classic", "motorcycle") else f"private:{min(max(int(n_digits), 1), 5)}"


def _extra(s: str) -> dict[str, int]:
    n = len(s)
    out = {f"n_d{d}": s.count(str(d)) for d in range(10)}
    out["lead2_same"] = int(n >= 2 and s[0] == s[1])
    out["tail2_same"] = int(n >= 2 and s[-1] == s[-2])
    out["lead3_same"] = int(n >= 3 and s[0] == s[1] == s[2])
    out["tail3_same"] = int(n >= 3 and s[-1] == s[-2] == s[-3])
    out["pairs"] = sum(1 for d in set(s) if s.count(d) == 2)
    out["digit_sum"] = sum(int(ch) for ch in s)
    out["mirror_tail"] = int(n == 5 and s[:2] == s[3:][::-1])
    out["repeat_head"] = int(n == 5 and s[:2] == s[3:])
    return out


def _feature_dict(num: str, kind: str, cat: int, dmap: dict) -> dict[str, Any]:
    f = extract_number_features(num)
    f.update(category_echo_features(num, cat, kind))
    f["category_id"] = int(cat)
    f["type_id"] = type_id(kind)
    f["cat_prestige"] = category_prestige(int(cat), kind)
    f["distinction_code"] = int(dmap.get(str(int(num)), 0) or 0)
    f.update(_extra(num))
    return f


def _distinction_map() -> dict:
    """The official distinctive-number grades the auction model also reads (from the unsold stock files)."""
    try:
        from . import predict

        art, _, _ = predict.load_artifacts()
        return art.get("distinction_map") or {}
    except Exception:  # noqa: BLE001 - a missing auction artifact must not stop the marketplace model
        return {}


def frame(rows: list[dict[str, Any]], dmap: dict | None = None) -> pd.DataFrame:
    """One row per priced plate: features, the log ask, and its kind / length / pattern family."""
    dmap = _distinction_map() if dmap is None else dmap
    out = []
    for r in rows:
        kc = _kind_cat(r.get("plate_type"), r.get("category"))
        num = _digits(r.get("number"))
        try:
            price = float(r.get("price") or 0)
        except (TypeError, ValueError):
            price = 0.0
        if not kc or not num or price < MIN_ASK:
            continue
        kind, cat = kc
        f = _feature_dict(num, kind, cat, dmap)
        f.update(
            plate_key=str(r.get("plate_key") or f"{kind}:{cat}:{num}"),
            kind=kind,
            family=marketplace.family_of(num),
            bucket=bucket_of(kind, len(num)),
            y=math.log(price),
        )
        out.append(f)
    return pd.DataFrame(out)


def _signature_map(signatures: pd.Series, min_count: int = 6) -> dict[str, int]:
    counts = signatures.value_counts()
    keep = sorted(str(s) for s in counts[counts >= min_count].index)
    mapping = {s: i for i, s in enumerate(keep)}
    mapping["OTHER"] = len(mapping)
    return mapping


def _matrix(df: pd.DataFrame, sig_map: dict[str, int]) -> pd.DataFrame:
    X = df.copy()
    X["pattern_id"] = [sig_map.get(str(s), sig_map["OTHER"]) for s in X["signature"]]
    X = X[COLUMNS].astype(float)
    for c in CAT_FEATURES:
        X[c] = X[c].astype(int)
    return X


def _folds(keys: pd.Series) -> np.ndarray:
    """Stable folds: a plate keeps its fold from one retrain to the next."""
    return np.array([int(hashlib.md5(str(k).encode()).hexdigest()[:8], 16) % FOLDS for k in keys])


# ------------------------------------------------------------------------------------------------ training


def _fit(X: pd.DataFrame, y: np.ndarray):
    import lightgbm as lgb

    model = lgb.LGBMRegressor(**LGB_PARAMS)
    model.fit(X, y, categorical_feature=CAT_FEATURES)
    return model


def _out_of_fold(X: pd.DataFrame, y: np.ndarray, folds: np.ndarray) -> np.ndarray:
    pred = np.empty(len(y), dtype=float)
    for k in range(FOLDS):
        test = folds == k
        if not test.any():
            continue
        train_rows = ~test
        pred[test] = _fit(X[train_rows], y[train_rows]).predict(X[test])
    return pred


def _plausible(data: pd.DataFrame, first: np.ndarray) -> np.ndarray:
    """Which asks to learn from: all but those more than TRIM (about 3.3 times) off what the first-pass model,
    trained on the other listings, expects. Only in groups of at least 30 listings (same kind, length, pattern
    family and number of different digits, so 45545 is judged with 44544, not with 35791), where the model has
    really seen the pattern: a rare plate (88888, 3333) is never dropped just because nothing else looks like it."""
    group = ["kind", "n_digits", "family", "unique_digits"]
    sizes = data.groupby(group)["y"].transform("size").to_numpy()
    far = np.abs(first - data["y"].to_numpy()) >= TRIM
    return ~(far & (sizes >= 30))


def _bands(res: np.ndarray, buckets: pd.Series) -> dict[str, list[float]]:
    """Per kind and length: the 10th and 90th percentile of the out-of-fold errors (log), so 8 in 10 inside."""
    out = {"all": [float(np.quantile(res, 0.10)), float(np.quantile(res, 0.90))]}
    b = buckets.to_numpy()
    for key in sorted(set(b)):
        r = res[b == key]
        if len(r) >= 30:
            out[key] = [float(np.quantile(r, 0.10)), float(np.quantile(r, 0.90))]
    return out


def _accuracy(y: np.ndarray, pred: np.ndarray, groups: pd.Series) -> dict[str, Any]:
    """How close the model gets to asks it did not train on: share within 25%, and the mean percentage error."""
    ape = np.abs(np.exp(pred) - np.exp(y)) / np.exp(y)

    def one(mask) -> dict[str, Any]:
        a = ape[mask]
        return {"n": int(mask.sum()), "within_25": round(float(np.mean(a <= 0.25)), 3), "mean_error": round(float(np.mean(a)), 3)}

    out = {"overall": one(np.ones(len(y), dtype=bool))}
    g = groups.to_numpy()
    out["by_group"] = {str(k): one(g == k) for k in sorted(set(g)) if (g == k).sum() >= 10}
    return out


def train(rows: list[dict[str, Any]] | None = None, *, event_id: Any = None, save: bool = True, install: bool = True) -> dict[str, Any]:
    """Learn from the listings (all of PlateWatch's priced plates when rows is None) and make it the current model.
    install=False learns without touching the current model (src/live_model.py's check)."""
    global _LAST_ROWS
    started = time.monotonic()
    if rows is None:
        rows = fetch_rows()
    data = frame(rows)
    if len(data) < MIN_TRAIN:
        raise TooFewListings(f"{len(data)} priced listings")
    data = data.reset_index(drop=True)
    sig_map = _signature_map(data["signature"])
    X = _matrix(data, sig_map)
    y = data["y"].to_numpy()
    folds = _folds(data["plate_key"])

    keep = _plausible(data, _out_of_fold(X, y, folds))
    kept = data[keep].reset_index(drop=True)
    Xk, yk, fk = X[keep].reset_index(drop=True), y[keep], folds[keep]
    second = _out_of_fold(Xk, yk, fk)
    res = yk - second
    model = _fit(Xk, yk)

    support = Counter(f"{r.kind}:{r.n_digits}:{r.family}" for r in kept.itertuples())
    support_cat = Counter(f"{r.kind}:{r.n_digits}:{r.family}:{r.category_id}" for r in kept.itertuples())
    support_len = Counter(f"{r.kind}:{r.n_digits}" for r in kept.itertuples())
    now = datetime.now(timezone.utc)
    art = {
        "version": VERSION,
        "model": model,
        "signature_map": sig_map,
        "bands": _bands(res, kept["bucket"]),
        "support": dict(support),
        "support_cat": dict(support_cat),
        "support_len": dict(support_len),
        "n_listings": int(len(data)),
        "n_train": int(len(kept)),
        "n_left_out": int((~keep).sum()),
        "accuracy": _accuracy(yk, second, kept["bucket"]),
        "trained_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "trained_ts": now.timestamp(),
        "event_id": event_id,
        "seconds": round(time.monotonic() - started, 1),
    }
    if install:
        if save:
            _save(art)
        _set(art)
        _LAST_ROWS = list(rows)
    return art


# ------------------------------------------------------------------------------------------------ the current model


def _set(art: dict[str, Any] | None) -> None:
    global _ART
    with _ART_LOCK:
        _ART = art


def _save(art: dict[str, Any]) -> None:
    import joblib

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = MODEL_PATH.with_suffix(f".{os.getpid()}.tmp")  # one per process: the live and a staging desk may both train
    joblib.dump(art, tmp)
    os.replace(tmp, MODEL_PATH)


def current() -> dict[str, Any] | None:
    """The model in use: the last one trained here, else the one on disk, else None."""
    global _ART
    if _ART is not None:
        return _ART
    with _ART_LOCK:
        if _ART is None and MODEL_PATH.exists():
            try:
                import joblib

                art = joblib.load(MODEL_PATH)
                if isinstance(art, dict) and art.get("version") == VERSION:
                    _ART = art
            except Exception as exc:  # noqa: BLE001 - a damaged file means "retrain", not "crash"
                log.warning("market model on disk could not be read: %s", exc)
        return _ART


def reset() -> None:
    """Forget the model in memory (tests)."""
    _set(None)


def info() -> dict[str, Any] | None:
    art = current()
    if art is None:
        return None
    return {
        "trained_at": art["trained_at"],
        "n_listings": art["n_listings"],
        "n_train": art["n_train"],
        "n_left_out": art["n_left_out"],
        "accuracy": art["accuracy"],
        "seconds": art.get("seconds"),
    }


def value(number: Any, plate_type: str = "private", category_id: Any = None) -> dict[str, Any]:
    """What sellers would ask for this plate, by the model.

    state: ok (mid / low / high), thin (too few listings of this kind and length), none (no model yet), bad (not a
    plate number). n_like: listings of the same kind, length and pattern family the model learnt from."""
    num = _digits(number)
    kc = _kind_cat(plate_type, category_id if plate_type == "private" else plate_type)
    if not num or not kc:
        return {"state": "bad"}
    kind, cat = kc
    art = current()
    if art is None:
        return {"state": "none"}
    n = len(num)
    fam = marketplace.family_of(num)
    like = int(art["support"].get(f"{kind}:{n}:{fam}", 0))
    like_cat = int(art["support_cat"].get(f"{kind}:{n}:{fam}:{cat}", 0))
    same_len = int(art["support_len"].get(f"{kind}:{n}", 0))
    base = {"n_like": like, "n_like_category": like_cat, "learned_from": art["n_train"], "trained_at": art["trained_at"]}
    if same_len < MIN_LIKE or like < MIN_FAMILY or (kind == "private" and n <= 2):
        return {"state": "thin", **base}
    X = _matrix(pd.DataFrame([_feature_dict(num, kind, cat, _distinction_map())]), art["signature_map"])
    p = float(art["model"].predict(X)[0])
    lo_q, hi_q = art["bands"].get(bucket_of(kind, n)) or art["bands"]["all"]
    # The band is what listings of this kind and length show. A pattern the model has seen only a few times is
    # less sure than that: widen by sqrt(WIDE_AT / listings like it), at most 3 times.
    sigma_base = (max(hi_q, 0.0) - min(lo_q, 0.0)) / (2 * 1.2816)  # how far one ask of this kind and length strays
    k = min(3.0, math.sqrt(WIDE_AT / like)) if like < WIDE_AT else 1.0
    lo_q, hi_q = min(lo_q, 0.0) * k, max(hi_q, 0.0) * k
    from .predict import _round_money

    mid = _round_money(math.exp(p))
    low = min(_round_money(math.exp(p + lo_q)), mid)
    high = max(_round_money(math.exp(p + hi_q)), mid)
    return {"state": "ok", "mid": mid, "low": low, "high": high, "sigma_base": sigma_base, **base}


# ------------------------------------------------------------------------------------------------ reading PlateWatch


def last_rows() -> list[dict[str, Any]]:
    """The listings the current model learnt from in this process (empty after a restart until the next retrain)."""
    return list(_LAST_ROWS)


def readings(recs: list[dict[str, Any]], art: dict[str, Any] | None = None) -> np.ndarray:
    """The model's log ask for each plate in recs, in order: NaN where a rec is not a plate it can read. The asking
    price on a rec is ignored: this is what plates like it ask, not what it asks."""
    art = art or current()
    out = np.full(len(recs), np.nan)
    if art is None or not recs:
        return out
    dmap = _distinction_map()
    feats, at = [], []
    for i, r in enumerate(recs):
        kc = _kind_cat(r.get("plate_type"), r.get("category"))
        num = _digits(r.get("number"))
        if kc and num:
            feats.append(_feature_dict(num, kc[0], kc[1], dmap))
            at.append(i)
    if feats:
        out[at] = art["model"].predict(_matrix(pd.DataFrame(feats), art["signature_map"]))
    return out


_READING: dict[tuple, float] = {}


def reading(number: Any, plate_type: str, category_id: Any, art: dict[str, Any] | None = None) -> float | None:
    """The model's log ask for one plate (None with no model): the input our model (src/live_model.py) reads."""
    art = art or current()
    if art is None:
        return None
    kind = str(plate_type or "private")
    cat = "classic" if kind == "classic" else "motorcycle" if kind == "motorcycle" else str(int(category_id or 0))
    key = (str(number), kind, cat, art.get("trained_at"))
    hit = _READING.get(key)
    if hit is None:
        v = readings([{"plate_type": kind, "category": cat, "number": str(number)}], art)[0]
        if not np.isfinite(v):
            return None
        if len(_READING) > 20_000:
            _READING.clear()
        hit = _READING[key] = float(v)
    return hit


def fetch_rows() -> list[dict[str, Any]]:
    """Every plate for sale with an asking price, from every website, page by page."""
    rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        data = marketplace._get("/api/plates", {"status": "active", "limit": PAGE, "offset": offset, "sort": "newest"}, timeout=30) or {}
        page = data.get("rows") or []
        rows += [r for r in page if r.get("price")]
        offset += PAGE
        if not page or offset >= int(data.get("total") or 0):
            return rows


def latest_event() -> Any:
    """The newest market event's id (new, re-priced, back, gone): when it moves, the listings changed."""
    feed = marketplace._get("/api/feed", {"limit": 1}) or []
    return feed[0].get("id") if feed else 0


# ------------------------------------------------------------------------------------------------ the trainer


class Trainer:
    """Retrains in the background when PlateWatch reports news. One per desk process."""

    def __init__(self) -> None:
        self.state = "idle"  # idle, training, learning (our model), waiting (PlateWatch down), error
        self.error: str | None = None
        self.live_error: str | None = None
        self.last_check: float | None = None
        self._thread: threading.Thread | None = None
        self._run = threading.Lock()

    def start(self) -> None:
        if os.environ.get("MARKET_MODEL_TRAINER", "on").lower() in ("0", "off", "false", "no"):
            return
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="market-model", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        time.sleep(3)
        while True:
            try:
                self.tick()
            except Exception as exc:  # noqa: BLE001 - keep the last good model and try again later
                self.state, self.error = "error", str(exc)
                log.warning("market model retrain failed: %s", exc)
            time.sleep(CHECK_S)

    def due(self, head: Any) -> bool:
        art = current()
        if art is None:
            return True
        age = time.time() - float(art.get("trained_ts") or 0)
        if age >= REFRESH_S:
            return True
        return art.get("event_id") != head and age >= RETRAIN_GAP_S

    def tick(self, force: bool = False) -> bool:
        """Retrain when the listings changed (or forced). True when a new model is in use."""
        if not self._run.acquire(blocking=False):
            return False
        try:
            self.last_check = time.time()
            try:
                head = latest_event()
            except marketplace.MarketDown:
                self.state = "waiting"
                return False
            if not force and not self.due(head):
                self.state = "idle"
                return False
            self.state = "training"
            try:
                train(event_id=head)
            except marketplace.MarketDown:
                self.state = "waiting"
                return False
            except TooFewListings as exc:
                self.state, self.error = "idle", str(exc)
                return False
            self.state, self.error = "idle", None
            return True
        finally:
            self._live()
            self._run.release()

    def _live(self) -> None:
        """After the marketplace model: retrain our model (src/live_model.py) when it is due."""
        if os.environ.get("PLATE_LIVE_MODEL", "on").lower() in ("0", "off", "false", "no"):
            return
        try:
            from . import live_model

            if live_model.due(current()):
                before = self.state
                self.state = "learning"
                live_model.train()
                self.state = before if before != "training" else "idle"
                self.live_error = None
        except Exception as exc:  # noqa: BLE001 - keep the last good model; the next tick tries again
            self.live_error = str(exc)
            if self.state == "learning":
                self.state = "idle"
            log.warning("our model retrain failed: %s", exc)

    def status(self) -> dict[str, Any]:
        return {"state": self.state, "error": self.error, "model": info()}


TRAINER = Trainer()
