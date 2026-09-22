"""Translate the Arabic ownership / transfer Excel books into English.

Domain labels are mapped with a glossary (no external API). Numbers, dates,
and Latin pattern codes are copied as-is.

Run from the repo root:

    py -3.12 -m src.translate_books
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "translated_files"

ARABIC_RE = re.compile(r"[\u0600-\u06ff]")
TASHKEEL_RE = re.compile(r"[\u064b-\u065f\u0670\u0640]")

FILE_NAMES = {
    "بيانات التمليك للفئات القديمة.xlsx": "Ownership old categories.xlsx",
    "معاملات التمليك.xlsx": "Ownership transactions.xlsx",
    "معاملات تنازل لوحة أرقام مميزة.xlsx": "Distinctive plate transfers.xlsx",
}

SHEET_NAMES = {
    "تمليك": "Ownership",
    "معاملات التمليك": "Ownership transactions",
    "معاملات تنازل لوحة أرقام اللميز": "Distinctive plate transfers",
}

COLUMN_NAMES = {
    "مصدر اللوحة": "Plate source",
    "رقم اللوحة": "Plate number",
    "لون اللوحة": "Category",
    "صنف اللوحة": "Plate type",
    "تصنيف درجة تميز الرقم": "Distinctiveness",
    "تصنيف الرقم": "Digit class",
    "تصنيف صنف اللوحة": "Digit class",
    "نوع اللوحة": "Plate type",
    "نوع البيع": "Sale type",
    "تاريخ المعاملة": "Transaction date",
    "تصنيف اللوحة": "Pattern",
    "نوع المعاملة": "Transaction type",
}

# Folded Arabic -> English. Keep in sync with src/clean.py category numbers.
VALUE_NAMES = {
    "ابوظبي": "Abu Dhabi",
    "خصوصي": "Private",
    "دراجه ناريه": "Motorcycle",
    "كلاسيكيه": "Classic",
    "احمر": "Red",
    "الارقام المميزه": "Distinctive numbers",
    "الارقام الاحاده": "1-digit",
    "الارقام الاحادي": "1-digit",
    "الارقام الاحاديه": "1-digit",
    "الارقام الثنائيه": "2-digit",
    "الارقام الثلاثيه": "3-digit",
    "الارقام الرباعيه": "4-digit",
    "الارقام الخماسيه": "5-digit",
    "تمليك ارقام مميزه": "Distinctive number ownership",
    "تنازل لوحه ارقام (ملكيه خاصه)": "Plate transfer (private ownership)",
    "الفئه الاولي": "Category 1",
    "الفئه الثانيه": "Category 2",
    "الفئه الرابعه": "Category 4",
    "الفئه الخامسه": "Category 5",
    "الفئه السادسه": "Category 6",
    "الفئه السابعه": "Category 7",
    "الفئه الثامنه": "Category 8",
    "الفئه التاسعه": "Category 9",
    "الفئه العاشره": "Category 10",
    "الفئه الحاديه عشر": "Category 11",
    "الفئه الثانيه عشر": "Category 12",
    "الفئه الثالثه عشر": "Category 13",
    "الفئه الرابعه عشر": "Category 14",
    "الفئه الخامسه عشر": "Category 15",
    "الفئه السادسه عشر": "Category 16",
    "الفئه السابعه عشر": "Category 17",
    "الفئه الثامنه عشر": "Category 18",
    "الفئه التاسعه عشر": "Category 19",
    "الفئه العشرون": "Category 20",
    "الفئه الحاديه والعشرون": "Category 21",
    "الفئه الثانيه والعشرون": "Category 22",
    "الفئه الثالثه والعشرون": "Category 23",
    "الفئه الخمسون": "Category 50",
}

_LETTER_MAP = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
        "ة": "ه",
        "ؤ": "و",
        "گ": "ك",
        "ک": "ك",
    }
)


def fold_ar(text: str) -> str:
    s = unicodedata.normalize("NFKC", str(text))
    s = TASHKEEL_RE.sub("", s)
    s = s.translate(_LETTER_MAP)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def translate_label(text: object, unknown: set[str] | None = None) -> object:
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return text
    if not isinstance(text, str):
        return text
    raw = text.strip()
    if not raw:
        return text
    if not ARABIC_RE.search(raw):
        return raw
    mapped = VALUE_NAMES.get(fold_ar(raw))
    if mapped is None:
        if unknown is not None:
            unknown.add(raw)
        return raw
    return mapped


def translate_header(name: object) -> str:
    key = str(name).strip()
    return COLUMN_NAMES.get(key, key)


def translate_sheet(name: str) -> str:
    return SHEET_NAMES.get(name, name)


def translate_frame(df: pd.DataFrame, unknown: set[str] | None = None) -> pd.DataFrame:
    out = df.copy()
    out.columns = [translate_header(c) for c in out.columns]
    for col in out.columns:
        series = out[col]
        if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
            continue
        out[col] = series.map(lambda v: translate_label(v, unknown))
    return out


def source_books(root: Path | None = None) -> list[Path]:
    base = root or ROOT
    found = []
    for arabic_name in FILE_NAMES:
        path = base / arabic_name
        if path.exists():
            found.append(path)
    return found


def translate_book(path: Path, out_dir: Path | None = None, unknown: set[str] | None = None) -> Path:
    dest_dir = out_dir or OUT_DIR
    dest_dir.mkdir(parents=True, exist_ok=True)
    english_name = FILE_NAMES.get(path.name)
    if not english_name:
        raise KeyError(f"No English filename for {path.name}")
    dest = dest_dir / english_name
    xl = pd.ExcelFile(path)
    frames = {}
    for sheet in xl.sheet_names:
        df = pd.read_excel(path, sheet_name=sheet)
        frames[translate_sheet(sheet)] = translate_frame(df, unknown)
    with pd.ExcelWriter(dest, engine="openpyxl") as writer:
        for sheet, df in frames.items():
            df.to_excel(writer, sheet_name=sheet[:31], index=False)
    return dest


def main() -> None:
    books = source_books()
    if not books:
        raise SystemExit(f"No Arabic workbooks found in {ROOT}")
    unknown: set[str] = set()
    for path in books:
        print(f"translating {path.name} ...")
        dest = translate_book(path, unknown=unknown)
        print(f"  wrote {dest.relative_to(ROOT)}")
    if unknown:
        print("unmapped Arabic values:")
        for item in sorted(unknown):
            print(f"  {item}")
        raise SystemExit(1)
    print("done")


if __name__ == "__main__":
    main()
