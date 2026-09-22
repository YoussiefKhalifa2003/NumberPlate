from src.combine_books import normalize_category, normalize_digit_class, normalize_pattern, normalize_plate_type


def test_normalize_category_from_each_source_style():
    assert normalize_category("Category 6") == "Category 6"
    assert normalize_category("11th Category") == "Category 11"
    assert normalize_category("22nd Category") == "Category 22"
    assert normalize_category("23rd Category") == "Category 23"
    assert normalize_category("50th Category") == "Category 50"
    assert normalize_category("4th Category") == "Category 4"
    assert normalize_category("Category Sixteen") == "Category 16"
    assert normalize_category("Seventeenth Category") == "Category 17"
    assert normalize_category("Category XI") == "Category 11"
    assert normalize_category("Class XIII") == "Category 13"
    assert normalize_category("Category II") == "Category 2"
    assert normalize_category("Class 50") == "Category 50"
    assert normalize_category("Category Twenty-Two") == "Category 22"
    assert normalize_category("Category Twenty-first") == "Category 21"
    assert normalize_category("First Category") == "Category 1"
    assert normalize_category("Red") == "Red"


def test_normalize_plate_type_and_digit_class():
    assert normalize_plate_type("private") == "Private"
    assert normalize_plate_type("Motorcycle") == "Motorcycle"
    assert normalize_plate_type("Classic") == "Classic"
    assert normalize_digit_class("Five-digit Numbers", 60000) == "5-digit"
    assert normalize_digit_class("4-digit", 1234) == "4-digit"
    assert normalize_digit_class(None, 99) == "2-digit"


def test_normalize_pattern_fills_when_source_has_none():
    assert normalize_pattern(None, 18) == "XY"
    assert normalize_pattern(float("nan"), 50) == "X0"
    assert normalize_pattern("<NA>", 104) == "X0Y"
    assert normalize_pattern("X0000", 60000) == "X0000"
