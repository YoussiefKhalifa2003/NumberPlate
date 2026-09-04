"""Load auction sales and normalise category names."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .features import extract_number_features, type_id, category_echo_features

ROOT = Path(__file__).resolve().parents[1]
AUCTION_PATH = ROOT / "translated_files" / "Premium numbers sold at auction.xlsx"
DATA_DIR = ROOT / "data"
ORIGIN = pd.Timestamp("2023-02-01")

# Every English label that appears in the auction book, mapped once.
CATEGORY_LABELS = {
    "First Category": 1,
    "Category II": 2,
    "Category V": 5,
    "Category VI": 6,
    "Class Ten": 10,
    "Category XI": 11,
    "Twelfth Category": 12,
    "Class XIII": 13,
    "Fourteenth Category": 14,
    "Fifteenth Category": 15,
    "Category Sixteen": 16,
    "Seventeenth Category": 17,
    "Eighteenth Category": 18,
    "Nineteenth Category": 19,
    "Category 20": 20,
    "Category Twenty-first": 21,
    "Category Twenty-Two": 22,
    "Category Twenty-Three": 23,
    "Class 50": 50,
    "Red": 0,
}

CATEGORY_TITLES = {
    0: "Classic",
    1: "Category 1",
    2: "Category 2",
    5: "Category 5",
    6: "Category 6",
    10: "Category 10",
    11: "Category 11",
    12: "Category 12",
    13: "Category 13",
    14: "Category 14",
    15: "Category 15",
    16: "Category 16",
    17: "Category 17",
    18: "Category 18",
    19: "Category 19",
    20: "Category 20",
    21: "Category 21",
    22: "Category 22",
    23: "Category 23",
    50: "Category 50",
}


def _date_col(df: pd.DataFrame) -> str:
    for c in df.columns:
        if "Date" in str(c) or "تاريخ" in str(c):
            return c
    raise KeyError("No transaction date column")


def _load_sheet(path: Path, sheet: str, plate_type: str) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name=sheet)
    date_col = _date_col(df)
    out = pd.DataFrame(
        {
            "plate_number": df["Plate Number"].astype(int),
            "sale_value": df["Sale Value"].astype(int),
            "sale_date": pd.to_datetime(df[date_col]),
            "plate_type": plate_type,
            "color_raw": df["Plate Color"].astype(str),
            "auction_type": df["Auction Type"].astype(str),
            "auction_number": df["Auction Number"].astype(int),
            "plate_source": df["Plate Source"].astype(str) if "Plate Source" in df.columns else "Abu Dhabi",
        }
    )
    if plate_type == "classic":
        out["category_id"] = 0
    else:
        out["category_id"] = out["color_raw"].map(CATEGORY_LABELS)
    missing = out["category_id"].isna()
    if missing.any():
        unknown = sorted(out.loc[missing, "color_raw"].unique())
        raise ValueError(f"Unmapped plate colours in {sheet}: {unknown}")
    out["category_id"] = out["category_id"].astype(int)
    out["category_title"] = out["category_id"].map(CATEGORY_TITLES)
    out["type_id"] = type_id(plate_type)
    out["months_from_start"] = (
        (out["sale_date"].dt.year - ORIGIN.year) * 12
        + (out["sale_date"].dt.month - ORIGIN.month)
    )
    out["electronic"] = (out["auction_type"] == "Electronic Auction").astype(int)
    return out


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    rows = [extract_number_features(n) for n in df["plate_number"]]
    feats = pd.DataFrame(rows)
    # Stable ids for the tree model (signature is high-cardinality).
    sig_codes, uniques = pd.factorize(feats["signature"], sort=True)
    feats["pattern_id"] = sig_codes
    combined = pd.concat([df.reset_index(drop=True), feats], axis=1)
    echo = pd.DataFrame(
        [
            category_echo_features(n, c, t)
            for n, c, t in zip(combined["plate_number"], combined["category_id"], combined["plate_type"])
        ]
    )
    combined = pd.concat([combined, echo], axis=1)
    combined.attrs["signatures"] = list(uniques)
    return combined


def load_sales(include_live: bool = True) -> pd.DataFrame:
    parts = [
        _load_sheet(AUCTION_PATH, "Private", "private"),
        _load_sheet(AUCTION_PATH, "Motorcycles", "motorcycle"),
        _load_sheet(AUCTION_PATH, "Classic", "classic"),
    ]
    df = pd.concat(parts, ignore_index=True)
    if not include_live:
        df = df[df["electronic"] == 1].copy()
    df = add_features(df)
    df["log_price"] = np.log1p(df["sale_value"])
    return df


def signature_table(sales: pd.DataFrame) -> dict[str, int]:
    return {sig: i for i, sig in enumerate(sorted(sales["signature"].unique()))}
