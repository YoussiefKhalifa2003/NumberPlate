"""Train quantile models on log sale price. Time-split for honesty, then refit on all sales."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd

from .clean import DATA_DIR, load_sales
from .features import FEATURE_COLUMNS, category_prestige

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models"

LGB_PARAMS = dict(
    n_estimators=450,
    learning_rate=0.05,
    num_leaves=20,
    min_child_samples=18,
    subsample=0.85,
    colsample_bytree=0.85,
    max_depth=6,
    verbosity=-1,
    random_state=42,
)


def _encode_signatures(sales: pd.DataFrame, min_count: int = 6) -> tuple[pd.DataFrame, dict[str, int]]:
    counts = sales["signature"].value_counts()
    keep = set(counts[counts >= min_count].index)
    mapped = sales["signature"].where(sales["signature"].isin(keep), other="OTHER")
    codes, uniques = pd.factorize(mapped, sort=True)
    sales = sales.copy()
    sales["pattern_id"] = codes
    mapping = {sig: int(i) for i, sig in enumerate(uniques)}
    if "OTHER" not in mapping:
        mapping["OTHER"] = len(mapping)
    return sales, mapping


CAT_FEATURES = ["pattern_id", "category_id", "type_id", "first_digit", "last_digit", "distinction_code"]


def _bucket(n_digits: int) -> str:
    if n_digits <= 2:
        return "short"
    if n_digits == 3:
        return "d3"
    if n_digits == 4:
        return "d4"
    return "d5"


def _xy(df: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    return df[FEATURE_COLUMNS], df["log_price"].to_numpy()


def _fit_quantiles(X: pd.DataFrame, y: np.ndarray, extra: dict | None = None) -> dict[str, lgb.LGBMRegressor]:
    params = dict(LGB_PARAMS)
    if extra:
        params.update(extra)
    models = {}
    for name, alpha in [("p10", 0.10), ("p50", 0.50), ("p90", 0.90)]:
        model = lgb.LGBMRegressor(objective="quantile", alpha=alpha, **params)
        model.fit(X, y, categorical_feature=CAT_FEATURES)
        models[name] = model
    return models


def _fit_bank(df: pd.DataFrame) -> dict:
    bank = {"all": _fit_quantiles(*_xy(df))}
    slices = {
        "short": df[df["n_digits"] <= 2],
        "d3": df[df["n_digits"] == 3],
        "d4": df[df["n_digits"] == 4],
        "d5": df[df["n_digits"] == 5],
    }
    extras = {
        "short": dict(min_child_samples=8, num_leaves=8, n_estimators=200),
        "d3": dict(min_child_samples=12, num_leaves=16),
        "d4": dict(num_leaves=24),
        "d5": dict(num_leaves=24),
    }
    for key, g in slices.items():
        if len(g) < 40:
            continue
        bank[key] = _fit_quantiles(*_xy(g), extras.get(key))
    return bank


def _predict_log(bank: dict, df: pd.DataFrame) -> np.ndarray:
    pred = np.empty(len(df), dtype=float)
    idx = df.index.to_numpy()
    pos = {ix: i for i, ix in enumerate(idx)}
    for key, g in df.groupby(df["n_digits"].map(_bucket)):
        models = bank.get(key, bank["all"])
        pred[[pos[i] for i in g.index]] = models["p50"].predict(g[FEATURE_COLUMNS])
    return pred


def _metrics(y_true_aed: np.ndarray, y_pred_aed: np.ndarray) -> dict[str, float]:
    err = np.abs(y_true_aed - y_pred_aed)
    ape = err / np.clip(y_true_aed, 1, None)
    rmsle = float(np.sqrt(np.mean((np.log1p(y_true_aed) - np.log1p(np.clip(y_pred_aed, 0, None))) ** 2)))
    return {
        "n": int(len(y_true_aed)),
        "medae": float(np.median(err)),
        "mae": float(np.mean(err)),
        "mape": float(np.mean(ape)),
        "rmsle": rmsle,
    }


def _eval_split(bank: dict, df: pd.DataFrame) -> dict:
    if df.empty:
        return {}
    pred = np.expm1(_predict_log(bank, df))
    out: dict = {"overall": _metrics(df["sale_value"].to_numpy(), pred)}
    by_digits = {}
    for d, g in df.groupby("n_digits"):
        p = np.expm1(_predict_log(bank, g))
        by_digits[str(int(d))] = _metrics(g["sale_value"].to_numpy(), p)
    out["by_digits"] = by_digits
    by_type = {}
    for t, g in df.groupby("plate_type"):
        p = np.expm1(_predict_log(bank, g))
        by_type[str(t)] = _metrics(g["sale_value"].to_numpy(), p)
    out["by_type"] = by_type
    return out


def _bucket_bounds(sales: pd.DataFrame) -> dict[str, dict]:
    bounds = {}
    for (ptype, digits), g in sales.groupby(["plate_type", "n_digits"]):
        bounds[f"{ptype}:{int(digits)}"] = {
            "min": int(g["sale_value"].min()),
            "p10": int(g["sale_value"].quantile(0.10)),
            "median": int(g["sale_value"].median()),
            "p90": int(g["sale_value"].quantile(0.90)),
            "max": int(g["sale_value"].max()),
            "n": int(len(g)),
        }
    return bounds


def _market_snapshot(sales: pd.DataFrame) -> dict:
    private = sales[sales["plate_type"] == "private"]
    by_digits = (
        private.groupby("n_digits")["sale_value"]
        .agg(n="count", median="median", p10=lambda s: s.quantile(0.1), p90=lambda s: s.quantile(0.9))
        .reset_index()
    )
    pattern_rows = []
    for label, mask in [
        ("All same digits", private["is_repdigit"] == 1),
        ("Palindrome", (private["is_palindrome"] == 1) & (private["is_repdigit"] == 0)),
        ("Rising sequence", private["is_ascending"] == 1),
        ("Falling sequence", private["is_descending"] == 1),
        ("Round (3+ zeros)", private["trailing_zeros"] >= 3),
        ("Paired 4-digit", (private["is_aabb"] + private["is_abab"] + private["is_abba"]) > 0),
    ]:
        g = private[mask]
        if g.empty:
            continue
        pattern_rows.append(
            {
                "label": label,
                "n": int(len(g)),
                "median": int(g["sale_value"].median()),
            }
        )
    by_cat = (
        private.groupby(["category_id", "category_title"])["sale_value"]
        .agg(n="count", median="median")
        .reset_index()
        .sort_values("median", ascending=False)
    )
    return {
        "n_sales": int(len(sales)),
        "n_private": int(len(private)),
        "n_motorcycle": int((sales.plate_type == "motorcycle").sum()),
        "n_classic": int((sales.plate_type == "classic").sum()),
        "date_min": str(sales["sale_date"].min().date()),
        "date_max": str(sales["sale_date"].max().date()),
        "private_median": int(private["sale_value"].median()),
        "private_total": int(private["sale_value"].sum()),
        "by_digits": by_digits.to_dict(orient="records"),
        "by_pattern": pattern_rows,
        "by_category": [
            {
                "category_id": int(r.category_id),
                "title": r.category_title,
                "n": int(r.n),
                "median": int(r.median),
            }
            for r in by_cat.itertuples()
        ],
        "year_trend": [
            {
                "year": int(y),
                "n": int(len(g)),
                "median": int(g["sale_value"].median()),
            }
            for y, g in private.groupby(private["sale_date"].dt.year)
        ],
    }


def train() -> dict:
    DATA_DIR.mkdir(exist_ok=True)
    MODEL_DIR.mkdir(exist_ok=True)

    sales = load_sales(include_live=True)
    sales, sig_map = _encode_signatures(sales)

    from .inventory import LOOKUP_PATH, build_inventory, distinction_lookup, load_inventory_excels

    full_inv = load_inventory_excels()
    lookup = distinction_lookup(full_inv)
    sales["cat_prestige"] = [
        category_prestige(int(c), t) for c, t in zip(sales["category_id"], sales["plate_type"])
    ]
    sales["distinction_code"] = sales["plate_number"].map(lookup).fillna(0).astype(int)

    train_df = sales[sales["sale_date"] < "2025-01-01"]
    val_df = sales[(sales["sale_date"] >= "2025-01-01") & (sales["sale_date"] < "2026-01-01")]
    test_df = sales[sales["sale_date"] >= "2026-01-01"]

    holdout_models = _fit_bank(train_df)
    report = {
        "val_2025": _eval_split(holdout_models, val_df),
        "test_2026": _eval_split(holdout_models, test_df),
        "note": "Holdout models trained on 2023 to 2024 only. Production model is refit on every sale. Digit-length models are used when enough sales exist.",
    }

    prod_models = _fit_bank(sales)
    importances = dict(
        zip(FEATURE_COLUMNS, [float(x) for x in prod_models["all"]["p50"].feature_importances_])
    )
    report["feature_importance"] = dict(
        sorted(importances.items(), key=lambda kv: kv[1], reverse=True)
    )
    report["production_self_fit"] = _eval_split(prod_models, sales)

    slim = sales[
        [
            "plate_number",
            "plate_display",
            "plate_type",
            "category_id",
            "category_title",
            "sale_value",
            "sale_date",
            "n_digits",
            "is_repdigit",
            "is_palindrome",
            "is_ascending",
            "is_descending",
            "trailing_zeros",
            "max_freq",
            "max_run",
            "signature",
            "pattern_id",
            "auction_type",
            "auction_number",
            "distinction_code",
            "cat_prestige",
            "cat_echo_score",
            "cat_wrap",
            "cat_repeat",
            "plate_source",
            "color_raw",
        ]
    ].copy()
    slim.to_parquet(DATA_DIR / "sold.parquet", index=False)

    inv = build_inventory(slim, full=full_inv)
    LOOKUP_PATH.write_text(json.dumps({str(k): v for k, v in lookup.items()}), encoding="utf-8")
    inv_cats = (
        inv[inv["plate_type"] == "private"][["category_id", "category_title"]]
        .drop_duplicates()
    )
    sale_cats = sales[sales["plate_type"] == "private"][["category_id", "category_title"]].drop_duplicates()
    cats = (
        pd.concat([sale_cats, inv_cats], ignore_index=True)
        .drop_duplicates("category_id")
        .sort_values("category_id")
        .to_dict(orient="records")
    )

    artifact = {
        "models": prod_models,
        "signature_map": sig_map,
        "other_id": sig_map["OTHER"],
        "distinction_map": {str(k): int(v) for k, v in lookup.items()},
        "bucket_bounds": _bucket_bounds(sales),
        "max_months": int(sales["months_from_start"].max()),
        "categories": cats,
    }
    joblib.dump(artifact, MODEL_DIR / "plate_model.joblib")

    snapshot = _market_snapshot(sales)
    snapshot["n_unsold"] = int(len(inv))
    snapshot["holdout"] = {
        "val_2025": report["val_2025"].get("overall", {}),
        "test_2026": report["test_2026"].get("overall", {}),
        "test_2026_by_digits": report["test_2026"].get("by_digits", {}),
    }
    (MODEL_DIR / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (DATA_DIR / "market.json").write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    result = train()
    print(json.dumps(result["val_2025"].get("overall", {}), indent=2))
    print("2026 holdout by digits:")
    print(json.dumps(result["test_2026"].get("by_digits", {}), indent=2))
    print("Saved models/plate_model.joblib")
