"""Typo repair before the rules read a turn.

"estimat 7777 privat categry 8" should do what "estimate 7777 private category 8" does.
Only words the desk itself understands are targets (harvested from the rule tables and the
knowledge base), and only long-enough, unknown words are touched, so normal English is left alone.
"""

from __future__ import annotations

import difflib
import re
from functools import lru_cache

_WORD = re.compile(r"[A-Za-z]+")
_LATIN_TOKEN = re.compile(r"[A-Za-z]{3,}")

# Words people type that must never be "fixed" into a desk word.
_COMMON = set(
    """
    a about above after again against all also am an and any are around as ask at away back be because been before
    being below best between big both but by can cannot come could day days did do does doing done down during each
    else even ever every few find first for from full get give go goes going good got great had has have having he
    help her here high him his how i if in into is it its just keep kind know last least less let like list little
    long look lot lots low made make many may me mean more most much must my need never new next no not now number
    of off old on once one only open or other our out over own page part people please put really right same say
    see sell send set she should show so some sort start still such sure take tell than thank thanks that the
    their them then there these they thing things think this those through time to today too top try two up us
    use very want was way we well were what when where which while who why will with without word work would year
    years yes yet you your hello hey okay ok hmm what's whats dont don't cant can't wont won't im i'm it's lets
    let's gonna wanna gotta mine hot cool fine nice wow yeah yep nope maybe please pls thx plz ty cheers again
    another same different between total sum average mean money cash dirham dirhams aed million thousand billion
    month months week weeks today tomorrow yesterday morning evening night latest newest oldest highest lowest
    cheapest expensive cheap biggest smallest largest more less most least first second third
    """.split()
)

_EXTRA_TARGETS = (
    "estimate estimates valuation value price prices private classic classics motorcycle motorcycles motorbike "
    "palindrome palindromes repdigit sequence sequences alternating paired round year combination combinations "
    "meaningful pattern patterns category categories digits digit electronic online live auction auctions dashboard "
    "unsold inventory available sold sales compare comparison strategy ownership transfers transfer grants titled "
    "mulkiya committee evaluator director general export excel build rebuild preview filter filters arabic english "
    "confidence trend season seasonal preferences remember forget evaluation evaluator evaluate estimation "
    "sequential step steps meaning palindromic electronically distinctive premium ordinary numbers plates plate "
    "average highest cheapest expensive biggest latest newest oldest digits transfer transferred grant granted "
    "dashboard dashboards analysis market estimate estimated valuation director chairman approve approved reject "
    "rejected documents licence license letter company individual request requests submit download spreadsheet "
    "category categories motorcycle classic private"
).split()

# Words that read like typos of a desk word but are ordinary English. Never "fix" them.
_PROTECT = set(
    """
    save saved saves saving clear cleared reset apply applied sort sorted search searched filter filtered
    normal normally default defaults start started stop stopped show shown showing open opened close closed
    change changed changes switch switched remove removed delete deleted value values valued price priced
    pricing sale sales seller sellers sell selling sold buyer buyers buying bought round rounds paired pair
    pairs year yearly years plate plates number numbers digit digits pattern patterns kind kinds type types
    live lively alive online offline electric electronic print printed export exported import imported
    report reports reported total totals count counts counted month monthly months week weekly date dated
    dates daily auction auctioned auctions list listed lists table tables chart charts graph graphs
    priciest pricier pricey pricy cheapest cheaper cheap costly costliest expensive dearest highest lowest
    biggest smallest largest greatest worst richest mode modes theme dark light night day
    """.split()
)

# Real words that sit one or two letters from a desk word ("action" / "auction", "places" / "plates",
# "picked" / "priced"). Found by running real English neighbours of every target through the fixer.
_PROTECT |= set(
    """
    move moves moving mover mowers owner owners title titles tilted entitled grantee granter granite grunted grated
    guaranteed transform transformed transforms action actions caution fraction suction traction valuable bank banks
    blanket attack attacks appear appears analyst analysts analyse analyses analyze circulated circulation chairmen
    chairs charms chats carts commit commits accompany comparing commuted conference conferences container precision
    recline distinct estate extract expert experts failing filling calling felling fillers filler fitter falter forged
    genera hockey earning earnings leaning yearning ledge leader leaders latter litter longing logging machinery marked
    marker markers moaning kissing repaired pipers martial particle patter matters batters percent prison parson places
    planes plants references reviewed prince picked pricked prized prided primed predicted pieces prizes princes primes
    prides princess progress profess rage rebuilt dejected ejected respected reflected rinsing raising arising scales
    research starch solid resource resources summit tend tuned turner untold unsolved unload verses waver waiter
    happened decided declined declines licensed lived lives multiplied multiplies ordinarily plated recorded recorder
    sequenced sourced strategic submitted titles compared compares computer compute computes confident contained
    documented evaluated privatize ranger ranged approval alternate alternative distinction capability calculate
    calculator committed flies beverage beverages overage leverage coverage higher highs lowers lowered cheaper cheapen
    latent lattes lately bigger newer olden expansive extensive expense expenses billion mullion minion smaller larger
    largely largess newsiest
    """.split()
)

# Everyday words the rules read ("average price", "highest sale"): typos of them are repaired too.
_COMMON_TARGETS = frozenset(
    "average highest lowest cheapest latest biggest newest oldest expensive smallest largest million".split()
)

# Endings that make another form of the same word: "moves" / "movers", "compared" / "compare".
_INFLECT = frozenset(
    "s es ed ing er ers ly ily e y ion ions ive or ors ee ees ment ments ship ity ities ance ence ant ent al ic ical "
    "ize ized ise ised ist ists ation ations".split()
)


