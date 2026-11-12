"""More training seeds (round 2): real-style messages, chart questions, show-vs-draw pairs, follow-ups.

Labels still come from the desk (rules + guide) in build_dataset.py; this file only says what to ask
and on which screen.
"""

from __future__ import annotations

import random

M = {"tab": "market"}

# Messages typed in the browser tests (rounds A-D), all starting on Auction Dashboard.
FRESH = [
    ("en", "lemme see the 3 digit classics that sold in 2024"),
    ("en", "pull up unsold motorbike plates with 4 numbers"),
    ("en", "what would plate 2020 private category 5 sell for"),
    ("en", "price check 88888 classic"),
    ("en", "auction dashboard but just the online sales"),
    ("en", "show me palindromes from last year"),
    ("en", "2025 vs 2023 please"),
    ("en", "compare live with electronic"),
    ("en", "take me to transfers"),
    ("en", "where's the ownership dashboard"),
    ("en", "i need to build an auction list"),
    ("en", "group the chart by pattern"),
    ("en", "switch to counting sales not money"),
    ("en", "find plate 7 in past sales"),
    ("en", "highest prices first in past sales"),
    ("en", "how many unsold 2 digit plates are there"),
    ("en", "biggest auction ever?"),
    ("en", "go back to the main dashboard"),
    ("en", "estmate 1234 privte categry 3"),
    ("en", "shwo me sequnce plates"),
    ("en", "explain how the ownership price works"),
    ("en", "what does XYXY mean"),
    ("en", "what's trending with motorcycles"),
    ("en", "only electronic in 2025 on the dashboard"),
    ("en", "show me motorcycle sales grouped by digits"),
    ("ar", "ورني المبيعات السابقة للكلاسيك"),
    ("ar", "ابي غير المباعة الخماسية"),
    ("ar", "كم تسوى اللوحة 3333 فئة 12"),
    ("ar", "قارن 2024 و 2025"),
    ("ar", "ودني لوحة التنازل"),
    ("ar", "اعرض المتناظر في لوحة المزاد"),
    ("ar", "رتب المبيعات السابقة من الاغلى"),
    ("ar", "وش يعني الطردي العكسي"),
    ("ar", "شو الرائج في الدراجات"),
    ("ar", "ابي اجهز قائمة مزاد"),
    ("ar", "كيف ينحسب سعر التمليك"),
    ("ar", "كم لوحة غير مباعة رباعية"),
    ("en", "yo whats 555 private cat 2 worth rn"),
    ("en", "i wanna see all the 1 digit sales"),
    ("en", "unsold classics pls"),
    ("en", "can you show 2023 only"),
    ("en", "flip it to show number of sales"),
    ("en", "show the round number plates"),
    ("en", "compare auction 80 and auction 81"),
    ("en", "what about electronic vs live in 2025"),
    ("en", "open estimate for 999 classic"),
    ("en", "past sales but sorted by price"),
    ("en", "how much did plates make in total last year"),
    ("en", "which auction had the most lots"),
    ("en", "go to ownership"),
    ("en", "show me what nobody bought in private 3 digit"),
    ("en", "palindrome sales in 2024 please"),
    ("en", "whats the average for 4 digit privates"),
    ("en", "help me plan an auction"),
    ("en", "what can u do"),
    ("en", "why is my category empty in ownership"),
    ("ar", "ابي اشوف المبيعات الالكترونية في 2024"),
    ("ar", "قدر لي 1212 فئة 7"),
    ("ar", "غير المباعة دراجات ثلاثية"),
    ("ar", "قارن الحضوري مع الالكتروني"),
    ("ar", "افتح لوحة الملكية"),
    ("ar", "المبيعات السابقة الاغلى اول"),
    ("ar", "كم مجموع مبيعات 2025"),
    ("ar", "وش اكبر مزاد"),
    ("ar", "ابي ابيع لوحات"),
    ("ar", "اشرح لي نطاق السعر"),
    ("ar", "اعرض الدائري"),
    ("en", "hey so my manager asked me to check how much plate 6666 private category 9 might go for, can you help"),
    ("en", "SHOW ME UNSOLD 3 DIGIT PRIVATE PLATES"),
    ("en", "palindromes 2025 pls"),
    ("en", "u got the past sales for auction 85"),
    ("en", "i was wondering whether 2024 was better than 2025 overall"),
    ("en", "estimate 50 motorcycle"),
    ("en", "lemme look at the electronic sales from 2023"),
    ("en", "what plates are the hottest rn"),
    ("en", "total number of sales for classics?"),
    ("en", "can u explain what the confidence thing means on the estimate"),
    ("en", "bring up the ownership dashboard real quick"),
    ("en", "i wanna auction off some plates next month"),
    ("en", "sort past sales newest first"),
    ("ar", "ابي اشوف palindromes حق 2025"),
    ("ar", "estimate 7007 فئة 4"),
    ("ar", "مرحبا ممكن تعطيني سعر اللوحة 44444 خصوصي فئة 15 لو سمحت"),
    ("ar", "وريني اللوحات الرباعية الغير مباعة"),
    ("ar", "كم متوسط سعر الثلاثي الخصوصي"),
    ("ar", "قارن مزاد 85 مع 86"),
    ("ar", "شو اللي ماشي في السوق هالايام"),
    ("ar", "وين القى التنازلات"),
    ("ar", "ابي اغير اللغة للانجليزي"),
    ("en", "quick q: value of 31 private cat 1?"),
    ("en", "need the unsold list for 5 digit plates"),
    ("en", "dashboard, classic only, 2024"),
    ("en", "put 2023 and 2024 side by side"),
    ("en", "go to the estimate page"),
    ("en", "what did plate 100 sell for before"),
    ("en", "run the numbers on all same digit plates"),
    ("en", "who decides on ownership requests"),
    ("en", "whats the range on an estimate mean"),
    ("en", "how many plates sold in 2025"),
    ("en", "i'd like to open past sales and filter to live"),
    ("en", "change the chart to group by kind"),
    ("en", "hows the 4 digit market looking lately"),
    ("ar", "ابي تقدير للوحة 9999 فئة 1"),
    ("ar", "اعرض غير المباعة كلاسيك"),
    ("ar", "قارن 2023 مع 2025"),
    ("ar", "افتح المبيعات السابقة لمزاد 86"),
    ("ar", "وش هي الفئات"),
    ("ar", "كم عدد اللوحات الغير مباعة"),
    ("ar", "حول الرسم لعدد المبيعات"),
    ("ar", "ابي ابدا مزاد جديد"),
]

