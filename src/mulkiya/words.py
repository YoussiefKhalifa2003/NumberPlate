"""Numbers that read as words when the plate is held upright."""

from __future__ import annotations

_MAP = {"0": "O", "1": "I", "3": "E", "4": "A", "5": "S", "6": "G", "7": "T", "8": "B"}

WORDS = {
    "AGE", "AGO", "ASS", "BAG", "BAT", "BEE", "BEG", "BET", "BIB", "BIG", "BIT", "BOA", "BOB", "BOG", "BOO",
    "EAT", "EBB", "EGG", "EGO", "GAS", "GEE", "GET", "GOT", "ICE", "ITS", "LEG", "LET", "LOG", "LOT", "OBO",
    "SEE", "SET", "SIT", "SOB", "SOS", "TAB", "TAG", "TEA", "TEE", "TIE", "TOE", "TOO", "TOT",
    "BASS", "BEAT", "BEES", "BEGS", "BEST", "BETS", "BIAS", "BIBS", "BITE", "BITS", "BOAT", "BOGS", "BOOB",
    "BOOS", "BOOT", "BOSS", "EASE", "EATS", "EGGS", "EGOS", "GETS", "GOAT", "GOES", "OBOE", "SEAT", "SEES",
    "SETS", "SITE", "SITS", "SOBS", "SOOT", "TABS", "TAGS", "TEAS", "TEES", "TEST", "TIES", "TOES", "TOGS",
    "TOSS", "TOTE",
    "ASSET", "BASES", "BEAST", "BEETS", "BITES", "BOAST", "BOOTS", "EASES", "EGGOS", "GEESE", "GOATS",
    "SEATS", "SITES", "TEASE", "TESTS", "TOAST", "TOTEM",
}


def plate_word(plate: str) -> str | None:
    text = str(plate or "").strip()
    if not text.isdigit() or not (3 <= len(text) <= 5):
        return None
    letters = []
    for ch in text:
        mapped = _MAP.get(ch)
        if not mapped:
            return None
        letters.append(mapped)
    word = "".join(letters)
    return word if word in WORDS else None
