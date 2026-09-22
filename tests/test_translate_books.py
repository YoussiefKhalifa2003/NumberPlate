from __future__ import annotations

import pandas as pd

from src.translate_books import fold_ar, translate_frame, translate_label


def test_fold_ar_normalises_hamza_and_taa():
    assert fold_ar("أبوظبي") == fold_ar("ابوظبي")
    assert fold_ar("الفئة الأولى") == fold_ar("الفئة الاولى")
    assert fold_ar("الأرقام الخماسية") == "الارقام الخماسيه"
    assert fold_ar("الفئة السادسة") == "الفئه السادسه"


def test_translate_known_labels():
    assert translate_label("خصوصي") == "Private"
    assert translate_label("الفئة السادسة") == "Category 6"
    assert translate_label("دراجة نارية") == "Motorcycle"
    assert translate_label("كلاسيكية") == "Classic"
    assert translate_label("XY00") == "XY00"
    assert translate_label(22770) == 22770


def test_translate_frame_headers_and_values():
    df = pd.DataFrame(
        {
            "مصدر اللوحة": ["أبوظبي"],
            "لون اللوحة": ["الفئة السابعة"],
            "رقم اللوحة": [22770],
            "تصنيف اللوحة": ["XY00"],
        }
    )
    out = translate_frame(df)
    assert list(out.columns) == ["Plate source", "Category", "Plate number", "Pattern"]
    assert out.loc[0, "Plate source"] == "Abu Dhabi"
    assert out.loc[0, "Category"] == "Category 7"
    assert out.loc[0, "Plate number"] == 22770
    assert out.loc[0, "Pattern"] == "XY00"