SLICES = [
    ("palindromes", "الطردي العكسي"),
    ("palindrome plates", "لوحات الطردي العكسي"),
    ("classic plates", "الكلاسيك"),
    ("classics", "لوحات الكلاسيك"),
    ("4 digit plates", "اللوحات الرباعية"),
    ("3 digit private plates", "الخصوصي الثلاثي"),
    ("motorcycles", "الدراجات"),
    ("motorcycle plates", "لوحات الدراجات"),
    ("round number plates", "الارقام الدائرية"),
    ("all same digit plates", "الارقام المتماثلة"),
    ("electronic sales", "المبيعات الالكترونية"),
    ("live sales", "المبيعات الحضورية"),
    ("2 digit plates", "اللوحات الثنائية"),
    ("plates", "اللوحات"),
]
DIMS = [("kind", "النوع"), ("pattern", "النمط"), ("digits", "عدد الخانات"), ("category", "الفئة"), ("channel", "طريقة البيع")]
YEARS = [2023, 2024, 2025, 2026]

EN_TREND = [
    "how did {s} do in {y}",
    "how have {s} sold over the years",
    "{s} sales by month in {y}",
    "monthly sales for {s}",
    "how are {s} doing",
    "what's the trend for {s}",
    "{s} by year",
    "how were {s} in {y}",
]
AR_TREND = [
    "كيف كانت مبيعات {s} في {y}",
    "مبيعات {s} حسب الشهر في {y}",
    "كيف ماشية مبيعات {s}",
    "اتجاه مبيعات {s}",
    "مبيعات {s} سنويا",
]
EN_BREAK = [
    "breakdown of {y} sales by {d}",
    "which {d} makes the most money",
    "which {d} sold the most in {y}",
    "share of sales by {d}",
    "average price by {d}",
    "sales split by {d} for {s}",
]
AR_BREAK = [
    "توزيع مبيعات {y} حسب {d}",
    "وش اكثر {d} يجيب فلوس",
    "نسبة المبيعات حسب {d}",
    "متوسط السعر حسب {d}",
]
EN_TOP = ["top {n} sales in {y}", "most expensive {s}", "top {n} {s}", "the {n} highest sales ever", "priciest {s} in {y}"]
AR_TOP = ["اغلى {n} مبيعات في {y}", "اغلى {s}", "اعلى {n} مبيعات"]
EN_CMP = [
    "compare {y1} vs {y2}",
    "how does {y1} compare to {y2} for {s}",
    "was {y1} better than {y2}",
    "{s}: {y1} against {y2}",
    "compare live and electronic for {s}",
    "auction {a} vs auction {b}",
]
AR_CMP = ["قارن {y1} مع {y2}", "هل {y1} احسن من {y2} في {s}", "قارن الحضوري والالكتروني في {s}", "قارن مزاد {a} مع {b}"]
EN_SHOW = [
    "show me {s} in {y}",
    "open the dashboard for {s}",
    "filter the dashboard to {s} {y}",
    "show {s} sorted by price in past sales",
    "open compare {y1} vs {y2}",
    "show me {y1} vs {y2} on the compare page",
]
AR_SHOW = ["اعرض {s} في {y}", "افتح لوحة المزاد على {s}", "اعرض المقارنة بين {y1} و {y2}"]


