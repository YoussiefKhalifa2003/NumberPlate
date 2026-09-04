"""Load unsold distinctive plates from the category inventory files."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from .clean import CATEGORY_TITLES, DATA_DIR, ROOT

FILES_DIR = ROOT / "translated_files"
INV_PATH = DATA_DIR / "unsold.parquet"
EXAMPLES_PATH = DATA_DIR / "examples.json"
LOOKUP_PATH = DATA_DIR / "distinction_map.json"


def _category_from_name(name: str) -> tuple[str, int]:
    if "classic" in name.lower():
        return "classic", 0
    if "motorcycle" in name.lower():
        return "motorcycle", 1
    m = re.search(r"Category\s+(\d+)", name, re.I)
    if not m:
        raise ValueError(f"Cannot parse category from {name}")
    return "private", int(m.group(1))


def _load_one(path: Path) -> pd.DataFrame:
    plate_type, category_id = _category_from_name(path.name)
    df = pd.read_excel(path)
    out = pd.DataFrame(
        {
            "plate_number": df["Plate_Number"].astype(int),
            "plate_type": plate_type,
            "category_id": category_id,
            "distinction_grade": df["Distinction_Grade"].astype(str) if "Distinction_Grade" in df.columns else "",
            "distinction_code": (
                pd.to_numeric(df["Distinction_Code"], errors="coerce").fillna(-1).astype(int)
                if "Distinction_Code" in df.columns
                else -1
            ),
        }
    )
    out["category_title"] = out["category_id"].map(CATEGORY_TITLES).fillna(f"Category {category_id}")
    s = out["plate_number"].astype(str)
    out["n_digits"] = s.str.len()
    out["is_repdigit"] = s.map(lambda x: int(len(set(x)) == 1))
    if "غير قابل للصرف" in df.columns:
        flag = df["غير قابل للصرف"].astype(str).str.strip().str.upper()
        out["transferable"] = (flag != "Y").astype(int)
    else:
        out["transferable"] = 1
    if "Available_for_Sale" in df.columns:
        out["available_for_sale"] = (
            df["Available_for_Sale"].astype(str).str.strip().str.lower().eq("yes").astype(int)
        )
    else:
        out["available_for_sale"] = 1
    return out


def load_inventory_excels() -> pd.DataFrame:
    files = sorted(
        p
        for p in FILES_DIR.glob("*.xlsx")
        if p.name.startswith("translated_") and not p.name.startswith("~$")
    )
    if not files:
        raise FileNotFoundError(f"No inventory workbooks in {FILES_DIR}")
    parts = []
    for p in files:
        try:
            parts.append(_load_one(p))
        except PermissionError:
            continue
    if not parts:
        raise FileNotFoundError(f"No readable inventory workbooks in {FILES_DIR}")
    return pd.concat(parts, ignore_index=True)


def pick_examples(inv: pd.DataFrame, sold: pd.DataFrame, n: int = 8) -> list[dict]:
    sold_keys = set(
        zip(sold["plate_number"].astype(int), sold["plate_type"], sold["category_id"].astype(int))
    )
    keys = list(zip(inv["plate_number"].astype(int), inv["plate_type"], inv["category_id"].astype(int)))
    mask = [k not in sold_keys for k in keys]
    unsold = inv.loc[mask].copy()
    unsold = unsold[unsold["available_for_sale"] == 1]
    unsold = unsold[unsold["transferable"] == 1]

    picked: list[pd.Series] = []

    def take(frame: pd.DataFrame, count: int = 1) -> None:
        for _, row in frame.head(count).iterrows():
            picked.append(row)

    priv = unsold[unsold["plate_type"] == "private"]
    take(priv[(priv["n_digits"] == 3) & (priv["is_repdigit"] == 1)].sort_values("plate_number"))
    take(priv[(priv["n_digits"] == 4) & (priv["is_repdigit"] == 1)].sort_values("plate_number"))
    take(priv[(priv["n_digits"] == 2)].sort_values("plate_number"))
    take(priv[(priv["n_digits"] == 5) & (priv["is_repdigit"] == 1)].sort_values("plate_number"))
    seq = priv[priv["plate_number"].isin([12345, 23456, 34567, 45678, 54321, 1234, 2345])]
    take(seq.sort_values("n_digits"))
    take(priv[priv["plate_number"].isin([10000, 20000, 30000, 70000])])
    take(unsold[unsold["plate_type"] == "classic"].sort_values("n_digits"))
    take(unsold[(unsold["plate_type"] == "motorcycle") & (unsold["n_digits"] <= 3)].sort_values("n_digits"))

    out = []
    seen = set()
    for row in picked:
        key = (int(row.plate_number), row.plate_type, int(row.category_id))
        if key in seen:
            continue
        seen.add(key)
        out.append(
            {
                "plate_number": str(int(row.plate_number)),
                "plate_type": row.plate_type,
                "category_id": int(row.category_id),
                "label": str(int(row.plate_number)),
            }
        )
        if len(out) >= n:
            break
    if len(out) < n:
        for _, row in priv.sort_values(["n_digits", "plate_number"]).iterrows():
            key = (int(row.plate_number), row.plate_type, int(row.category_id))
            if key in seen:
                continue
            seen.add(key)
            out.append(
                {
                    "plate_number": str(int(row.plate_number)),
                    "plate_type": row.plate_type,
                    "category_id": int(row.category_id),
                    "label": str(int(row.plate_number)),
                }
            )
            if len(out) >= n:
                break
    return out


def distinction_lookup(inv: pd.DataFrame) -> dict[int, int]:
    def mode_or_neg(s: pd.Series) -> int:
        m = s.mode()
        if m.empty:
            return -1
        return int(m.iloc[0])

    g = inv.groupby("plate_number")["distinction_code"].agg(mode_or_neg)
    return {int(k): int(v) for k, v in g.items()}


def build_inventory(sold: pd.DataFrame | None = None, full: pd.DataFrame | None = None) -> pd.DataFrame:
    DATA_DIR.mkdir(exist_ok=True)
    if full is None:
        full = load_inventory_excels()
    lookup = distinction_lookup(full)
    LOOKUP_PATH.write_text(json.dumps({str(k): v for k, v in lookup.items()}), encoding="utf-8")
    inv = full
    if sold is None and (DATA_DIR / "sold.parquet").exists():
        sold = pd.read_parquet(DATA_DIR / "sold.parquet")
    if sold is not None:
        sold_keys = set(
            zip(sold["plate_number"].astype(int), sold["plate_type"], sold["category_id"].astype(int))
        )
        keep = [
            (int(n), t, int(c)) not in sold_keys
            for n, t, c in zip(inv["plate_number"], inv["plate_type"], inv["category_id"])
        ]
        inv = inv.loc[keep].copy()
        examples = pick_examples(inv, sold)
        EXAMPLES_PATH.write_text(json.dumps(examples, indent=2), encoding="utf-8")
    inv.to_parquet(INV_PATH, index=False)
    return inv


def inventory_path() -> Path:
    return INV_PATH