def _ending(rest: str, stem_end: str) -> bool:
    if rest in _INFLECT:
        return True
    # a doubled last letter: submit / submitted, transfer / transferring
    return len(rest) > 1 and rest[0] == stem_end and rest[1:] in _INFLECT


def _same_stem(low: str, best: str) -> bool:
    """Two forms of one word ('moves' / 'movers', 'titles' / 'titled'), not a typo of one another.

    The typed word has to carry its own ending, so 'privat' is still read as 'private'; and a dropped
    letter at the joint ('prics' / 'prices', 'transfered' / 'transferred') is still a typo."""
    p = 0
    while p < min(len(low), len(best)) and low[p] == best[p]:
        p += 1
    for k in range(p, max(3, p - 3) - 1, -1):
        a, b = low[k:], best[k:]
        if not a or a == b or b[1:] == a or a[1:] == b or {a, b} in ({"s", "es"}, {"ance", "ence"}, {"ant", "ent"}):
            continue  # a dropped letter, or the classic -ance / -ence slip: a typo
        end = low[k - 1] if k else ""
        if _ending(a, end) and (not b or _ending(b, end)):
            return True
    return False


def _harvest_targets() -> set[str]:
    """Desk words only: the curated list plus the knowledge base vocabulary.

    The rule tables are not harvested: they hold stems, typo variants and everyday verbs
    ("saved", "xyxyx"), which would make ordinary words look like typos.
    """
    words: set[str] = set(_EXTRA_TARGETS)
    try:
        from .knowledge import TOPICS

        for t in TOPICS:
            for k in t.keys:
                for w in _WORD.findall(k):
                    if len(w) >= 5:
                        words.add(w.lower())
    except Exception:
        pass
    return {w for w in words if w not in _COMMON} | _COMMON_TARGETS


@lru_cache(maxsize=1)
def targets() -> tuple[str, ...]:
    return tuple(sorted(_harvest_targets()))


@lru_cache(maxsize=4096)
def _fix_word(low: str) -> str | None:
    vocab = targets()
    if low in _COMMON or low in vocab or low in _PROTECT:
        return None
    for form in (low + "s", low[:-1] if low.endswith("s") else "", low[:-2] if low.endswith("es") else ""):
        if form and (form in vocab or form in _COMMON):
            return None  # a plural or singular of a known word is not a typo
    if len(low) < 4:
        return None
    for i in range(1, len(low) - 1):
        swapped = low[:i] + low[i + 1] + low[i] + low[i + 2 :]
        if swapped != low and swapped in vocab:
            return swapped  # two letters typed the wrong way round: "slaes", "prcie"
    cutoff = 0.84 if len(low) <= 5 else 0.8
    hits = difflib.get_close_matches(low, vocab, n=2, cutoff=cutoff)
    if not hits:
        return None
    best = hits[0]
    if len(hits) > 1:
        a = difflib.SequenceMatcher(None, low, hits[0]).ratio()
        b = difflib.SequenceMatcher(None, low, hits[1]).ratio()
        if abs(a - b) < 0.02 and hits[0][:3] != hits[1][:3]:
            return None  # two equally good guesses: do not pick one
    if best[0] != low[0] and len(low) < 7:
        return None  # a wrong first letter on a short word is usually a different word
    for suffix in ("ly", "s", "es", "ed", "er", "ers", "ing", "al", "ally", "ion", "ions", "ity", "ness", "ment", "y"):
        if best == low + suffix or low == best + suffix:
            return None  # "normal" is a word, not a typo for "normally"
    if low[:4] == best[:4] and low.endswith(("est", "iest", "ier", "ey")):
        return None  # "priciest" is "pricey" at its most, not a typo for "prices"
    if _same_stem(low, best):
        return None  # "moves" is not a typo for "movers"
    if best in _COMMON_TARGETS and best.endswith("est") and not (low.endswith("st") and low[:2] == best[:2]):
        return None  # "slowest", "coldest", "highness" are other words, not typos for "lowest" / "oldest" / "highest"
    return best


# Chat shorthand people type on a phone. Whole words only, Latin only.
_ABBREV = {
    "hw": "how", "mny": "many", "mch": "much", "wat": "what", "wht": "what", "u": "you", "ur": "your",
    "yr": "year", "yrs": "years", "rn": "right now", "n": "and", "abt": "about", "b4": "before",
    "cuz": "because", "bc": "because", "lst": "last", "prev": "previous", "nxt": "next", "tmrw": "tomorrow",
}
_ABBREV_RX = re.compile(r"(?<![\w'])(" + "|".join(sorted(map(re.escape, _ABBREV), key=len, reverse=True)) + r")(?![\w'])", re.I)


def correct(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Return the repaired text and the (typed, read-as) pairs. Arabic and numbers pass through."""
    s = str(text or "")
    fixes: list[tuple[str, str]] = []

    def expand(m: re.Match[str]) -> str:
        word = m.group(0)
        if word.isupper() and len(word) > 1:
            return word
        full = _ABBREV[word.lower()]
        fixes.append((word, full))
        return full

    s = _ABBREV_RX.sub(expand, s)

    def sub(m: re.Match[str]) -> str:
        word = m.group(0)
        if word.isupper():
            return word  # XYXY, AED, ADTR, DG: codes, not typos
        fixed = _fix_word(word.lower())
        if not fixed:
            return word
        fixes.append((word, fixed))
        return fixed

    out = _LATIN_TOKEN.sub(sub, s)
    return out, fixes
