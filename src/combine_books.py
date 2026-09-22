"""Combine old-category, auction, and inventory books; call out repeats.

Sheet 1 is every row from the listed files. Sheet 2 is plate+category+type
pairs that appear in more than one of those files.

Run from the repo root:

    py -3.12 -m src.combine_books
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from src.features import pattern_signature, plate_str

ROOT = Path(__file__).resolve().parents[1]
BOOKS_DIR = ROOT / "translated_files"
OUT_PATH = BOOKS_DIR / "combined_books.xlsx"
OWNERSHIP_OUT = BOOKS_DIR / "ownership_combined.xlsx"
TX_AUCTION_OUT = BOOKS_DIR / "tx_auction_combined.xlsx"

TX_FILE = "Ownership transactions.xlsx"
OLD_FILE = "Ownership old categories.xlsx"
AUCTION_FILE = "Premium numbers sold at auction.xlsx"
AUCTION_SHEETS = ("Private", "Motorcycles", "Classic")
INVENTORY_FILES = (
    "translated_Category 11.xlsx",
    "translated_Category 12.xlsx",
    "translated_Category 13.xlsx",
    "translated_Category 15.xlsx",
    "translated_Category 16.xlsx",
    "translated_Category 17.xlsx",
    "translated_Category 18.xlsx",
    "translated_Category 19.xlsx",
    "translated_Category 20.xlsx",
    "translated_Category 22.xlsx",
    "translated_Category 23.xlsx",
    "translated_Category 50.xlsx",
    "translated_Classic.xlsx",
    "translated_Motorcycle.xlsx",
)

HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(bold=True, color="FFFFFF", name="Calibri", size=11)

_WORD_NUMBERS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
    "eleventh": 11,
    "twelfth": 12,
    "thirteenth": 13,
    "fourteenth": 14,
    "fifteenth": 15,
    "sixteenth": 16,
    "seventeenth": 17,
    "eighteenth": 18,
    "nineteenth": 19,
    "twentieth": 20,
    "twenty-first": 21,
    "twenty first": 21,
    "twenty-second": 22,
    "twenty second": 22,
    "twenty-two": 22,
    "twenty two": 22,
    "twenty-third": 23,
    "twenty third": 23,
    "twenty-three": 23,
    "twenty three": 23,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "fifty": 50,
}

_ROMAN = {
    "i": 1,
    "ii": 2,
    "iii": 3,
    "iv": 4,
    "v": 5,
    "vi": 6,
    "vii": 7,
    "viii": 8,
    "ix": 9,
    "x": 10,
    "xi": 11,
    "xii": 12,
    "xiii": 13,
    "xiv": 14,
    "xv": 15,
    "xvi": 16,
    "xvii": 17,
    "xviii": 18,
    "xix": 19,
    "xx": 20,
    "xxi": 21,
    "xxii": 22,
    "xxiii": 23,
    "l": 50,
}

_WORD_KEYS = tuple(sorted(_WORD_NUMBERS, key=len, reverse=True))


def normalize_category(value: object) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    raw = str(value).strip()
    if not raw:
        return ""
    if raw.lower() == "red":
        return "Red"
    low = re.sub(r"[_/]+", " ", raw.lower())
    low = re.sub(r"\s+", " ", low).strip()
    if "categor" in low or "class" in low:
        found = re.search(r"(\d+)", low)
        if found:
            return f"Category {int(found.group(1))}"
        for word in _WORD_KEYS:
            if re.search(rf"\b{re.escape(word)}\b", low):
                return f"Category {_WORD_NUMBERS[word]}"
        found = re.search(r"\b([ivxl]+)\b", low)
        if found and found.group(1) in _ROMAN:
            return f"Category {_ROMAN[found.group(1)]}"
    return raw


def normalize_plate_type(value: object) -> str:
    text = "" if value is None or (isinstance(value, float) and pd.isna(value)) else str(value).strip().lower()
    if "motor" in text:
        return "Motorcycle"
    if "classic" in text:
        return "Classic"
    return "Private"


def normalize_digit_class(value: object, plate: object) -> str:
    digits = len(plate_str(plate))
    fallback = f"{digits}-digit"
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return fallback
    text = str(value).strip().lower()
    if not text:
        return fallback
    found = re.search(r"(\d)", text)
    if found:
        return f"{found.group(1)}-digit"
    words = {
        "one": 1,
        "single": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
    }
    for word, n in words.items():
        if word in text:
            return f"{n}-digit"
    return fallback


def is_blank(value: object) -> bool:
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except (ValueError, TypeError):
        return False
    text = str(value).strip()
    return text == "" or text in {"<NA>", "nan", "None", "NaT"}


def normalize_pattern(value: object, plate: object) -> str:
    if is_blank(value):
        return pattern_signature(plate_str(plate))
    return str(value).strip()


def pick_column(df: pd.DataFrame, *names: str) -> str | None:
    folded = {str(c).strip().lower(): c for c in df.columns}
    for name in names:
        hit = folded.get(name.lower())
        if hit is not None:
            return hit
    needles = [name.lower() for name in names]
    for col in df.columns:
        cl = str(col).strip().lower()
        if any(n in cl for n in needles):
            return col
    return None


def series_or_blank(df: pd.DataFrame, *names: str) -> pd.Series:
    col = pick_column(df, *names)
    if col is None:
        return pd.Series([pd.NA] * len(df), index=df.index)
    return df[col]


def file_label(filename: str, sheet: str | None = None) -> str:
    if filename == AUCTION_FILE and sheet:
        return f"Auction ({sheet})"
    if filename == OLD_FILE:
        return "Old categories"
    if filename == TX_FILE:
        return "Ownership transactions"
    if filename.startswith("translated_"):
        return filename.removeprefix("translated_").removesuffix(".xlsx")
    return filename


def normalize_frame(df: pd.DataFrame, filename: str, sheet: str, folder: str) -> pd.DataFrame:
    plates = series_or_blank(df, "Plate number", "Plate_Number", "Plate Number")
    out = pd.DataFrame(
        {
            "Folder": folder,
            "Source": file_label(filename, sheet),
            "Source file": filename,
            "Source sheet": sheet,
            "Plate number": pd.to_numeric(plates, errors="coerce"),
            "Category": series_or_blank(df, "Category", "Plate_Color", "Plate Color").map(normalize_category),
            "Plate type": series_or_blank(df, "Plate type", "Plate_Type", "Plate Type").map(normalize_plate_type),
            "Digit class": pd.NA,
            "Pattern": series_or_blank(df, "Pattern", "Distinction_Grade", "Distinction Grade"),
            "Plate source": series_or_blank(df, "Plate source", "Plate_Source", "Plate Source"),
            "Distinctiveness": series_or_blank(
                df, "Distinctiveness", "Distinction_Classification", "Distinction Classification"
            ),
            "Status": series_or_blank(df, "Status"),
            "Available for sale": series_or_blank(df, "Available_for_Sale", "Available for Sale"),
            "Sale value": pd.to_numeric(series_or_blank(df, "Sale Value", "Sale_Value", "قيمة البيع"), errors="coerce"),
            "Auction number": pd.to_numeric(
                series_or_blank(df, "Auction Number", "Auction_Number", "رقم المزاد"), errors="coerce"
            ),
            "Auction type": series_or_blank(df, "Auction Type", "Auction_Type", "نوع البيع"),
            "Sale type": series_or_blank(df, "Sale type", "Sale_Type"),
            "Date": pd.to_datetime(
                series_or_blank(df, "Transaction date", "Transaction Date", "Activation_Date", "Activation Date"),
                errors="coerce",
            ),
        }
    )
    out = out.dropna(subset=["Plate number"]).copy()
    out["Plate number"] = out["Plate number"].astype("int64")
    dclass_raw = series_or_blank(df, "Digit class", "Number_Classification", "Number Classification")
    dclass_raw = dclass_raw.reindex(out.index)
    out["Digit class"] = [
        normalize_digit_class(raw, plate) for raw, plate in zip(dclass_raw.tolist(), out["Plate number"].tolist())
    ]
    out["Pattern"] = [
        normalize_pattern(raw, plate) for raw, plate in zip(out["Pattern"].tolist(), out["Plate number"].tolist())
    ]
    out["Plate source"] = out["Plate source"].fillna("").replace("", "Abu Dhabi")
    return out.reset_index(drop=True)


def load_excel(path: Path, sheet: str) -> pd.DataFrame:
    return pd.read_excel(path, sheet_name=sheet)


def collect_auction_frames() -> list[pd.DataFrame]:
    auction_path = BOOKS_DIR / AUCTION_FILE
    xl = pd.ExcelFile(auction_path)
    frames = []
    for sheet in AUCTION_SHEETS:
        if sheet not in xl.sheet_names:
            raise SystemExit(f"Missing auction sheet {sheet} in {AUCTION_FILE}")
        frames.append(normalize_frame(load_excel(auction_path, sheet), AUCTION_FILE, sheet, "Auction"))
    return frames


def collect_ownership_sources() -> list[pd.DataFrame]:
    tx_path = BOOKS_DIR / TX_FILE
    old_path = BOOKS_DIR / OLD_FILE
    tx_sheet = pd.ExcelFile(tx_path).sheet_names[0]
    old_sheet = pd.ExcelFile(old_path).sheet_names[0]
    return [
        normalize_frame(load_excel(tx_path, tx_sheet), TX_FILE, tx_sheet, "Ownership transactions"),
        normalize_frame(load_excel(old_path, old_sheet), OLD_FILE, old_sheet, "Old categories"),
    ]


def collect_tx_auction_sources() -> list[pd.DataFrame]:
    tx_path = BOOKS_DIR / TX_FILE
    tx_sheet = pd.ExcelFile(tx_path).sheet_names[0]
    return [
        normalize_frame(load_excel(tx_path, tx_sheet), TX_FILE, tx_sheet, "Ownership transactions"),
        *collect_auction_frames(),
    ]


def collect_sources() -> list[pd.DataFrame]:
    frames = []
    old_path = BOOKS_DIR / OLD_FILE
    frames.append(normalize_frame(load_excel(old_path, "Ownership"), OLD_FILE, "Ownership", "Old categories"))
    frames.extend(collect_auction_frames())

    for name in INVENTORY_FILES:
        path = BOOKS_DIR / name
        if not path.exists():
            raise SystemExit(f"Missing {path}")
        sheet = pd.ExcelFile(path).sheet_names[0]
        frames.append(normalize_frame(load_excel(path, sheet), name, sheet, "Inventory"))
    return frames


def build_repeats(combo: pd.DataFrame) -> pd.DataFrame:
    grouped = combo.groupby(["Plate number", "Category", "Plate type"], dropna=False)
    summary = grouped.agg(
        Digit_class=("Digit class", "first"),
        Pattern=("Pattern", "first"),
        Times_seen=("Plate number", "size"),
        File_count=("Source", "nunique"),
        Folder_count=("Folder", "nunique"),
        Files=("Source", lambda s: ", ".join(dict.fromkeys(s.astype(str)))),
        Folders=("Folder", lambda s: ", ".join(dict.fromkeys(s.astype(str)))),
    ).reset_index()
    repeats = summary[summary["File_count"] >= 2].copy()
    repeats["Mentioned in"] = repeats["File_count"].map(lambda n: f"{int(n)} files")
    three = repeats["Folder_count"] == 3
    if three.any():
        repeats.loc[three, "Mentioned in"] = (
            repeats.loc[three, "Mentioned in"].astype(str) + " / all 3 folders"
        )
    repeats = repeats.rename(
        columns={
            "Digit_class": "Digit class",
            "Times_seen": "Times seen",
            "Files": "Files",
            "Folders": "Folders",
        }
    )
    repeats["_nd"] = repeats["Plate number"].map(lambda n: len(plate_str(n)))
    repeats = repeats.sort_values(
        ["Folder_count", "File_count", "_nd", "Plate number", "Category", "Plate type"],
        ascending=[False, False, True, True, True, True],
        kind="mergesort",
    )
    return repeats.drop(columns=["File_count", "Folder_count", "_nd"]).reset_index(drop=True)[
        [
            "Plate number",
            "Category",
            "Plate type",
            "Digit class",
            "Pattern",
            "Mentioned in",
            "Folders",
            "Files",
            "Times seen",
        ]
    ]


def strip_illegal_xml(value: object) -> object:
    if not isinstance(value, str):
        return value
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", value)


def naive_dates(series: pd.Series) -> pd.Series:
    out = pd.to_datetime(series, errors="coerce")
    tz = getattr(out.dt, "tz", None)
    if tz is not None:
        out = out.dt.tz_convert("UTC").dt.tz_localize(None)
    return out


def style_header(ws, last_col: int, last_row: int) -> None:
    for col in range(1, last_col + 1):
        cell = ws.cell(1, col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(last_col)}{last_row}"


def autosize(ws, widths: dict[int, float]) -> None:
    for col, width in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = width


def prepare_for_excel(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[col]):
            out[col] = naive_dates(out[col])
        elif out[col].dtype == object:
            out[col] = out[col].map(strip_illegal_xml)
    return out


def write_workbook(path: Path, combo: pd.DataFrame, repeats: pd.DataFrame) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    combo = prepare_for_excel(combo)
    repeats = prepare_for_excel(repeats)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        combo.to_excel(writer, sheet_name="Combination", index=False)
        repeats.to_excel(writer, sheet_name="Repetitions", index=False)
        combo_ws = writer.book["Combination"]
        style_header(combo_ws, combo.shape[1], len(combo) + 1)
        autosize(
            combo_ws,
            {
                1: 22,
                2: 24,
                3: 34,
                4: 14,
                5: 14,
                6: 14,
                7: 12,
                8: 12,
                9: 14,
                10: 18,
                11: 12,
                12: 16,
                13: 12,
                14: 16,
                15: 16,
                16: 22,
                17: 20,
                18: 20,
            },
        )
        combo_ws.sheet_properties.tabColor = "1F4E79"
        rep_ws = writer.book["Repetitions"]
        style_header(rep_ws, repeats.shape[1], max(len(repeats) + 1, 1))
        autosize(rep_ws, {1: 14, 2: 14, 3: 14, 4: 12, 5: 12, 6: 22, 7: 28, 8: 55, 9: 12})
        rep_ws.sheet_properties.tabColor = "C65911"
    return path


def export_combo(frames: list[pd.DataFrame], out_path: Path) -> Path:
    combo = pd.concat(frames, ignore_index=True)
    print(f"combined rows: {len(combo):,}")
    print("finding repetitions ...")
    repeats = build_repeats(combo)
    try:
        dest = write_workbook(out_path, combo, repeats)
    except PermissionError:
        dest = write_workbook(out_path.with_name(out_path.stem + "_new.xlsx"), combo, repeats)
        print(f"could not overwrite {out_path.name} (file is open)")
    print(f"wrote {dest}")
    print(f"  Combination: {len(combo):,}")
    print(f"  Repetitions: {len(repeats):,}")
    print(combo["Source"].value_counts().to_string())
    return dest


def main(argv: list[str] | None = None) -> None:
    job = (argv or [])[0] if argv else "inventory"
    if job in {"ownership", "tx"}:
        required = [BOOKS_DIR / TX_FILE, BOOKS_DIR / OLD_FILE]
        missing = [p for p in required if not p.exists()]
        if missing:
            raise SystemExit("Missing: " + ", ".join(str(p) for p in missing))
        print("loading ownership books ...")
        export_combo(collect_ownership_sources(), OWNERSHIP_OUT)
        return

    if job in {"tx-auction", "auction"}:
        required = [BOOKS_DIR / TX_FILE, BOOKS_DIR / AUCTION_FILE]
        missing = [p for p in required if not p.exists()]
        if missing:
            raise SystemExit("Missing: " + ", ".join(str(p) for p in missing))
        print("loading ownership transactions and auction books ...")
        export_combo(collect_tx_auction_sources(), TX_AUCTION_OUT)
        return

    required = [BOOKS_DIR / OLD_FILE, BOOKS_DIR / AUCTION_FILE, *[BOOKS_DIR / name for name in INVENTORY_FILES]]
    missing = [p for p in required if not p.exists()]
    if missing:
        raise SystemExit("Missing: " + ", ".join(str(p) for p in missing))

    print("loading sources ...")
    export_combo(collect_sources(), OUT_PATH)


if __name__ == "__main__":
    import sys

    main(sys.argv[1:] or ["inventory"])