def chart_seeds(seed: int = 7) -> list[tuple[str, str, dict]]:
    rnd = random.Random(seed)
    out: list[tuple[str, str, dict]] = []

    def fill(tpl: str, lang: str) -> str:
        s_en, s_ar = rnd.choice(SLICES)
        d_en, d_ar = rnd.choice(DIMS)
        y1, y2 = rnd.sample(YEARS, 2)
        a = rnd.randint(70, 85)
        return tpl.format(
            s=s_en if lang == "en" else s_ar,
            d=d_en if lang == "en" else d_ar,
            y=rnd.choice(YEARS),
            y1=y1,
            y2=y2,
            n=rnd.choice([3, 5, 10, 20]),
            a=a,
            b=a + 1,
        )

    for tpls, lang, k in (
        (EN_TREND, "en", 3),
        (AR_TREND, "ar", 3),
        (EN_BREAK, "en", 3),
        (AR_BREAK, "ar", 3),
        (EN_TOP, "en", 2),
        (AR_TOP, "ar", 2),
        (EN_CMP, "en", 3),
        (AR_CMP, "ar", 3),
        (EN_SHOW, "en", 3),
        (AR_SHOW, "ar", 3),
    ):
        for tpl in tpls:
            for _ in range(k):
                out.append((lang, fill(tpl, lang), dict(M)))
    seen, uniq = set(), []
    for lang, text, ui in out:
        if text.lower() not in seen:
            seen.add(text.lower())
            uniq.append((lang, text, ui))
    return uniq


