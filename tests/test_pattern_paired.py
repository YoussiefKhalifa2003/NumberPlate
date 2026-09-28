"""Paired is XXYY only. Alternating is XYXY. Palindromes like 1001 stay palindrome."""

import pandas as pd

from src.dashboard import _examples, _pattern_bucket, _xxyy_4, _xyxy_4
from src.mulkiya.patterns import suggest_pattern


def test_xxyy_and_xyxy_are_separate():
    s = pd.Series(["1001", "1122", "1212", "1221", "101", "1111"])
    assert set(s[_xxyy_4(s)]) == {"1122"}
    assert set(s[_xyxy_4(s)]) == {"1212"}


def test_paired_example_is_xxyy():
    disp = pd.Series(["1100", "1122", "1212", "1001"])
    examples = _examples(disp, _xxyy_4(disp), prefer_sig=("XXYY",))
    assert examples[0] == "1122"
    assert "1212" not in examples
    assert "1001" not in examples


def test_alternating_example_is_xyxy():
    disp = pd.Series(["1100", "1122", "1212", "1001"])
    examples = _examples(disp, _xyxy_4(disp), prefer_sig=("XYXY",))
    assert examples[0] == "1212"
    assert "1122" not in examples


def test_1001_buckets_as_palindrome():
    view = pd.DataFrame(
        {
            "plate_number": [1001, 1122, 1212, 101],
            "plate_display": ["1001", "1122", "1212", "101"],
            "is_palindrome": [1, 0, 0, 1],
            "is_repdigit": [0, 0, 0, 0],
            "trailing_zeros": [0, 0, 0, 0],
        }
    )
    buckets = list(_pattern_bucket(view))
    assert buckets[0] == "palindrome"
    assert buckets[1] == "paired"
    assert buckets[2] == "alternating"
    assert buckets[3] == "palindrome"


def test_suggest_pattern_agrees():
    assert suggest_pattern("1001") == "palindrome"
    assert suggest_pattern("1221") == "palindrome"
    assert suggest_pattern("1122") in ("paired", "combination")
    assert suggest_pattern("1212") == "alternating"
