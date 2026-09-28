"""Paired is XXYY / XYXY. Palindromes like 1001 stay palindrome."""

import pandas as pd

from src.dashboard import _examples, _paired_4, _pattern_bucket
from src.mulkiya.patterns import suggest_pattern


def test_paired_mask_is_xxyy_or_xyxy_not_palindrome():
    s = pd.Series(["1001", "1122", "1212", "1221", "101", "1111"])
    hit = set(s[_paired_4(s)])
    assert hit == {"1122", "1212"}


def test_paired_example_prefers_true_xxyy():
    disp = pd.Series(["1100", "1122", "1212", "1001"])
    mask = _paired_4(disp)
    examples = _examples(disp, mask, prefer_sig=("XXYY", "XYXY"))
    assert "1001" not in examples
    assert examples[0] == "1122"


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
    assert buckets[2] == "paired"
    assert buckets[3] == "palindrome"


def test_suggest_pattern_agrees():
    assert suggest_pattern("1001") == "palindrome"
    assert suggest_pattern("1221") == "palindrome"
    assert suggest_pattern("1122") in ("paired", "combination")
    assert suggest_pattern("1212") == "paired"