LAST_QUERIES = [
    {"name": "data.trend", "args": {"pattern": "palindrome", "year": 2025, "by": "month", "metric": "aed"}},
    {"name": "data.trend", "args": {"plate_type": "classic", "by": "year", "metric": "aed"}},
    {"name": "data.breakdown", "args": {"by": "kind", "year": 2025, "metric": "aed"}},
    {"name": "data.breakdown", "args": {"by": "pattern", "metric": "n"}},
    {"name": "data.top_sales", "args": {"n": 10, "year": 2024}},
    {"name": "data.compare_summary", "args": {"a": {"year": 2025}, "b": {"year": 2024}, "plate_type": "all"}},
    {"name": "data.trend", "args": {"digits": 4, "year": 2024, "by": "month", "metric": "n"}},
    {"name": "data.breakdown", "args": {"by": "digits", "plate_type": "private", "metric": "avg"}},
    {"name": "data.top_sales", "args": {"n": 5, "pattern": "repdigit"}},
    {"name": "data.compare_summary", "args": {"a": {"year": 2026}, "b": {"year": 2025}, "plate_type": "classic"}},
]
FOLLOW_EN = [
    "and 2024?",
    "what about 2023",
    "now for classics",
    "same for motorcycles",
    "only 4 digit plates",
    "by year instead",
    "count instead of money",
    "show the average",
    "and for palindromes?",
    "just electronic",
    "top 5 instead",
    "by category",
    # the chips the window offers after a chart
    "For all plates",
    "Money instead of count",
    "Show the average instead",
    "And in 2026?",
    "By month instead",
    "Only 4-digit plates",
    "Count instead of money",
]
FOLLOW_AR = [
    "وفي 2024؟",
    "طيب 2023",
    "نفس الشي للكلاسيك",
    "بس الدراجات",
    "حسب السنة",
    "بالعدد مو بالفلوس",
    "حسب الفئة",
    "والطردي العكسي؟",
    "لكل اللوحات",
    "بالمبالغ بدل العدد",
    "اعرض المتوسط بدلاً منه",
    "وفي 2026؟",
    "حسب الشهر",
    "الرباعية فقط",
    "والكلاسيك؟",
    "بالعدد بدل المبالغ",
]

# Today's additions: unsold by pattern / category, top-N with a slice, the desk's Arabic pattern names,
# and the Auction Dashboard by its Arabic name.
FRESH2 = [
    ("en", "show unsold palindromes"),
    ("en", "unsold palindrome plates with 4 digits"),
    ("en", "how many unsold repdigits"),
    ("en", "how many unsold plates are in category 11"),
    ("en", "unsold plates in category 15"),
    ("en", "any unsold round number plates?"),
    ("en", "list unsold classic palindromes"),
    ("en", "show sold plates in category 12"),
    ("en", "past sales of palindromes in category 1"),
    ("en", "top 5 classic plates"),
    ("en", "top 10 palindromes"),
    ("en", "priciest motorcycle plates"),
    ("en", "the priciest plates this year"),
    ("en", "most expensive 3 digit plates in 2024"),
    ("en", "sales split by kind for 4 digit plates"),
    ("en", "which kind brings in the most money"),
    ("en", "what kind earns more"),
    ("en", "how does 2026 compare to 2025 for classics"),
    ("en", "open the auction dashboard on round numbers"),
    ("ar", "اعرض غير المباعة الطردي العكسي"),
    ("ar", "اللوحات الطردية غير المباعة"),
    ("ar", "كم لوحة متماثلة غير مباعة"),
    ("ar", "كم لوحة غير مباعة في الفئة 11"),
    ("ar", "غير المباعة في الفئة 17"),
    ("ar", "اعرض المبيعات السابقة للفئة 12"),
    ("ar", "اغلى 5 لوحات كلاسيك"),
    ("ar", "اعلى 10 مبيعات للطردي العكسي"),
    ("ar", "كيف كانت مبيعات الطردي العكسي في 2025"),
    ("ar", "كيف كانت مبيعات المتماثل في 2024"),
    ("ar", "توزيع الطردي حسب عدد الخانات"),
    ("ar", "متوسط السعر حسب عدد الخانات"),
    ("ar", "متوسط السعر حسب طريقة البيع"),
    ("ar", "وش اكثر نوع يجيب فلوس"),
    ("ar", "اي نمط يبيع اكثر"),
    ("ar", "افتح لوحة المزاد على الطردي العكسي"),
    ("ar", "افتح لوحة المزاد على الدراجات"),
    ("ar", "قارن 2026 مع 2025 للكلاسيك"),
    ("ar", "كيف 2025 مقارنة مع 2024 في الارقام الدائرية"),
]


def followup_seeds() -> list[tuple[str, str, dict]]:
    """Every follow-up after every kind of chart. Paraphrases are cached by text, so the cross is cheap."""
    out = []
    for lq in LAST_QUERIES:
        for t in FOLLOW_EN:
            out.append(("en", t, {"tab": "market", "last_query": lq}))
        for t in FOLLOW_AR:
            out.append(("ar", t, {"tab": "market", "last_query": lq}))
    return out
