"""Number combinations from the client combinations list.

Each entry is one plate number and the meaning given in that list.
"""

from __future__ import annotations

COMBOS = (
    ("8055", "BOSS", "looks_like"),
    ("1", "First, leader", "UAE"),
    ("212", "2 December, UAE National Day", "UAE"),
    ("7", "The seven Emirates", "UAE"),
    ("50", "UAE Golden Jubilee", "UAE"),
    ("51", "UAE's 51st year", "UAE"),
    ("55", "Golden Jubilee plate", "UAE"),
    ("555", "Golden Jubilee plate", "UAE"),
    ("1971", "UAE founding year", "UAE"),
    ("2021", "UAE Golden Jubilee year", "UAE"),
    ("99", "99 Names of Allah", "Religious"),
    ("786", "Bismillah", "Religious"),
    ("66", "Allah, Abjad", "Religious"),
    ("143", "I love you", "Love"),
    ("831", "I love you", "Love"),
    ("381", "I love you", "Love"),
    ("459", "I love you", "Love"),
    ("153", "I adore you", "Love"),
    ("721", "Love you", "Love"),
    ("823", "Thinking of you", "Love"),
    ("1314", "Forever", "Chinese"),
    ("520", "I love you", "Chinese"),
    ("666", "Awesome", "Chinese"),
    ("6666", "Awesome", "Chinese"),
    ("888", "Prosperity", "Chinese"),
    ("8888", "Great prosperity", "Chinese"),
    ("518", "I will prosper", "Chinese"),
    ("168", "Smooth fortune", "Chinese"),
    ("999", "Longevity", "Chinese"),
    ("9999", "Longevity", "Chinese"),
    ("99999", "Longevity", "Chinese"),
    ("39", "Thank you", "Japanese"),
    ("4649", "Best regards", "Japanese"),
    ("2525", "Smiling", "Japanese"),
    ("1122", "Good couple", "Japanese"),
    ("8282", "Hurry hurry", "Korean"),
    ("1004", "Angel", "Korean"),
    ("486", "I love you", "Korean"),
    ("5555", "Hahaha", "Thai"),
    ("110", "علي", "Abjad"),
)

_BY_PLATE = {plate: (meaning, group) for plate, meaning, group in COMBOS}


def plate_word(plate: str) -> str | None:
    found = _BY_PLATE.get(str(plate or "").strip())
    return found[0] if found else None


def plate_combo(plate: str) -> dict | None:
    text = str(plate or "").strip()
    found = _BY_PLATE.get(text)
    if not found:
        return None
    meaning, group = found
    return {"plate": text, "word": meaning, "group": group}


def all_combos() -> list[dict]:
    return [{"plate": plate, "word": meaning, "group": group} for plate, meaning, group in COMBOS]
