"""List plate+category pairs that repeat across the three translated books.

Only rows that appear in 2 or 3 files are written. Run from the repo root:

    py -3.12 -m src.compare_books
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from src.features import pattern_signature, plate_str

ROOT = Path(__file__).resolve().parents[1]
BOOKS_DIR = ROOT / "translated_files"
OUT_PATH = BOOKS_DIR / "cross_file_matches.xlsx"

FILES = (
    ("Ownership transactions.xlsx", "Ownership transactions"),
    ("Ownership old categories.xlsx", "Old categories"),
    ("Distinctive plate transfers.xlsx", "Transfers"),
)

HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(bold=True, color="FFFFFF", name="Calibri", size=11)
THREE_FILL = PatternFill("solid", fgColor="C6EFCE")
THREE_FONT = Font(name="Calibri", size=11, color="006100", bold=True)
TWO_FILL = PatternFill("solid", fgColor="FFF2CC")
TWO_FONT = Font(name="Calibri", size=11, color="9C5700", bold=True)


def cat_sort_key(value: object) -> tuple:
    text = "" if value is None or (isinstance(value, float) and pd.isna(value)) else str(value)
    if text == "Red":
        return (9999, text)
    found = re.search(r"(\d+)", text)
    if found:
        return (int(found.group(1)), text)
    return (10000, text)


def load_book(filename: str) -> pd.DataFrame:
    df = pd.read_excel(BOOKS_DIR / filename)
    out = pd.DataFrame(
        {
            "plate": df["Plate number"].astype("int64"),
            "category": df["Category"].astype(str),
            "dclass": df["Digit class"].astype(str),
        }
    )
    if "Pattern" in df.columns:
        out["pattern"] = df["Pattern"].astype(str)
    else:
        out["pattern"] = out["plate"].map(lambda n: pattern_signature(plate_str(n)))
    return out.drop_duplicates(["plate", "category"])


def keys(df: pd.DataFrame) -> set[tuple[int, str]]:
    return set(zip(df["plate"].tolist(), df["category"].tolist()))


def lookup(df: pd.DataFrame, column: str) -> dict[tuple[int, str], str]:
    return df.set_index(["plate", "category"])[column].to_dict()


def build_repeats(tx: pd.DataFrame, old: pd.DataFrame, tr: pd.DataFrame) -> pd.DataFrame:
    tx_keys, old_keys, tr_keys = keys(tx), keys(old), keys(tr)
    dclass = {**lookup(tr, "dclass"), **lookup(old, "dclass"), **lookup(tx, "dclass")}
    pattern = {**lookup(old, "pattern"), **lookup(tx, "pattern"), **lookup(tr, "pattern")}
    rows = []
    for plate, category in tx_keys | old_keys | tr_keys:
        in_tx, in_old, in_tr = (plate, category) in tx_keys, (plate, category) in old_keys, (plate, category) in tr_keys
        n = int(in_tx) + int(in_old) + int(in_tr)
        if n < 2:
            continue
        names = []
        if in_tx:
            names.append(FILES[0][1])
        if in_old:
            names.append(FILES[1][1])
        if in_tr:
            names.append(FILES[2][1])
        key = (plate, category)
        rows.append(
            {
                "Plate number": plate,
                "Category": category,
                "Digit class": dclass.get(key, f"{len(plate_str(plate))}-digit"),
                "Pattern": pattern.get(key, pattern_signature(plate_str(plate))),
                "Mentioned in": "All 3 files" if n == 3 else "2 files",
                "Files": ", ".join(names),
            }
        )
    out = pd.DataFrame(rows)
    out["_nd"] = out["Plate number"].map(lambda n: len(plate_str(n)))
    out["_ck"] = out["Category"].map(cat_sort_key)
    out["_n"] = out["Mentioned in"].map(lambda s: 0 if s == "All 3 files" else 1)
    out = out.sort_values(["_n", "_nd", "Plate number", "_ck"], kind="mergesort")
    return out.drop(columns=["_nd", "_ck", "_n"]).reset_index(drop=True)


def style_sheet(ws) -> None:
    for col in range(1, ws.max_column + 1):
        cell = ws.cell(1, col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"
    mentioned = next(col for col in range(1, ws.max_column + 1) if ws.cell(1, col).value == "Mentioned in")
    letter = get_column_letter(mentioned)
    rng = f"{letter}2:{letter}{ws.max_row}"
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"All 3 files"'], fill=THREE_FILL, font=THREE_FONT))
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"2 files"'], fill=TWO_FILL, font=TWO_FONT))
    widths = {1: 14, 2: 14, 3: 12, 4: 12, 5: 14, 6: 46}
    for col, width in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = width
    table = Table(displayName="Repeats", ref=f"A1:{get_column_letter(ws.max_column)}{ws.max_row}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(table)


def write_workbook(path: Path, repeats: pd.DataFrame) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        repeats.to_excel(writer, sheet_name="Repeats", index=False)
        style_sheet(writer.book["Repeats"])
    return path


def main() -> None:
    missing = [BOOKS_DIR / name for name, _ in FILES if not (BOOKS_DIR / name).exists()]
    if missing:
        raise SystemExit("Missing: " + ", ".join(str(p) for p in missing))

    tx = load_book(FILES[0][0])
    old = load_book(FILES[1][0])
    tr = load_book(FILES[2][0])
    repeats = build_repeats(tx, old, tr)

    try:
        dest = write_workbook(OUT_PATH, repeats)
    except PermissionError:
        dest = write_workbook(BOOKS_DIR / "repeats.xlsx", repeats)
        print(f"could not overwrite {OUT_PATH.name} (file is open)")

    n3 = int((repeats["Mentioned in"] == "All 3 files").sum())
    n2 = int((repeats["Mentioned in"] == "2 files").sum())
    print(f"wrote {dest}")
    print(f"  All 3 files: {n3:,}")
    print(f"  2 files: {n2:,}")
    print(f"  total: {len(repeats):,}")


if __name__ == "__main__":
    main()
