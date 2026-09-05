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
    "every kind": "all",
    "الكل": "all",
    "كل الأنواع": "all",
    "كل الانواع": "all",
    "كل الأنواع": "all",
}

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
        m = re.search(rf"(?:(\d{{1,2}})\s*(?:st|nd|rd|th)?\s*{re.escape(name)})|(?:{re.escape(name)}\s*(\d{{1,2}})(?:st|nd|rd|th)?)", fold)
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
        if 1 <= n <= 80:
            return n
    if re.fullmatch(r"\d{1,2}", fold.strip()):
        n = int(fold.strip())
        if 8 <= n <= 80:
            return n
    return None


def parse_digits(text: str) -> int | None:
    fold = _fold(text)
    m = re.search(r"\b([1-5])\s*-?\s*digits?\b", fold)
    if m:
        return int(m.group(1))
    m = re.search(r"\b([1-5])\s*(?:أرقام|ارقام|رقم)\b", fold)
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


def parse_kind_mix(text: str) -> dict[str, int] | None:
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
    if len(found) == 3:
        return found
    return None


def parse_plate_q(text: str) -> str | None:
    fold = _fold(text)
    m = re.search(r"\b(?:plate|لوحة|لوحه)\s*(\d{1,5})\b", fold)
    if m:
        return m.group(1)
    # isolated 1-5 digit token not part of a money/date
    candidates = re.findall(r"(?<!\d)(\d{1,5})(?!\d)", fold)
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


def is_proceed(text: str) -> bool:
    fold = _fold(text)
    return any(_fold(p) in fold for p in PROCEED_PHRASES)


def parse_tab(text: str) -> str | None:
    fold = _fold(text)
    for phrase, tab in sorted(TAB_WORDS.items(), key=lambda kv: -len(kv[0])):
        if _fold(phrase) in fold:
            return tab
    return None


def parse_intent(text: str) -> str | None:
    fold = _fold(text)
    if parse_amount(text) and any(p in fold for p in ("target", "مستهدف", "million", "مليون", "dirham", "درهم")):
        return None
    countish = any(p in fold for p in ("how many", "كم عدد", "كم لوح", "كم مبيع", "عدد اللوح", "عدد المباع"))
    unsoldish = any(p in fold for p in ("unsold", "غير مباع", "غير المباع", "available", "المخزون"))
    soldish = (
        any(p in fold for p in ("past sales", "sold", "البيوع", "المبيعات", "past sale"))
        or ("المباع" in fold and "غير" not in fold)
    ) and not unsoldish
    estimateish = any(p in fold for p in ("estimate", "value this", "value ", "قدّر", "قدر ", "قدر السعر", "سعر اللوح"))
    auction_hit = bool(re.search(r"\bauction\s*#?\s*\d", fold) or re.search(r"\bمزاد\s*#?\s*\d", fold))
    wantish = any(p in fold for p in ("i want", "want to", "ابي", "أريد", "اريد", "ابغى", "خلينا نعمل", "استراتيج"))
    showish = any(p in fold for p in ("show me", "show ", "find ", "display ", "اعرض", "ابحث", "ورني"))
    if countish and unsoldish:
        return "count_unsold"
    if countish and soldish:
        return "count_sold"
    if estimateish:
        return "estimate"
    if auction_hit and "strateg" not in fold and "استراتيج" not in fold:
        return "search_sold"
    if unsoldish:
        return "search_unsold"
    if soldish:
        return "search_sold"
    if showish and not wantish:
        return "search_unsold"
    return None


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
    auction = parse_auction_no(raw)
    mix = parse_kind_mix(raw)
    q = parse_plate_q(raw)
    if digits is not None and q == str(digits):
        q = None
    if auction is not None and q == str(int(auction) if str(auction).isdigit() else auction):
        q = None
    if lots is not None and q == str(lots):
        q = None
    kind = parse_kind(raw)
    if mix:
        kind = "all"
    contains = wants_contains(raw)
    intent = parse_intent(raw)
    out: dict[str, Any] = {
        "kind": kind,
        "kind_mix": mix,
        "patterns": parse_patterns(raw),
        "amount_aed": amount,
        "n_lots": lots,
        "date": parse_date(raw, limits),
        "q": q,
        "digits": digits,
        "auction": auction,
        "tab": parse_tab(raw),
        "set_lang": parse_language(raw),
        "intent": intent,
        "contains": contains,
        "yes": is_yes(raw),
        "proceed": is_proceed(raw),
        "normalized_text": ascii_digits(raw),
    }
    return out
