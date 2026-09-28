from src.features import extract_number_features, reasons
from src.mulkiya.patterns import suggest_pattern
from src.strategy import VALID_PATTERNS, _pattern_flags, _pattern_hits, _primary_pattern


def test_combination_is_an_estimate_reason():
    feats = extract_number_features("8055")
    why = reasons(feats)
    assert any(r.startswith("Meaningful number:") and "BOSS" in r for r in why)


def test_combination_is_the_primary_pattern():
    assert suggest_pattern("8055") == "combination"
    hits = _pattern_hits("8055")
    assert "combination" in hits
    flags = _pattern_flags("8055")
    assert flags["combination"] is True
    assert sum(1 for v in flags.values() if v) == 1
    assert set(flags) == set(VALID_PATTERNS)


def test_overlapping_patterns_collapse_to_one():
    hits = _pattern_hits("1221")
    assert "palindrome" in hits
    assert "paired" not in hits
    flags = _pattern_flags("1221")
    assert flags["palindrome"] is True
    assert flags["paired"] is False
    assert sum(1 for v in flags.values() if v) == 1
    assert "paired" in _pattern_hits("1122")
    assert "alternating" in _pattern_hits("1212")
    assert "alternating" not in _pattern_hits("1122")
    assert "paired" not in _pattern_hits("1212")
    assert "palindrome" in _pattern_hits("1001")
    assert "paired" not in _pattern_hits("1001")


def test_official_file_masks():
    """Inventory Distinction_Grade / transfer Pattern use X/Y/Z, never AABB."""
    from src.features import pattern_signature
    from src.strategy import _PAT_LABEL_EN, _pattern_tag

    assert pattern_signature("1221") == "XYYX"
    assert pattern_signature("1122") == "XXYY"
    assert pattern_signature("1212") == "XYXY"
    assert pattern_signature("1112") == "XXXY"
    assert pattern_signature("1000") == "X000"
    assert pattern_signature("121") == "XYX"
    assert "AABB" not in _PAT_LABEL_EN["paired"]
    assert "XYYX" in _PAT_LABEL_EN["palindrome"]
    assert "XXYY" in _PAT_LABEL_EN["paired"]
    assert "XYXY" not in _PAT_LABEL_EN["paired"]
    assert "XYXY" in _PAT_LABEL_EN["alternating"]
    assert "XXYY" not in _PAT_LABEL_EN["alternating"]
    assert "XXXY" in _PAT_LABEL_EN["run"]
    assert _PAT_LABEL_EN["combination"] == "Meaningful numbers"
    assert "20XX" not in _PAT_LABEL_EN["year"]
    tag = _pattern_tag(extract_number_features("1221"), ar=False)
    assert "XYYX" in tag
    assert "AABB" not in tag


def test_pattern_family_matches_suggest_pattern():
    import pandas as pd

    from src.mulkiya.patterns import pattern_family_series, suggest_pattern

    samples = [
        1,
        7,
        77,
        777,
        121,
        1221,
        1122,
        1212,
        1112,
        1000,
        2000,
        2002,
        2003,
        1234,
        4321,
        12345,
        8055,
        786,
        5555,
        10000,
        11111,
        10201,
        11211,
    ]
    got = list(pattern_family_series(pd.Series(samples)))
    want = [suggest_pattern(n) for n in samples]
    assert got == want
