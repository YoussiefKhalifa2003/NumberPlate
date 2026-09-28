"""Extract pricing features from an Abu Dhabi plate number."""

from __future__ import annotations

from collections import Counter
from typing import Any


FEATURE_COLUMNS = [
    "n_digits",
    "unique_digits",
    "max_freq",
    "is_repdigit",
    "is_palindrome",
    "n_zeros",
    "trailing_zeros",
    "max_run",
    "is_ascending",
    "is_descending",
    "is_aabb",
    "is_abab",
    "is_abba",
    "first_digit",
    "last_digit",
    "n_sevens",
    "n_eights",
    "is_year",
    "is_786",
    "digit_span",
    "pattern_id",
    "category_id",
    "type_id",
    "cat_prestige",
    "distinction_code",
    "months_from_start",
    "cat_prefix",
    "cat_suffix",
    "cat_equals",
    "cat_repeat",
    "cat_wrap",
    "cat_abba_echo",
    "cat_sandwich",
    "cat_echo_score",
]


def plate_str(number: int | str) -> str:
    return str(int(str(number).strip()))


def pattern_signature(s: str) -> str:
    """Map a number onto the registry-style template: 60000 -> X0000, 20006 -> X000Y."""
    letters = "XYZKWV"
    mapping: dict[str, str] = {}
    out: list[str] = []
    for ch in s:
        if ch == "0":
            out.append("0")
            continue
        if ch not in mapping:
            mapping[ch] = letters[len(mapping)] if len(mapping) < len(letters) else chr(65 + len(mapping))
        out.append(mapping[ch])
    return "".join(out)


