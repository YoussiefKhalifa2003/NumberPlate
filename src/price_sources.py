"""Your price: the desk's three sources for one plate, joined into one price and one range.

    model    Our model (src/predict.py): what the plate would sell for at auction, learnt from the sold book.
    market   The marketplace (src/market_model.py + PlateWatch): what sellers ask. The plate's own asking price
             when it is listed; otherwise the marketplace model's figure for plates like it.
    social   Social media listening: not connected yet (another company provides it). Shown as pending and
             counted out until it delivers; add it here as a third part when it does.

How they are joined. Each source is a centre and an 80% range (10th to 90th percentile). A source counts by how
sure it is: inverse variance in log (a narrow range counts more than a wide one) times its trust (how much
evidence stands behind it: sales of plates like it, listings like it). Your price is the weighted average of the
centres in log (a weighted geometric mean). Your range is the 10th to 90th percentile of the weighted mix of the
sources, so it is tight when they agree and widens when they do not. No medians.
"""

from __future__ import annotations

import math
from typing import Any

from . import market_model, marketplace

Z80 = 1.2815516  # a normal's 90th percentile: a 10th-90th range is 2 * Z80 standard deviations wide
SIGMA_FLOOR = 0.08  # no source is ever treated as surer than about +/-10%
MODEL_TRUST = {"high": 1.0, "medium": 0.75, "low": 0.5}
GENERAL_TRUST = 0.3  # an ordinary 5-digit plate: the general-lot rule, not sales of plates like it
FAR = 1.2  # log: a plate's own ask more than ~3.3x off what plates like it ask is shown, not counted
CLOSE = 1.25  # sources within 25% of each other agree

SOURCES = ("model", "market", "social")


def _round(v: float) -> int:
    from .predict import _round_money

    return _round_money(v)


