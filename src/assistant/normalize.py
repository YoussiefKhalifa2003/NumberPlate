"""Deterministic EN/AR extraction. Same actions either language. No LLM."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

EASTERN = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

KIND_WORDS: dict[str, str] = {
    "private": "private",
    "privet": "private",
    "خصوصي": "private",
    "خاصة": "private",
    "خاص": "private",
    "خصوصى": "private",
    "classic": "classic",
    "كلاسيك": "classic",
    "كلاسيكية": "classic",
    "motorcycle": "motorcycle",
    "motorcycles": "motorcycle",
    "moto": "motorcycle",
    "دراجة": "motorcycle",
    "دراجه": "motorcycle",
    "نارية": "motorcycle",
    "موتوسيكل": "motorcycle",
    "all kinds": "all",
    "all kind": "all",
    "all types": "all",
    "all of them": "all",
    "all of it": "all",
    "every kind": "all",
    "every type": "all",
    "الكل": "all",
    "كلهم": "all",
    "جميع الأنواع": "all",
    "جميع الانواع": "all",
    "كل الأنواع": "all",
    "كل الانواع": "all",
    "كل الأنواع": "all",
}

# Starting the wizard is not a kind. Do not match a lone "auction": that is often a past-sale number.
START_STRATEGY_PHRASES = (
    "place an auction",
    "place a auction",
    "start an auction",
    "start a auction",
    "make an auction",
    "hold an auction",
    "create an auction",
    "run an auction",
    "put on auction",
    "like to auction",
    "want to auction",
    "want an auction",
    "sell at auction",
    "place auction",
    "سوي مزاد",
    "اسوي مزاد",
    "نسوي مزاد",
    "اريد مزاد",
    "ابي مزاد",
    "ابغى مزاد",
    "ابدا مزاد",
    "نبدا مزاد",
    "حط مزاد",
)

PATTERN_WORDS: dict[str, str] = {
    "palindrome": "palindrome",
    "palindromes": "palindrome",
    "متناظر": "palindrome",
    "متناظرة": "palindrome",
    "يقرأ من الجهتين": "palindrome",
    "يقرا من الجهتين": "palindrome",
    "repdigit": "repdigit",
    "same digits": "repdigit",
    "all same": "repdigit",
    "repeating": "repdigit",
    "repeats": "repdigit",
    "نفس الأرقام": "repdigit",
    "نفس الارقام": "repdigit",
    "أرقام مكررة": "repdigit",
    "ارقام مكررة": "repdigit",
    "كلها نفس": "repdigit",
    "كل الأرقام واحدة": "repdigit",
    "كل الارقام واحدة": "repdigit",
    "round": "round",
    "zeros": "round",
    "trailing zeros": "round",
    "أصفار": "round",
    "اصفار": "round",
    "مستدير": "round",
    "sequence": "sequence",
    "sequences": "sequence",
    "ascending": "sequence",
    "descending": "sequence",
    "متسلسل": "sequence",
    "تسلسل": "sequence",
    "صاعد": "sequence",
    "هابط": "sequence",
    "paired": "paired",
    "pairs": "paired",
    "1122": "paired",
    "1212": "paired",
    "1221": "paired",
    "أزواج": "paired",
    "ازواج": "paired",
    "year": "year",
    "years": "year",
    "سنة": "year",
    "عام": "year",
    "run": "run",
    "runs": "run",
    "تكرار": "run",
    "متتال": "run",
}

ANY_PHRASES = (
    "don't care",
    "dont care",
    "do not care",
    "any distinctive",
    "any pattern",
    "any style",
    "whatever",
    "no preference",
    "doesn't matter",
    "does not matter",
    "i don't care about patterns",
    "أي",
    "اي نمط",
    "أي نمط",
    "ما يهم",
    "مو مهم",
    "ولا يهم",
    "أي مميز",
    "اي مميز",
    "أي مميّز",
    "no pattern",
    "no patterns",
    "no styles",
    "none of them",
    "nothing special",
    "no special",
    "بدون تفضيل",
    "لا تفضيل",
    "ما ابي انماط",
    "ما أريد أنماط",
    "مو فارقه",
    "مو فارقة",
)

PROCEED_PHRASES = (
    "just proceed",
    "proceed",
    "continue",
    "go ahead",
    "that's all",
    "thats all",
    "skip",
    "كمل",
    "كمّل",
    "يلا",
    "تمام كمل",
    "بدون أنماط",
    "بدون انماط",
)

YES_PHRASES = (
    "yes",
    "y",
    "ok",
    "okay",
    "confirm",
    "confirmed",
    "do it",
    "go",
    "build",
    "build it",
    "build the list",
    "نعم",
    "أيوه",
    "ايوه",
    "أجل",
    "اجل",
    "موافق",
    "تمام",
    "يب",
    "يبى",
    "أكد",
    "اكد",
    "كوّن القائمة",
    "كون القائمة",
)

NO_PHRASES = (
    "no",
    "nope",
    "nah",
    "none",
    "nothing",
    "no thanks",
    "no thank you",
    "not really",
    "لا",
    "لأ",
    "لاء",
    "لا شكرا",
    "لا شكراً",
    "لا شيء",
    "لا شي",
    "ما ابي",
    "ما أريد",
    "ما اريد",
    "بدون",
)

CHANGE_PHRASES = (
    "change",
    "i want to change",
    "i want to change something",
    "edit",
    "modify",
    "تعديل",
    "تغيير",
    "اريد تعديل",
    "أريد تعديل شيء",
    "اريد تعديل شيء",
    "ابي اعدل",
    "ابي اغير",
    "أريد أن أغير",
    "اريد ان اغير",
    "أريد تغيير شيء",
    "غير شيء",
    "عدل شيء",
)

KEEP_PHRASES = (
    "keep",
    "keep it",
    "keep them",
    "keep that",
    "keep this",
    "keep the date",
    "keep the price",
    "keep the kind",
    "keep the number",
    "keep the count",
    "same",
    "the same",
    "same date",
    "same amount",
    "same target",
    "same kind",
    "same number",
    "leave it",
    "leave them",
    "as is",
    "unchanged",
    "no change",
    "don't change",
    "dont change",
    "that's fine",
    "thats fine",
    "this is fine",
    "نفس",
    "نفسه",
    "نفسها",
    "خليه",
    "خليها",
    "نبقي",
    "كما هي",
    "نفس التاريخ",
    "نفس المبلغ",
    "نفس العدد",
)


CONTAIN_PHRASES = (
    "containing",
    "contains",
    "contain",
    "that include",
    "that includes",
    "with the digits",
    "فيها",
    "تحتوي",
    "تحتوي على",
    "تشمل",
    "تضم",
)

MONTHS = {
    "january": 1,
    "jan": 1,
    "يناير": 1,
    "february": 2,
    "feb": 2,
    "فبراير": 2,
    "march": 3,
    "mar": 3,
    "مارس": 3,
    "april": 4,
    "apr": 4,
    "أبريل": 4,
    "ابريل": 4,
    "may": 5,
    "مايو": 5,
    "june": 6,
    "jun": 6,
    "يونيو": 6,
    "july": 7,
    "jul": 7,
    "يوليو": 7,
    "august": 8,
    "aug": 8,
    "أغسطس": 8,
    "اغسطس": 8,
    "september": 9,
    "sept": 9,
    "sep": 9,
    "سبتمبر": 9,
    "october": 10,
    "oct": 10,
    "أكتوبر": 10,
    "اكتوبر": 10,
    "november": 11,
    "nov": 11,
    "نوفمبر": 11,
    "december": 12,
    "dec": 12,
    "ديسمبر": 12,
}

TAB_WORDS = {
    "market": "market",
    "السوق": "market",
    "estimate": "value",
    "valuat": "value",
    "تقدير": "value",
    "auction strategy": "pattern",
    "strategy": "pattern",
    "استراتيجية": "pattern",
    "استراتيجيه": "pattern",
    "unsold": "available",
    "غير مباعة": "available",
    "غير مباعه": "available",
    "past sales": "book",
    "sold": "book",
    "البيوع": "book",
    "المبيعات السابقة": "book",
}


def ascii_digits(text: str) -> str:
    return (text or "").translate(EASTERN)


def _fold(text: str) -> str:
    s = ascii_digits(text or "")
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    s = s.replace("\u0640", "")
    return s.lower().strip()


def parse_amount(text: str) -> int | None:
    s = ascii_digits(text or "")
    s = s.replace(",", "").replace("،", "").replace("\u00a0", " ")
    fold = _fold(s)
    if re.search(r"\b500\s*m(illion)?\b", fold) or "500 مليون" in fold or "٥٠٠ مليون" in ascii_digits(text or "").lower():
        pass
    m = re.search(
        r"(\d+(?:\.\d+)?)\s*(billion|b|مليار|million|m|مليون|thousand|k|الف|ألف|الاف)?",
        fold,
        re.I,
    )
    # Prefer the largest plausible money phrase
    best: int | None = None
    for m in re.finditer(
        r"(\d+(?:\.\d+)?)\s*(billion|b\b|مليار|million|m\b|مليون|thousand|k\b|الاف|الاف|الف|ألف)?",
        fold,
        re.I,
    ):
        n = float(m.group(1))
        unit = (m.group(2) or "").lower()
        mul = 1
        if unit in ("billion", "b", "مليار"):
            mul = 1_000_000_000
        elif unit in ("million", "m", "مليون"):
            mul = 1_000_000
        elif unit in ("thousand", "k", "الف", "ألف", "الاف"):
            mul = 1_000
        val = int(round(n * mul))
        if val >= 50_000:
            if best is None or val > best:
                best = val
        elif mul > 1 and val > 0:
            if best is None or val > best:
                best = val
    # bare grouped number 500,000,000 already stripped commas
    if best is None:
        m2 = re.search(r"\b(\d{5,9})\b", fold)
        if m2:
            best = int(m2.group(1))
    return best


def _year_bounds(limits: dict | None) -> tuple[int, int]:
    now = datetime.now().year
    lo, hi = now - 1, now + 2
    if limits:
        dmin = str(limits.get("date_min") or "")
        dmax = str(limits.get("date_max") or "")
        if len(dmin) >= 4 and dmin[:4].isdigit():
            lo = int(dmin[:4])
        if len(dmax) >= 4 and dmax[:4].isdigit():
            hi = int(dmax[:4])
    return lo, hi


def parse_date(text: str, limits: dict | None = None) -> str | None:
    s = ascii_digits(text or "")
    fold = _fold(s)
    m = re.search(r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b", fold)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return _valid_iso(y, mo, d, limits)
    m = re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](20\d{2}))?\b", fold)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        y = int(m.group(3)) if m.group(3) else None
        # day/month if a > 12
        if a > 12:
            d, mo = a, b
        elif b > 12:
            mo, d = a, b
        else:
            d, mo = a, b  # prefer day-first (UAE)
        if y is None:
            return _next_occurrence(mo, d, limits)
        return _valid_iso(y, mo, d, limits)
    for name, mo in MONTHS.items():
        if name not in fold:
            continue
        # The day must be a 1-2 digit token: "july 2025" names a month and a year, not day 20.
        m = re.search(
            rf"(?:(?<!\d)(\d{{1,2}})(?!\d)\s*(?:st|nd|rd|th)?\s*{re.escape(name)})"
            rf"|(?:{re.escape(name)}\s*(?<!\d)(\d{{1,2}})(?!\d)(?:st|nd|rd|th)?)",
            fold,
        )
        if not m:
            continue
        d = int(m.group(1) or m.group(2))
        ym = re.search(r"\b(20\d{2})\b", fold)
        y = int(ym.group(1)) if ym else None
        if y is None:
            return _next_occurrence(mo, d, limits)
        return _valid_iso(y, mo, d, limits)
    return None


def _valid_iso(y: int, mo: int, d: int, limits: dict | None) -> str | None:
    try:
        iso = date(y, mo, d).isoformat()
    except ValueError:
        return None
    if limits:
        dmin = str(limits.get("date_min") or "")
        dmax = str(limits.get("date_max") or "")
        if dmin and iso < dmin:
            return None
        if dmax and iso > dmax:
            return None
    return iso


def _next_occurrence(mo: int, d: int, limits: dict | None) -> str | None:
    lo, hi = _year_bounds(limits)
    today = date.today()
    for y in range(lo, hi + 1):
        try:
            cand = date(y, mo, d)
        except ValueError:
            continue
        iso = cand.isoformat()
        if limits:
            dmin = str(limits.get("date_min") or iso)
            dmax = str(limits.get("date_max") or iso)
            if iso < dmin or iso > dmax:
                continue
        if cand >= today or y == hi:
            return iso
    # last try: first in-range year
    for y in range(lo, hi + 1):
        got = _valid_iso(y, mo, d, limits)
        if got:
            return got
    return None


def parse_kind(text: str) -> str | None:
    fold = _fold(text)
    # longer phrases first
    for phrase, kind in sorted(KIND_WORDS.items(), key=lambda kv: -len(kv[0])):
        if _fold(phrase) in fold:
            return kind
    return None


def wants_start_strategy(text: str) -> bool:
    """User wants to open Auction strategy, without naming a kind."""
    fold = _fold(text)
    if re.search(r"\bauction\s*#?\s*\d", fold) or re.search(r"\bمزاد\s*#?\s*\d", fold):
        return False
    if any(_fold(p) in fold for p in START_STRATEGY_PHRASES):
        return True
    if re.search(r"\b(place|start|make|hold|create|run)\b.{0,24}\bauction\b", fold):
        return True
    if re.search(r"(سوي|اسوي|نسوي|ابدا|نبدا|حط).{0,16}مزاد", fold):
        return True
    return False


def parse_patterns(text: str) -> list[str] | None:
    fold = _fold(text)
    if any(_fold(p) in fold for p in ANY_PHRASES):
        return ["any"]
    found: list[str] = []
    for phrase, pat in sorted(PATTERN_WORDS.items(), key=lambda kv: -len(kv[0])):
        if _fold(phrase) in fold and pat not in found:
            found.append(pat)
    return found or None


def parse_lots(text: str) -> int | None:
    fold = _fold(text)
    # "500 plates" is often a mistake vs 8-80; still extract
    m = re.search(
        r"\b(\d{1,3})\s+(?:(?:private|classic|motorcycle|خصوصي|كلاسيك|دراجة|نارية)\s+)?(?:plates?|lots?|لوحة|لوحه|لوحات)\b",
        fold,
    )
    if m:
        return int(m.group(1))
    m = re.search(r"\b(\d{1,3})\s*(?:total|إجمالي|اجمالي)\b", fold)
    if m:
        return int(m.group(1))
    m = re.search(r"(?:list size|how many|عدد)\D{0,12}(\d{1,3})", fold)
    if m:
        n = int(m.group(1))
        if 1 <= n <= 80:
            return n
    m = re.search(
        r"(?:actually|make (?:it|that)|change (?:it |that )?to|instead|خل(?:ي|ّي)|صير)\D{0,10}(\d{1,3})",
        fold,
    )
    if m:
        n = int(m.group(1))
        if 1 <= n <= 80 and not any(p in fold for p in ("digit", "خانة", "خانه", "خانات")):
            return n
    if re.fullmatch(r"\d{1,2}", fold.strip()):
        n = int(fold.strip())
        if 8 <= n <= 80:
            return n
    return None


def parse_category(text: str) -> int | None:
    """Private-plate category 1–50. Needs the word category, so plate 17 stays a plate."""
    fold = _fold(text)
    m = re.search(r"\b(?:category|cat\.?|فئة|فئه|الفئة|الفئه)\s*(?:#|no\.?|number|رقم)?\s*(\d{1,2})\b", fold)
    if not m:
        return None
    n = int(m.group(1))
    if 1 <= n <= 50:
        return n
    return None


def parse_digits(text: str) -> int | None:
    fold = _fold(text)
    m = re.search(r"\b([1-5])\s*-?\s*digits?\b", fold)
    if m:
        return int(m.group(1))
    m = re.search(r"\bdigits?\s*(?:as|to|at|of|=|:|is|are)?\s*([1-5])\b", fold)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(?:digit\s*length|length)\s*(?:as|to|of|=|:)?\s*([1-5])\b", fold)
    if m:
        return int(m.group(1))
    m = re.search(r"\b([1-5])\s*(?:أرقام|ارقام|رقم|خانات|خانه|خانة)\b", fold)
    if m:
        return int(m.group(1))
    m = re.search(r"(?:خانات|خانه|خانة|الارقام|الأرقام)\s*(?:ك|الي|إلى|=|:)?\s*([1-5])", fold)
    if m:
        return int(m.group(1))
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
    m = re.search(r"\b(one|two|three|four|five)\s*-?\s*digits?\b", fold)
    if m:
        return words[m.group(1)]
    return None


def parse_auction_no(text: str) -> str | None:
    fold = _fold(text)
    m = re.search(r"\bauction\s*#?\s*(\d{1,4})\b", fold)
    if m:
        return m.group(1)
    m = re.search(r"\bمزاد\s*#?\s*(\d{1,4})\b", fold)
    if m:
        return m.group(1)
    return None


def parse_kind_mix(text: str, *, partial: bool = False) -> dict[str, int] | None:
    fold = _fold(text)
    found: dict[str, int] = {}
    groups = {
        "private": [p for p, k in KIND_WORDS.items() if k == "private"],
        "classic": [p for p, k in KIND_WORDS.items() if k == "classic"],
        "motorcycle": [p for p, k in KIND_WORDS.items() if k == "motorcycle"],
    }
    for kind, phrases in groups.items():
        for phrase in sorted(phrases, key=len, reverse=True):
            pf = _fold(phrase)
            if not pf:
                continue
            m = re.search(rf"(\d{{1,3}})\s*{re.escape(pf)}|{re.escape(pf)}\s*[:=]?\s*(\d{{1,3}})", fold)
            if m:
                found[kind] = int(m.group(1) or m.group(2))
                break
    if len(found) == 3 or (partial and found):
        return found
    return None


def parse_mix_count(text: str) -> int | None:
    """A single 0–80 answer to 'how many private/classic/motorcycle?'."""
    fold = _fold(text)
    token = fold.strip()
    if re.fullmatch(r"\d{1,2}", token):
        n = int(token)
        if 0 <= n <= 80:
            return n
    m = re.fullmatch(r"(\d{1,2})\s+(?:plates?|lots?|لوحة|لوحه|لوحات)", token)
    if m:
        n = int(m.group(1))
        if 0 <= n <= 80:
            return n
    return None


def parse_plate_q(text: str) -> str | None:
    fold = _fold(text)
    m = re.search(r"\b(?:plate|لوحة|لوحه)\s*(\d{1,5})\b", fold)
    if m:
        return m.group(1)
    # isolated 1-5 digit token not part of a money/date
    candidates = re.findall(r"(?<!\d)(\d{1,5})(?!\d)", fold)
    cat = parse_category(text)
    if cat is not None:
        candidates = [c for c in candidates if int(c) != cat]
    skip_ctx = ("million", "مليون", "thousand", "dirham", "aed", "target")
    if len(candidates) == 1:
        n = candidates[0]
        # avoid years
        if len(n) == 4 and 1950 <= int(n) <= 2035:
            return None
        if any(w in fold for w in skip_ctx) and int(n) >= 50:
            return None
        return n.lstrip("0") or n
    return None


def wants_contains(text: str) -> bool:
    fold = _fold(text)
    return any(_fold(p) in fold for p in CONTAIN_PHRASES)


def is_yes(text: str) -> bool:
    fold = _fold(text)
    return fold in {_fold(p) for p in YES_PHRASES}


def is_no(text: str) -> bool:
    """A whole-utterance no. 'no' must not match inside 'now' or 'know'."""
    fold = _fold(text)
    return fold in {_fold(p) for p in NO_PHRASES}


def is_keep(text: str) -> bool:
    """Keep the current value. Whole utterance, so 'all the same digits' is not a keep."""
    fold = _fold(text)
    return fold in {_fold(p) for p in KEEP_PHRASES}


def is_change(text: str) -> bool:
    fold = _fold(text)
    return any(_fold(p) in fold for p in CHANGE_PHRASES)


_SMALLTALK = (
    "hi",
    "hello",
    "hey",
    "yo",
    "thanks",
    "thank you",
    "thank you so much",
    "thanks a lot",
    "thanks so much",
    "thank you very much",
    "thanks very much",
    "thx",
    "ty",
    "cheers",
    "ok thanks",
    "okay thanks",
    "good morning",
    "good afternoon",
    "good evening",
    "morning",
    "مرحبا",
    "اهلا",
    "اهلا وسهلا",
    "السلام عليكم",
    "سلام",
    "شكرا",
    "شكرا لك",
    "شكرا لكم",
    "مشكور",
    "تسلم",
    "يعطيك العافيه",
    "يعطيك العافية",
)


def is_smalltalk(text: str) -> bool:
    """Whole-utterance thanks / hello. A thanks plus a command is not small talk."""
    fold = _fold(text)
    token = re.sub(r"[!?.،,ًٌٍّ]+$", "", fold).strip()
    if token in {_fold(p) for p in _SMALLTALK}:
        return True
    if re.fullmatch(r"(thanks|thank you)( (a lot|so much|very much|for (that|this|your help)))?", token):
        return True
    if re.fullmatch(r"شكرا( لك| لكم| جزيل[ااه])?", token):
        return True
    return False


def parse_section(text: str) -> str | None:
    """Which confirm-card field the user wants to edit."""
    fold = _fold(text)
    if any(p in fold for p in ("target", "مستهدف", "المبيعات المستهدفه", "target sales", "the price", "السعر")):
        return "target_aed"
    if any(p in fold for p in ("date", "when", "تاريخ", "موعد", "اليوم")):
        return "auction_date"
    if any(p in fold for p in ("pattern", "style", "نمط", "انماط")):
        return "prefer"
    if any(p in fold for p in ("split", "the split", "توزيع", "kind mix")):
        return "kind_mix"
    kindish = any(p in fold for p in ("kind", "type", "نوع"))
    lotsish = any(
        p in fold
        for p in (
            "number of plates",
            "how many plates",
            "how many plate",
            "the plates",
            "plate count",
            "how many",
            "lots",
            "list size",
            "عدد اللوحات",
            "عدد اللوح",
            "كم لوح",
            "كم لوحة",
        )
    ) or fold in {_fold(p) for p in ("plates", "اللوحات", "لوحات")}
    if kindish and lotsish:
        return "kind"
    if lotsish:
        return "n_lots"
    if kindish:
        return "kind"
    return None


def is_proceed(text: str) -> bool:
    fold = _fold(text)
    return any(_fold(p) in fold for p in PROCEED_PHRASES)


def parse_tab(text: str) -> str | None:
    fold = _fold(text)
    for phrase, tab in sorted(TAB_WORDS.items(), key=lambda kv: -len(kv[0])):
        if phrase == "valuat":
            if _fold(phrase) in fold:
                return tab
            continue
        if _phrase_in(fold, phrase):
            return tab
    return None


def _has_screen_lookup(text: str, tab: str | None) -> bool:
    """A kind / plate / year / etc. that can update the screen the user is on."""
    if parse_digits(text) is not None:
        return True
    if parse_year(text, tab) or parse_month_no(text) or parse_channel(text) or parse_sort(text):
        return True
    if parse_sold_pattern(text) or parse_market_group(text) or parse_market_metric(text) or parse_auction_no(text):
        return True
    if parse_category(text) is not None:
        return True
    kind = parse_kind(text)
    if tab == "market" and kind:
        return True
    if tab in ("available", "book", "value") and kind in ("private", "classic", "motorcycle"):
        return True
    if tab in ("available", "book", "value") and parse_plate_q(text) is not None:
        return True
    return False


def parse_intent(text: str, tab: str | None = None) -> str | None:
    """`tab` is the screen the user is looking at; it settles otherwise ambiguous asks."""
    fold = _fold(text)
    if parse_amount(text) and any(p in fold for p in ("target", "مستهدف", "million", "مليون", "dirham", "درهم")):
        return None
    countish = any(
        p in fold
        for p in (
            "how many",
            "how many are",
            "كم عدد",
            "كم لوح",
            "كم مبيع",
            "كم منها",
            "عدد اللوح",
            "عدد المباع",
        )
    )
    unsoldish = any(p in fold for p in ("unsold", "غير مباع", "غير المباع", "available", "المخزون"))
    soldish = (
        any(p in fold for p in ("past sales", "sold", "البيوع", "المبيعات", "past sale"))
        or ("المباع" in fold and "غير" not in fold)
    ) and not unsoldish
    estimateish = any(p in fold for p in ("estimate", "value this", "value ", "قدّر", "قدر ", "قدر السعر", "سعر اللوح"))
    valuing = any(
        p in fold for p in ("worth", "how much is", "how much for", "value this", "كم تساوي", "كم سعر", "سعر اللوح")
    )
    auction_hit = bool(re.search(r"\bauction\s*#?\s*\d", fold) or re.search(r"\bمزاد\s*#?\s*\d", fold))
    wantish = any(p in fold for p in ("i want", "want to", "ابي", "أريد", "اريد", "ابغى", "خلينا نعمل", "استراتيج"))
    showish = any(p in fold for p in ("show me", "show ", "find ", "display ", "اعرض", "ابحث", "ورني"))
    refineish = any(
        p in fold
        for p in (
            "put ",
            "put the",
            "try ",
            "trying",
            "make it",
            "make that",
            "make this",
            "switch",
            "set it",
            "set the",
            "set to",
            "change it",
            "change to",
            "change the",
            "use ",
            "now ",
            "instead",
            "only ",
            "just ",
            "filter",
            "خلي",
            "حط",
            "جرب",
            "بدل",
            "فقط",
        )
    )
    marketish = any(p in fold for p in ("market", "السوق", "chart", "الرسم", "trend line", "overview"))
    # Only unambiguous browse signals. Pattern words, dates and bare counts
    # belong to the Auction strategy wizard, not to a search.
    named_kind = parse_kind(text)
    filterish = bool(
        parse_year(text)
        or parse_sort(text)
        or parse_channel(text)
        or parse_auction_no(text)
        or parse_market_group(text)
        or parse_market_metric(text)
        # A pattern name is a filter only where there is a pattern filter on screen.
        or (tab in ("market", "book") and parse_sold_pattern(text))
        or (tab in ("market", "book") and parse_month_no(text))
        or (tab in ("market", "book", "available") and parse_digits(text) is not None)
        or (tab in ("available", "book", "value") and parse_plate_q(text) is not None)
        or (tab in ("available", "book", "value") and named_kind in ("private", "classic", "motorcycle"))
        or (tab == "value" and parse_category(text) is not None)
    )
    use_refine = refineish and tab in ("available", "book", "market", "value") and _has_screen_lookup(text, tab)
    if countish and unsoldish:
        return "count_unsold"
    if countish and soldish:
        return "count_sold"
    if countish and tab == "available" and not any(p in fold for p in ("sell", "بيع", "نبيع")):
        return "count_unsold"
    if countish and tab == "book" and not any(p in fold for p in ("sell", "بيع", "نبيع")):
        return "count_sold"
    if parse_plate_q(text) and (estimateish or valuing):
        if parse_lots(text) is not None and any(p in fold for p in ("plates", "plate", "لوحة", "لوحات", "lot", "lots")):
            return None
        return "estimate"
    if tab == "value" and parse_plate_q(text):
        return "estimate"
    if wants_reset(text):
        if unsoldish or tab == "available":
            return "search_unsold"
        if marketish or tab == "market":
            return "market_filter"
        if soldish or tab == "book":
            return "search_sold"
        return None
    if marketish and not unsoldish and not soldish:
        return "market_filter"
    if auction_hit and "strateg" not in fold and "استراتيج" not in fold:
        return "search_sold"
    if unsoldish:
        return "search_unsold"
    if soldish:
        return "search_sold"
    if (showish or filterish or use_refine) and not wantish:
        # Strategy values ("20 plates", "60 million", a full date) belong to the wizard.
        if parse_lots(text) is not None or parse_amount(text) is not None or parse_kind_mix(text):
            return None
        if parse_date(text, None):
            return None
        # No tab named: keep the user on the screen they are already looking at.
        if tab == "book":
            return "search_sold"
        if tab == "market":
            return "market_filter"
        if tab == "value":
            return "estimate"
        if tab == "pattern" and not showish:
            return None
        return "search_unsold"
    if parse_plate_q(text):
        if tab == "available":
            return "search_unsold"
        if tab == "book":
            return "search_sold"
    return None


def parse_year(text: str, tab: str | None = None) -> str | None:
    """Only with a year cue, so a 4-digit plate is never read as a year.
    On Market / Past sales a lone 19xx/20xx is a year ("show me 2025")."""
    fold = _fold(text)
    m = re.search(r"(?:year|سنة|سنه|عام)\D{0,12}(19\d{2}|20\d{2})\b", fold)
    if m:
        return m.group(1)
    m = re.search(r"(19\d{2}|20\d{2})\s*(?:year|سنة|سنه|عام)", fold)
    if m:
        return m.group(1)
    m = re.search(r"\b(?:in|during|from|for|at|on|of|about|في|خلال|عن)\s+(19\d{2}|20\d{2})\b", fold)
    if m:
        return m.group(1)
    # "july 2025": a month name makes the neighbouring number a year.
    if parse_month_no(text):
        m = re.search(r"\b(19\d{2}|20\d{2})\b", fold)
        if m:
            return m.group(1)
    if tab in ("market", "book"):
        hits = re.findall(r"\b(19\d{2}|20\d{2})\b", fold)
        if len(hits) == 1:
            return hits[0]
        if any(p in fold for p in ("this year", "هذه السنة", "هذي السنة", "السنة دي", "العام الحالي")):
            return str(date.today().year)
        if any(p in fold for p in ("last year", "السنة الماضية", "السنه الماضيه", "العام الماضي")):
            return str(date.today().year - 1)
    return None


def parse_month_no(text: str) -> int | None:
    """Whole words only, so 'market' is not read as March."""
    fold = _fold(text)
    for name, mo in sorted(MONTHS.items(), key=lambda kv: -len(kv[0])):
        nf = _fold(name)
        if not re.search(rf"(?<![a-z\u0600-\u06ff]){re.escape(nf)}(?![a-z\u0600-\u06ff])", fold):
            continue
        if nf == "may" and not re.search(r"\d|month|شهر", fold):
            continue  # "may" is usually the verb
        return mo
    return None


def parse_sort(text: str) -> str | None:
    fold = _fold(text)
    price = (
        "highest price",
        "highest",
        "most expensive",
        "priciest",
        "top price",
        "biggest sale",
        "dearest",
        "اغلى",
        "الاغلى",
        "اعلى سعر",
    )
    newest = ("newest", "latest", "most recent", "recent", "الاحدث", "احدث", "الاخيره")
    if any(p in fold for p in price):
        return "price"
    if any(p in fold for p in newest):
        return "date"
    return None


def parse_channel(text: str) -> str | None:
    fold = _fold(text)
    if any(p in fold for p in ("electronic", "online", "الكتروني", "اونلاين", "عبر الانترنت")):
        return "electronic"
    if any(p in fold for p in ("live", "in the room", "حضوري", "في القاعه", "بالقاعه")):
        return "live"
    return None


def parse_sold_pattern(text: str) -> str | None:
    """Past sales supports a single pattern filter."""
    pats = parse_patterns(text) or []
    for p in pats:
        if p in ("repdigit", "palindrome", "round", "paired"):
            return p
    return None


_MARKET_GROUPS = {
    "digits": ("digit", "خانات", "خانه"),
    "category": ("category", "categories", "فئة", "فئه", "الفئات"),
    "channel": ("channel", "live vs", "electronic vs", "قناة", "قناه"),
    "pattern": ("pattern", "style", "نمط", "انماط"),
    "kind": ("kind", "type", "نوع", "الانواع"),
}


def parse_market_group(text: str) -> str | None:
    fold = _fold(text)
    if not any(p in fold for p in ("group", "break down", "breakdown", "split by", "by ", "حسب", "تجميع")):
        return None
    for group, words in _MARKET_GROUPS.items():
        if any(w in fold for w in words):
            return group
    return None


def parse_market_metric(text: str) -> str | None:
    fold = _fold(text)
    past = any(p in fold for p in ("past sales", "past sale", "البيوع السابقه", "المبيعات السابقه"))
    if any(
        p in fold
        for p in (
            "how many sales",
            "number of sales",
            "count of sales",
            "sales count",
            "as count",
            "as counts",
            "عدد المبيعات",
            "عدد البيوع",
        )
    ):
        return "n"
    # Bare "count" still flips Market to the sales tally.
    if not past and re.search(r"\bcount\b", fold):
        return "n"
    if (
        not past
        and re.search(r"\bshow(?:\s+me)?\s+(?:the\s+)?sales\b", fold)
        and not any(p in fold for p in ("money", "aed", "dirham", "revenue"))
    ):
        return "n"
    if any(p in fold for p in ("instead of money", "not money", "not the money", "بدل المال")):
        return "n"
    if any(p in fold for p in ("money", "aed", "dirham", "revenue", "value", "المال", "الدراهم", "القيمة", "القيمه")):
        return "aed"
    return None


def _phrase_in(fold: str, phrase: str) -> bool:
    """Whole words/phrases only, so 'reset' does not hit 'preset' and 'clear' does not hit 'clearly'."""
    nf = _fold(phrase)
    if not nf:
        return False
    return bool(re.search(rf"(?<![a-z0-9\u0600-\u06ff]){re.escape(nf)}(?![a-z0-9\u0600-\u06ff])", fold))


def wants_reset(text: str) -> bool:
    """'reset the filters', 'back to default', 'put them back to normal'."""
    fold = _fold(text)
    if fold in {
        "reset",
        "clear",
        "default",
        "defaults",
        "unfilter",
        "امسح",
        "افتراضي",
        "الافتراضي",
    }:
        return True
    phrases = (
        "reset",
        "clear",
        "reset the filter",
        "reset filters",
        "reset filter",
        "reset it",
        "reset them",
        "reset this",
        "reset all",
        "clear the filter",
        "clear filters",
        "clear filter",
        "clear all",
        "clear them",
        "remove the filter",
        "remove filters",
        "remove filter",
        "no filter",
        "no more filter",
        "without filter",
        "start over",
        "from scratch",
        "start fresh",
        "back to default",
        "to default",
        "the default",
        "defaults",
        "back to normal",
        "to normal",
        "the original",
        "undo the filter",
        "undo filter",
        "take off the filter",
        "turn off the filter",
        "filter off",
        "unfilter",
        "wipe the filter",
        "wipe filter",
        "filters back",
        "put the filter",
        "put filters",
        "make the filter",
        "امسح",
        "الغ الفلتر",
        "الغ الفلاتر",
        "بدون فلتر",
        "بدون فلاتر",
        "من البدايه",
        "من البداية",
        "افتراضي",
        "الافتراضي",
        "ارجع الفلتر",
        "ارجع الفلاتر",
        "رجع الفلتر",
        "رجع الفلاتر",
        "صفر الفلتر",
        "صفر الفلاتر",
        "صفّر",
        "الغ التصفية",
        "الغ التصفيه",
        "بدون تصفية",
        "بدون تصفيه",
        "اعد الضبط",
        "اعد التعيين",
        "الوضع العادي",
        "الوضع الطبيعي",
        "الوضع الافتراضي",
        "خل الفلاتر",
        "خلي الفلاتر",
    )
    if any(_phrase_in(fold, p) for p in phrases):
        return True
    # 'filters' + a reset-ish word, for 'put the filters to default/normal'
    if (
        _phrase_in(fold, "filter")
        or _phrase_in(fold, "filters")
        or _phrase_in(fold, "فلتر")
        or _phrase_in(fold, "فلاتر")
        or _phrase_in(fold, "تصفيه")
    ):
        return any(
            _phrase_in(fold, p)
            for p in (
                "reset",
                "clear",
                "default",
                "defaults",
                "normal",
                "original",
                "undo",
                "remove",
                "wipe",
                "عادي",
                "عاديه",
                "طبيعي",
                "طبيعيه",
                "افتراضي",
                "افتراضيه",
                "الوضع",
                "امسح",
                "الغ",
                "ارجع",
                "رجع",
                "صفر",
            )
        )
    return False


def parse_language(text: str) -> str | None:
    """Explicit language switch only. 'in arabic', 'switch to english', 'بالعربي'."""
    fold = _fold(text)
    wants = any(
        p in fold
        for p in ("switch", "change", "speak", "talk", "use ", " in ", "بالـ", "تحدث", "حول", "غير", "بال")
    )
    ar = any(p in fold for p in ("arabic", "عربي", "العربية", "بالعربي"))
    en = any(p in fold for p in ("english", "انجليزي", "إنجليزي", "الانجليزية", "بالانجليزي"))
    if ar and not en:
        return "ar" if wants or fold.strip() in ("arabic", "عربي", "العربية") else None
    if en and not ar:
        return "en" if wants or fold.strip() in ("english", "انجليزي", "إنجليزي") else None
    return None


def extract_entities(text: str, ui_state: dict[str, Any] | None = None) -> dict[str, Any]:
    limits = None
    if ui_state and isinstance(ui_state.get("strategy"), dict):
        limits = ui_state["strategy"].get("limits")
    raw = text or ""
    fold = _fold(raw)
    amount = parse_amount(raw)
    lots = parse_lots(raw)
    if lots is not None and amount is not None and lots == amount:
        lots = None
    if lots is not None and lots > 80 and "plate" not in fold and "لوحة" not in fold and "لوحه" not in fold and "lot" not in fold:
        lots = None
    digits = parse_digits(raw)
    if lots is not None and digits is not None and lots == digits:
        if any(p in fold for p in ("digit", "خانة", "خانه", "خانات", "ارقام", "أرقام")):
            lots = None
    category = parse_category(raw)
    auction = parse_auction_no(raw)
    mix = parse_kind_mix(raw)
    q = parse_plate_q(raw)
    if digits is not None and q == str(digits):
        q = None
    if category is not None and q == str(category):
        if any(p in fold for p in ("categor", "فئة", "فئه")) and not any(p in fold for p in ("plate", "لوحة", "لوحه")):
            q = None
    if auction is not None and q == str(int(auction) if str(auction).isdigit() else auction):
        q = None
    if lots is not None and q == str(lots):
        q = None
    kind = parse_kind(raw)
    strat = (ui_state or {}).get("strategy") if isinstance((ui_state or {}).get("strategy"), dict) else {}
    filling_all = kind == "all" or strat.get("kind") == "all"
    if not mix and filling_all:
        mix = parse_kind_mix(raw, partial=True)
    if mix:
        kind = "all"
    contains = wants_contains(raw)
    current_tab = str((ui_state or {}).get("tab") or "") or None
    tab = parse_tab(raw)
    year = parse_year(raw, tab or current_tab)
    if q is not None and year == q:
        q = None
    if not tab and wants_start_strategy(raw):
        tab = "pattern"
    intent = parse_intent(raw, tab or current_tab)
    out: dict[str, Any] = {
        "kind": kind,
        "kind_mix": mix,
        "patterns": parse_patterns(raw),
        "amount_aed": amount,
        "n_lots": lots,
        "date": parse_date(raw, limits),
        "q": q,
        "digits": digits,
        "category": category,
        "auction": auction,
        "year": year,
        "sort": parse_sort(raw),
        "channel": parse_channel(raw),
        "sold_pattern": parse_sold_pattern(raw),
        "month": parse_month_no(raw),
        "group_by": parse_market_group(raw),
        "metric": parse_market_metric(raw),
        "tab": tab,
        "current_tab": current_tab,
        "reset": wants_reset(raw),
        "set_lang": parse_language(raw),
        "intent": intent,
        "contains": contains,
        "yes": is_yes(raw),
        "no": is_no(raw),
        "change": is_change(raw),
        "section": parse_section(raw),
        "proceed": is_proceed(raw),
        "smalltalk": is_smalltalk(raw),
        "normalized_text": ascii_digits(raw),
    }
    bind_screen_intent(out, raw)
    return out


SCREEN_INTENT = {
    "available": "search_unsold",
    "book": "search_sold",
    "market": "market_filter",
    "value": "estimate",
}

# Market is the home screen: a bare kind still starts Auction strategy.
# Kind on Unsold / Past sales / Estimate updates that view.
_SCREEN_FIELDS = {
    "available": ("q", "digits", "kind", "reset"),
    "book": ("q", "digits", "kind", "year", "month", "channel", "sold_pattern", "auction", "sort", "reset"),
    "market": ("digits", "year", "month", "channel", "sold_pattern", "group_by", "metric", "reset"),
    "value": ("q", "kind", "category"),
}


def bind_screen_intent(entities: dict[str, Any], text: str) -> None:
    """On a data screen, a kind / number / year / etc. updates that view, not the wizard."""
    if entities.get("intent") or entities.get("smalltalk"):
        return
    here = entities.get("tab") or entities.get("current_tab")
    if here not in SCREEN_INTENT:
        return
    fold = _fold(text)
    if entities.get("n_lots") or entities.get("amount_aed") or entities.get("date") or entities.get("kind_mix"):
        return
    if entities.get("proceed") or wants_start_strategy(text):
        return
    if any(p in fold for p in ("sell", "selling", "auction list", "بيع", "نبيع", "ابيع", "استراتيج")):
        return
    hits = False
    for key in _SCREEN_FIELDS[here]:
        val = entities.get(key)
        if key == "kind" and val == "all" and here in ("available", "book"):
            continue
        if val:
            hits = True
            break
    if hits:
        entities["intent"] = SCREEN_INTENT[here]