def category_echo_features(number: int | str, category_id: int, plate_type: str) -> dict[str, int]:
    """How tightly the plate number and the category code rhyme.

    131 on category 13, 505 on category 5, 1313 on 13, 1331 on 13, 13131 on 13.
    Full category token only. A lone '1' inside a 5-digit plate is not a match for category 1.
    """
    keys = (
        "cat_prefix",
        "cat_suffix",
        "cat_equals",
        "cat_repeat",
        "cat_wrap",
        "cat_abba_echo",
        "cat_sandwich",
        "cat_echo_score",
    )
    empty = {k: 0 for k in keys}
    if str(plate_type).lower() != "private":
        return empty
    try:
        cid = int(category_id)
    except (TypeError, ValueError):
        return empty
    if cid <= 0:
        return empty

    p = plate_str(number)
    c = str(cid)
    n = len(p)
    cl = len(c)

    prefix = int(p.startswith(c))
    suffix = int(p.endswith(c))
    equals = int(p == c)
    repeat = int(n >= 2 * cl and n % cl == 0 and p == c * (n // cl))

    wrap = 0
    if n == 3 and p[0] == p[2]:
        if cl == 1 and p[0] == c:
            wrap = 1
        elif cl == 2 and (p[:2] == c or p[1:] == c):
            wrap = 1
    if n == 4 and cl == 1 and p == p[::-1] and p[0] == c and p[3] == c:
        wrap = 1

    abba_echo = 0
    if n == 4 and cl == 2 and p[:2] == c and p[2:] == c[::-1] and c != c[::-1]:
        abba_echo = 1
    if n == 4 and cl == 1 and p[0] == c and p[3] == c and p[1] == p[2] and p[0] != p[1]:
        abba_echo = 1

    sandwich = 0
    if n == 5 and cl == 2 and p[:2] == c and p[3:] == c:
        sandwich = 1
    if n == 5 and cl == 1 and p == p[::-1] and p[0] == c and p[4] == c:
        sandwich = 1

    round_cat = int(n > cl and p.startswith(c) and set(p[cl:]) <= {"0"})

    if equals:
        score = 5
    elif wrap or repeat or round_cat:
        score = 4
    elif abba_echo or sandwich:
        score = 3
    elif prefix and suffix and cl >= 2:
        score = 3
    elif n <= 4 and cl == 2 and (prefix or suffix):
        score = 2
    elif n <= 3 and cl == 1 and (prefix or suffix):
        score = 2
    elif n == 5 and cl == 2 and (prefix or suffix):
        score = 2
    elif n == 5 and cl == 1 and prefix and n >= 2 and p[1] == c:
        score = 2
    else:
        score = 0

    return {
        "cat_prefix": prefix,
        "cat_suffix": suffix,
        "cat_equals": equals,
        "cat_repeat": repeat,
        "cat_wrap": wrap,
        "cat_abba_echo": abba_echo,
        "cat_sandwich": sandwich,
        "cat_echo_score": score,
    }


def _max_run(s: str) -> int:
    best = run = 1
    for i in range(1, len(s)):
        if s[i] == s[i - 1]:
            run += 1
            best = max(best, run)
        else:
            run = 1
    return best if s else 0


def _monotonic(digits: list[int], step: int) -> bool:
    if len(digits) < 3:
        return False
    return all(digits[i + 1] - digits[i] == step for i in range(len(digits) - 1))


def extract_number_features(number: int | str) -> dict[str, Any]:
    s = plate_str(number)
    digits = [int(ch) for ch in s]
    counts = Counter(s)
    n = len(s)
    unique = len(counts)
    max_freq = max(counts.values())
    trailing = len(s) - len(s.rstrip("0")) if s.rstrip("0") else n
    year_val = int(s) if n == 4 else -1

    is_aabb = int(n == 4 and s[0] == s[1] and s[2] == s[3] and s[0] != s[2])
    is_abab = int(n == 4 and s[0] == s[2] and s[1] == s[3] and s[0] != s[1])
    is_abba = int(n == 4 and s[0] == s[3] and s[1] == s[2] and s[0] != s[1])

    return {
        "n_digits": n,
        "unique_digits": unique,
        "max_freq": max_freq,
        "is_repdigit": int(unique == 1),
        "is_palindrome": int(s == s[::-1]),
        "n_zeros": s.count("0"),
        "trailing_zeros": trailing,
        "max_run": _max_run(s),
        "is_ascending": int(_monotonic(digits, 1)),
        "is_descending": int(_monotonic(digits, -1)),
        "is_aabb": is_aabb,
        "is_abab": is_abab,
        "is_abba": is_abba,
        "first_digit": digits[0],
        "last_digit": digits[-1],
        "n_sevens": s.count("7"),
        "n_eights": s.count("8"),
        "is_year": int(n == 4 and 1950 <= year_val <= 2030),
        "is_786": int(s == "786"),
        "digit_span": max(digits) - min(digits),
        "signature": pattern_signature(s),
        "plate_display": s,
    }


def reasons(feats: dict[str, Any]) -> list[str]:
    """Plain-language reasons, strongest first. No filler."""
    n = feats["n_digits"]
    out: list[str] = []
    if n == 3:
        out.append("Three digits")
    elif n == 4:
        out.append("Four digits")
    elif n == 1:
        out.append("Single digit")
    elif n == 2:
        out.append("Two digits")
    else:
        out.append("Five digits")

    from src.mulkiya.words import plate_combo

    combo = plate_combo(str(feats.get("plate_display") or ""))
    if combo:
        out.append(f"Meaningful number: {combo['word']}")

    cid = feats.get("category_id")
    if feats.get("cat_equals"):
        out.append(f"The number is the category ({cid})")
    elif feats.get("cat_wrap"):
        out.append(f"The number mirrors category {cid}")
    elif feats.get("cat_repeat"):
        out.append(f"The category {cid} is repeated in the number")
    elif feats.get("cat_abba_echo"):
        out.append(f"The number folds category {cid} into a mirror pair")
    elif feats.get("cat_sandwich"):
        out.append(f"The number is built around category {cid}")
    elif feats.get("cat_echo_score", 0) >= 2:
        out.append(f"The number lines up with category {cid}")

    if feats["is_repdigit"]:
        out.append("Every digit is the same")
    elif feats["max_run"] >= 3:
        out.append(f"{feats['max_run']} identical digits in a row")
    elif feats["max_freq"] >= 3:
        out.append("The same digit appears several times")

    if feats["trailing_zeros"] >= 3:
        out.append("Round number (lots of trailing zeros)")
    elif feats["trailing_zeros"] == 2 and n >= 4:
        out.append("Ends with two zeros")

    if feats["is_palindrome"] and n >= 3 and not feats["is_repdigit"]:
        out.append("Reads the same forwards and backwards")

    if feats["is_aabb"]:
        out.append("Paired pattern like 1122 (XXYY)")
    elif feats["is_abab"]:
        out.append("Alternating pair like 1212 (XYXY)")
    elif feats["is_abba"]:
        out.append("Mirror pair like 1221 (XYYX)")

    if feats["is_ascending"]:
        out.append("Rising sequence")
    elif feats["is_descending"]:
        out.append("Falling sequence")

    if feats["is_year"]:
        out.append("Looks like a year")
    if feats.get("is_786"):
        out.append("786")

    return out[:5]


def type_id(plate_type: str) -> int:
    return {"private": 0, "motorcycle": 1, "classic": 2}.get(plate_type, 0)


def category_prestige(category_id: int, plate_type: str) -> float:
    """Lower category numbers are older / more sought-after. 50 is commemorative."""
    if plate_type != "private":
        return 0.0
    cid = int(category_id)
    if cid <= 0:
        return 0.0
    if cid == 50:
        return 0.08
    return 1.0 / cid