def _phi(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _sides(part: dict[str, Any]) -> tuple[float, float, float]:
    """Centre and the two half-widths (log), from mid / low / high, or from an explicit "sigma" when the shown
    range is not a spread (a listed plate's own asks)."""
    mu = math.log(max(float(part["mid"]), 1.0))
    if part.get("sigma"):
        s = max(float(part["sigma"]), SIGMA_FLOOR)
        return mu, s, s
    lo = math.log(max(float(part["low"]), 1.0))
    hi = math.log(max(float(part["high"]), 1.0))
    s_lo = max((mu - lo) / Z80, SIGMA_FLOOR)
    s_hi = max((hi - mu) / Z80, SIGMA_FLOOR)
    return mu, s_lo, s_hi


def _cdf(x: float, mu: float, s_lo: float, s_hi: float) -> float:
    """A two-sided normal in log: hits the source's low at 10%, its mid at 50%, its high at 90%."""
    return _phi((x - mu) / (s_lo if x < mu else s_hi))


def _mix_quantile(q: float, parts: list[tuple[float, float, float, float]]) -> float:
    lo = min(mu - 6 * s_lo for _, mu, s_lo, _ in parts)
    hi = max(mu + 6 * s_hi for _, mu, _, s_hi in parts)
    for _ in range(80):
        mid = (lo + hi) / 2
        if sum(w * _cdf(mid, mu, a, b) for w, mu, a, b in parts) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def blend(parts: list[dict[str, Any]]) -> dict[str, Any] | None:
    """One price and range from sources with mid / low / high / trust. Adds each part's share as "weight"."""
    usable = [p for p in parts if p.get("mid") and p.get("low") and p.get("high") and p.get("trust", 0) > 0]
    if not usable:
        return None
    rows = []
    for p in usable:
        mu, s_lo, s_hi = _sides(p)
        sigma = (s_lo + s_hi) / 2
        rows.append((p["trust"] / sigma**2, mu, s_lo, s_hi))
    total = sum(r[0] for r in rows)
    rows = [(w / total, mu, a, b) for w, mu, a, b in rows]
    for p, r in zip(usable, rows):
        p["weight"] = round(r[0], 3)
    if len(usable) == 1 and not usable[0].get("sigma"):
        only = usable[0]
        return {"mid": int(only["mid"]), "low": int(only["low"]), "high": int(only["high"])}
    centre = sum(w * mu for w, mu, _, _ in rows)
    mid = _round(math.exp(centre))
    low = min(_round(math.exp(_mix_quantile(0.10, rows))), mid)
    high = max(_round(math.exp(_mix_quantile(0.90, rows))), mid)
    return {"mid": mid, "low": low, "high": high}


# ------------------------------------------------------------------------------------------------ the three sources


def model_part(est: dict[str, Any]) -> dict[str, Any]:
    """Our model: the Estimate slip's own numbers."""
    premium = est.get("market") == "premium"
    conf = str(est.get("confidence") or "low")
    return {
        "key": "model",
        "state": "ok",
        "mid": int(est["mid"]),
        "low": int(est["low"]),
        "high": int(est["high"]),
        "confidence": conf,
        "premium": premium,
        "n_comps": int(est.get("n_comps") or 0),
        "own_sale": bool(est.get("sold_history")),
        "trust": MODEL_TRUST.get(conf, 0.5) if premium else GENERAL_TRUST,
    }


def _market_trust(n_like: int) -> float:
    if n_like >= 100:
        return 1.0
    if n_like >= 30:
        return 0.8
    if n_like >= 10:
        return 0.6
    return 0.4


def market_part(number: Any, plate_type: str = "private", category_id: Any = None) -> dict[str, Any]:
    """The marketplace: this plate's own asking price when it is listed, else what plates like it ask (the model).

    state: ok, thin (too few listings like it, and not listed), down (no model and PlateWatch not answering)."""
    out: dict[str, Any] = {"key": "market"}
    model = market_model.value(number, plate_type, category_id)
    try:
        listed = marketplace.listing_for(number, plate_type, category_id)
        out["live"] = True
    except marketplace.MarketDown:
        listed = None
        out["live"] = False
    out["listed"] = listed if listed and listed.get("listed") else None
    if listed and not listed.get("listed") and listed.get("last_ask"):
        out["was_listed"] = {"last_ask": listed["last_ask"], "gone_at": listed.get("gone_at")}
    for k in ("n_like", "learned_from", "trained_at"):
        if k in model:
            out[k] = model[k]
    if model.get("state") == "ok":
        out["similar"] = {"mid": model["mid"], "low": model["low"], "high": model["high"]}

    own = out["listed"]
    if own and own.get("asks"):
        ask = sum(own["asks"]) / len(own["asks"])
        far = model.get("state") == "ok" and model.get("n_like", 0) >= 30 and abs(math.log(ask / model["mid"])) >= FAR
        out["ask_far"] = bool(far)
        if not far:
            # Its own ask is the centre and its asks are what is shown. How far a price can sit from one ask is
            # what single asks of this kind and length show (the model's band, not widened).
            sig = model.get("sigma_base") if model.get("state") == "ok" else 0.25
            out.update(state="ok", basis="listed", mid=_round(ask), low=int(own["low"]), high=int(own["high"]), sigma=sig, trust=1.0)
            return out
    if model.get("state") == "ok":
        out.update(state="ok", basis="similar", mid=model["mid"], low=model["low"], high=model["high"], trust=_market_trust(int(model.get("n_like") or 0)))
        return out
    if model.get("state") == "none" and not out["live"]:
        out["state"] = "down"
    else:
        out["state"] = "thin"
    return out


def social_part() -> dict[str, Any]:
    return {"key": "social", "state": "pending"}


def for_plate(number: Any, plate_type: str = "private", category_id: Any = None, est: dict[str, Any] | None = None) -> dict[str, Any]:
    """All three sources for one plate and the price they make together."""
    if est is None:
        from .predict import predict_plate

        est = predict_plate(number, plate_type, int(category_id or 0) if plate_type == "private" else 0)
    kind = est["plate_type"]
    cat = est["category_id"] if kind == "private" else None
    parts = [model_part(est), market_part(est["plate"], kind, cat), social_part()]
    price = blend([p for p in parts if p.get("state") == "ok"])
    used = [p for p in parts if p.get("weight")]
    mids = [p["mid"] for p in used]
    agree = None
    if len(mids) >= 2:
        ratio = max(mids) / max(min(mids), 1)
        agree = {"close": ratio <= CLOSE, "ratio": round(ratio, 2)}
    for p in parts:
        p.pop("trust", None)
        p.pop("sigma", None)
        p.setdefault("weight", 0.0)
    return {
        "plate": est["plate"],
        "plate_type": kind,
        "category_id": est["category_id"],
        "price": price,
        "sources": parts,
        "used": len(used),
        "total": len(SOURCES),
        "agree": agree,
    }
