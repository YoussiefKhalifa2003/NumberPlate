"""Curated answers about the desk, in English and Arabic.

Plate AI answers "how / what / why" questions from these entries, not from a model's
memory, so an explanation can never invent a rule or a number. Retrieval is a small
weighted keyword match with Arabic folding; it runs in microseconds and needs no GPU.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

_AR_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي"})
_TASHKEEL = re.compile(r"[ً-ٰٟـ]")
_TOKEN = re.compile(r"[a-z0-9ء-ي]+")
_STOP = {
    "the", "a", "an", "is", "are", "was", "do", "does", "did", "how", "what", "why", "when", "where", "which",
    "who", "can", "could", "would", "should", "i", "me", "my", "we", "you", "your", "it", "this", "that", "of",
    "to", "in", "on", "for", "and", "or", "with", "about", "please", "tell", "explain", "show", "work", "works",
    "mean", "means", "there", "here", "be", "get", "use", "used", "any",
    "ما", "ماذا", "كيف", "لماذا", "ليش", "شو", "ايش", "وش", "هل", "من", "في", "على", "عن", "الى", "هذا", "هذه",
    "هو", "هي", "انا", "ممكن", "اشرح", "وضح", "يعني", "كم", "no", "not", "yes", "so", "like", "now", "then",
    # "ما معنى X" asks what X means; "meaning" itself must not pull in "meaningful numbers"
    "معنى", "معني", "المعنى", "المعني", "المقصود", "مقصود", "meaning",
}


def fold(text: str) -> str:
    s = _TASHKEEL.sub("", str(text or "").lower()).translate(_AR_FOLD)
    return s


def tokens(text: str) -> list[str]:
    out = []
    for tok in _TOKEN.findall(fold(text)):
        if tok in _STOP:
            continue
        if len(tok) > 3 and tok.startswith("ال"):
            tok = tok[2:]
        out.append(tok)
    return out


@dataclass(frozen=True)
class Topic:
    id: str
    tab: str | None
    title: dict[str, str]
    answer: dict[str, str]
    keys: tuple[str, ...]  # phrases in either language; a phrase hit is worth more than a word
    follow: tuple[str, ...] = field(default_factory=tuple)


T = Topic
TOPICS: tuple[Topic, ...] = (
    T("page_market", "market",
      {"en": "Auction Dashboard", "ar": "لوحة المزاد"},
      {"en": "Auction Dashboard covers premium auction sales only: 10,799 sales from February 2023 to July 2026. Filter by kind, category, digits, pattern, how it sold, and a price range. Click a month on the chart to open its days and auction nights; click a pattern or a channel to filter the whole page. General lots and ownership counts are not in these charts.",
       "ar": "لوحة المزاد تعرض مبيعات المزاد المميزة فقط: 10,799 عملية بيع من فبراير 2023 إلى يوليو 2026. صفِّ حسب النوع والفئة والخانات والنمط وطريقة البيع ونطاق السعر. اضغط على شهر في الرسم لفتح أيامه وليالي المزاد، واضغط على نمط أو قناة لتصفية الصفحة كلها. لا تدخل اللوحات العادية ولا أرقام التمليك في هذه الرسوم."},
      ("auction dashboard", "dashboard", "analysis", "market", "charts", "kpi", "لوحة المزاد", "تحليل", "السوق", "الرسوم"),
      ("pattern_names", "channel_live", "data_sources")),
    T("page_odesk", "odesk",
      {"en": "Ownership Dashboard", "ar": "لوحة الملكية"},
      {"en": "Ownership Dashboard counts two ADTR files: the titled list (25,399 plates in categories 4 to 10, no dates) and grant records (9,912 from 1 September 2025 to 16 September 2026). It has no prices. The two counts overlap, so never add them together.",
       "ar": "لوحة الملكية تعدّ ملفين من مركز الترخيص: قائمة اللوحات المملّكة (25,399 لوحة في الفئات 4 إلى 10، بلا تواريخ) وسجلات المنح (9,912 من 1 سبتمبر 2025 إلى 16 سبتمبر 2026). لا توجد أسعار فيها، والعددان متداخلان فلا تجمعهما."},
      ("ownership dashboard", "titled", "grants", "grant records", "لوحة الملكية", "المنح", "المملكة", "لوحات التمليك"),
      ("page_books", "own_formula")),
    T("page_books", "books",
      {"en": "Transfers Dashboard", "ar": "لوحة التنازل"},
      {"en": "Transfers Dashboard reads the ADTR transfer file: 27,143 moves from 1 January 2023 to 15 September 2026, one row per move, no prices. Drill from years to months to days, filter by kind, digits, category, and pattern, and open the list of plates that moved more than once. 2026 is a part year, so it is not compared as a full year.",
       "ar": "لوحة التنازل تقرأ ملف التنازلات من مركز الترخيص: 27,143 حركة من 1 يناير 2023 إلى 15 سبتمبر 2026، كل صف حركة واحدة وبلا أسعار. انتقل من السنوات إلى الأشهر ثم الأيام، وصفِّ حسب النوع والخانات والفئة والنمط، وافتح قائمة اللوحات التي انتقلت أكثر من مرة. سنة 2026 جزئية فلا تُقارن كسنة كاملة."},
      ("transfers dashboard", "transfers", "transfer", "moved more than once", "movers", "waiver", "لوحة التنازل", "التنازل", "تنازل", "التنازلات", "انتقلت"),
      ("page_odesk", "data_sources")),
    T("page_book", "book",
      {"en": "Past sales", "ar": "المبيعات السابقة"},
      {"en": "Past sales is the premium sold book. Search is an exact plate number, and you can filter by kind, digits, auction number, year, live or electronic, and pattern, sorted by newest or highest price. Click a row to estimate that plate.",
       "ar": "المبيعات السابقة هي سجل المزاد المميز. البحث برقم لوحة مطابق تماماً، ويمكن التصفية حسب النوع والخانات ورقم المزاد والسنة وحضوري أو إلكتروني والنمط، مع الترتيب بالأحدث أو بالأعلى سعراً. اضغط على صف لتقدير تلك اللوحة."},
      ("past sales", "sold", "sold book", "ledger", "المبيعات السابقة", "المباعة", "سجل المبيعات"),
      ("exact_search", "estimate_how")),
    T("page_available", "available",
      {"en": "Unsold", "ar": "غير المباعة"},
      {"en": "Unsold lists distinctive plates still in the inventory files and never sold at auction: 363,448 plates. The estimated price on each row is the Estimate mid for that plate, not a sale price. Search is an exact plate number.",
       "ar": "غير المباعة تعرض اللوحات المميزة الموجودة في ملفات المخزون ولم تُبع في المزاد: 363,448 لوحة. السعر التقديري في كل صف هو وسط التقدير لتلك اللوحة وليس سعر بيع. البحث برقم لوحة مطابق تماماً."},
      ("unsold", "inventory", "stock", "available plates", "غير المباعة", "غير مباعة", "المخزون"),
      ("estimate_range", "exact_search")),
    T("page_compare", "compare",
      {"en": "Compare", "ar": "المقارنة"},
      {"en": "Compare puts two slices of the sold book side by side. Each side is a year, one auction (with its year), or live against electronic, with the same kind, digits, and pattern filters on both. The cards underneath read from A to B as a change in sales, money, and average sale. A thin slice is called out instead of being drawn.",
       "ar": "المقارنة تضع شريحتين من سجل المبيعات جنباً إلى جنب. كل طرف سنة أو مزاد واحد مع سنته أو حضوري مقابل إلكتروني، مع نفس عوامل النوع والخانات والنمط للطرفين. البطاقات في الأسفل تقرأ من أ إلى ب كتغيّر في عدد المبيعات والمبالغ ومتوسط البيع."},
      ("compare", "comparison", "versus", "vs", "المقارنة", "قارن", "مقارنة"),
      ("page_market",)),
    T("page_pattern", "pattern",
      {"en": "Auction strategy", "ar": "استعداد المزاد"},
      {"en": "Auction strategy builds a lot list from unsold stock in four steps: kind and how many plates (8 to 200), optional patterns, the target in dirhams (50,000 to 500,000,000) and the auction date, then the preview. It follows the historic mix for that month, prices each plate with Estimate, and swaps plates to get near the target. Remove a plate and the next build fills its seat. Export writes an Excel file.",
       "ar": "استعداد المزاد يبني قائمة لوحات من المخزون غير المباع في أربع خطوات: النوع وعدد اللوحات (8 إلى 200)، ثم الأنماط اختيارياً، ثم المبلغ المستهدف بالدرهم (50,000 إلى 500,000,000) وتاريخ المزاد، ثم المعاينة. يتبع مزيج المبيعات التاريخي لذلك الشهر ويسعّر كل لوحة بالتقدير ويبدّل اللوحات للاقتراب من الهدف. احذف لوحة وسيملأ البناء التالي مكانها. التصدير ينشئ ملف Excel."},
      ("auction strategy", "strategy", "lot list", "build list", "auction list", "target sales", "استعداد المزاد", "قائمة المزاد", "خطوات المزاد", "المستهدف"),
      ("estimate_how", "pattern_names")),
    T("page_marketplace", "marketplace",
      {"en": "Marketplace", "ar": "عروض السوق"},
      {"en": "Marketplace shows Abu Dhabi plates listed for sale on public websites, updated as the feed checks them, about every 5 minutes: what is for sale, what is new today, price changes, and plates that have gone. The prices are what sellers ask, not sale prices. Click a plate to estimate it. A marketplace model learns from every priced listing and retrains within minutes when listings change; Estimate joins it with our auction model into your price.",
       "ar": "عروض السوق تعرض لوحات أبوظبي المعروضة للبيع في مواقع عامة، وتتحدث كلما فحصها التحديث، تقريباً كل 5 دقائق: المعروض للبيع والجديد اليوم وتغيّر الأسعار واللوحات التي اختفت. الأسعار هي ما يطلبه البائعون وليست أسعار بيع. اضغط على لوحة لتقديرها. نموذج للسوق يتعلّم من كل إعلان مسعّر ويُعاد تدريبه خلال دقائق عند تغيّر الإعلانات، ويجمعه التقدير مع نموذج المزاد في سعرك."},
      ("marketplace", "market place", "listings for sale", "asking price", "asking prices", "listed for sale", "عروض السوق", "اعلانات البيع", "السعر المطلوب", "معروضة للبيع"),
      ("estimate_fair", "page_value")),
    T("page_value", "value",
      {"en": "Estimate", "ar": "التقدير"},
      {"en": "Estimate prices one plate. Type the number, pick the kind and (for private plates) the category, and optionally a buy-by date. You get your price and your range from three sources: our auction model, the marketplace (what sellers ask, from a model that learns from every listing), and social media (pending until it is connected). Each source counts by how sure it is. Under them: our model's reasons and the comparable sales behind it.",
       "ar": "التقدير يسعّر لوحة واحدة. اكتب الرقم واختر النوع والفئة للوحات الخصوصي، ويمكن إضافة تاريخ شراء. تحصل على سعرك ونطاقك من ثلاثة مصادر: نموذج المزاد لدينا، والسوق (ما يطلبه البائعون، من نموذج يتعلّم من كل إعلان)، ووسائل التواصل (قيد الانتظار حتى ربطها). كل مصدر يُحتسب بقدر ثقته. وتحتها أسباب النموذج والمبيعات المشابهة التي بُني عليها."},
      ("estimate page", "valuation", "price a plate", "صفحة التقدير", "تقدير السعر"),
      ("estimate_how", "estimate_range", "asof")),
    T("page_own", "own",
      {"en": "Ownership workflow", "ar": "سير عمل الملكية"},
      {"en": "Ownership is the mulkiya workflow. The evaluator prices a pattern pack across the titled list, every committee seat votes, and the Director General decides. Once a pack is approved, a company picks its plate, attaches the papers, and ITC reviews them. It is separate from Estimate and from the ownership dashboards.",
       "ar": "الملكية هي سير عمل التمليك. يسعّر المقيّم حزمة نمط عبر قائمة اللوحات المملّكة، ثم يصوّت كل عضو في اللجنة، ثم يقرر المدير العام. بعد اعتماد الحزمة تختار الشركة لوحتها وترفق المستندات ويراجعها المركز. هذا منفصل عن التقدير وعن لوحات الملكية."},
      ("ownership workflow", "mulkiya", "ownership request", "ownership page", "سير عمل الملكية", "طلب التمليك", "طلب الملكية", "صفحة الملكية"),
      ("own_steps", "own_formula", "own_roles")),
    T("estimate_how", "value",
      {"en": "How the estimate is made", "ar": "كيف يُحسب التقدير"},
      {"en": "The estimate comes from quantile LightGBM models trained on the premium sold book and kept current, using the digits and the category: length, runs, palindromes, round zeros, sequences, pairs, and whether the number echoes its category. The model's mid is blended with recent similar sales, and a plate's own past sale pulls it strongly. On 2026 sales the model never trained on, half of its misses were under about AED 19,000. Your price then joins it with the marketplace model, each weighed by how sure it is.",
       "ar": "يأتي التقدير من نماذج LightGBM للكميات مدرّبة على سجل المزاد المميز وتُحدَّث باستمرار، اعتماداً على الأرقام والفئة: الطول والتكرار والتناظر والأصفار والتسلسل والأزواج وتطابق الرقم مع فئته. يُمزج وسط النموذج مع مبيعات مشابهة حديثة، وبيع سابق للوحة نفسها يجذبه بقوة. على مبيعات 2026 التي لم يتدرب عليها النموذج كان نصف أخطائه أقل من نحو 19,000 درهم. ثم يجمعه سعرك مع نموذج السوق، وكلٌّ يُحتسب بقدر ثقته."},
      ("how estimate", "estimate work", "estimate calculated", "calculated", "calculation", "computed", "how is the price", "model", "lightgbm", "machine learning", "accuracy", "accurate", "reliable", "error", "كيف التقدير", "كيف يحسب", "يحسب", "النموذج", "دقة", "دقيق", "الخطأ"),
      ("estimate_range", "premium_vs_ordinary", "trend")),
    T("estimate_range", "value",
      {"en": "Mid, range, and confidence", "ar": "الوسط والنطاق والثقة"},
      {"en": "The mid is the model's middle price. The range runs from a low to a high case (roughly the 10th to the 90th percentile), widened when similar sales are scarce. Confidence is high when there are many close sales or a recent sale of the same plate, and low for 1 and 2 digit plates and motorcycles, where sales are rare. Your range is where the sources point together: tight when they agree, wider when they differ. None of these is a bid or a sale.",
       "ar": "الوسط هو السعر الأوسط للنموذج. النطاق من حالة دنيا إلى عليا (تقريباً من المئين العاشر إلى التسعين) ويتسع حين تقل المبيعات المشابهة. الثقة عالية عند كثرة المبيعات القريبة أو وجود بيع حديث للوحة نفسها، ومنخفضة للوحات ذات الخانة والخانتين والدراجات النارية لندرة مبيعاتها. نطاقك هو حيث تلتقي المصادر: ضيق حين تتفق وأوسع حين تختلف. لا شيء منها مزايدة أو بيع."},
      ("mid", "range", "confidence", "low high", "low and high", "lowest and highest", "far apart", "so wide", "wide range", "percentile", "الوسط", "النطاق", "المدى", "مدى السعر", "الثقة", "الحد الادنى", "اقل سعر واعلى سعر", "الفرق كبير", "اعلى سعر"),
      ("estimate_how",)),
    T("estimate_fair", "value",
      {"en": "Is it a good price?", "ar": "هل السعر مناسب؟"},
      {"en": "Read an asking price against your price's range. Inside it, the price is in line with our auction model and the marketplace together. Above the high end, it is more than close plates fetched; below the low end, less. The comparable sales on the estimate are the real prices behind it. The estimate is not a bid or an offer.",
       "ar": "قارن السعر المطلوب بنطاق سعرك. إن كان داخله فهو متوافق مع نموذج المزاد والسوق معاً. فوق الحد الأعلى يعني أكثر مما بيعت به اللوحات القريبة، وتحت الحد الأدنى أقل. المبيعات المشابهة في التقدير هي الأسعار الفعلية التي بُني عليها. التقدير ليس مزايدة ولا عرضاً."},
      ("good price", "fair price", "good deal", "a deal", "overpriced", "too expensive", "too cheap", "reasonable price", "worth paying", "should i buy", "should i pay",
       "سعر جيد", "سعر زين", "سعر مناسب", "سعر معقول", "صفقة", "مبالغ فيه", "يستاهل السعر", "اشتريها", "اشتري"),
      ("estimate_range", "estimate_how")),
    T("premium_vs_ordinary", "value",
      {"en": "Premium plates and ordinary plates", "ar": "اللوحات المميزة والعادية"},
      {"en": "Plates of 1 to 4 digits, 5-digit plates with a strong pattern (all same digits, round zeros, full sequences, 786, long runs), and 5-digit shapes of three digits or fewer that keep selling at premium auctions are priced as premium from the auction book. Ordinary 5-digit plates sell on the general auction for a few thousand dirhams, so Estimate prices them with a general-lot rule and says so.",
       "ar": "اللوحات من خانة إلى أربع خانات، واللوحات الخماسية ذات النمط القوي (أرقام متماثلة أو أصفار دائرية أو تسلسل كامل أو 786 أو تكرار طويل)، والأشكال الخماسية من ثلاثة أرقام أو أقل التي تتكرر مبيعاتها في المزادات المميزة، تُسعَّر كمميزة من سجل المزاد. أما الخماسية العادية فتُباع في المزاد العام ببضعة آلاف درهم، لذا يسعّرها التقدير بقاعدة اللوحات العامة ويوضح ذلك."},
      ("premium", "ordinary", "general lot", "distinctive", "normal plate", "مميزة", "عادية", "اللوحات العامة"),
      ("estimate_range",)),
    T("own_formula", "own",
      {"en": "How the ownership price is calculated", "ar": "كيف يُحسب سعر التمليك"},
      {"en": "Ownership price = the average auction sale of plates with the same category, pattern, and digit length over the years the evaluator picks, times the percentage the evaluator picks. Both lists are set by the admin (now years 3 or 5 and 25% or 30%). If that category has no sales, the line has no price unless the evaluator turns on Across categories, which uses other categories and then the auction model, labelled as such.",
       "ar": "سعر التمليك = متوسط بيع المزاد للوحات بنفس الفئة والنمط وعدد الخانات خلال السنوات التي يختارها المقيّم، مضروباً في النسبة التي يختارها. القائمتان يحددهما المشرف (حالياً 3 أو 5 سنوات و25% أو 30%). إن لم توجد مبيعات في تلك الفئة يبقى السطر بلا سعر إلا إذا فعّل المقيّم خيار عبر الفئات، فيُستخدم بيع الفئات الأخرى ثم نموذج المزاد مع توضيح ذلك."},
      ("ownership price", "ownership formula", "multiplier", "25%", "percentage", "how is ownership", "سعر التمليك", "سعر الملكية", "معادلة", "النسبة", "المضاعف"),
      ("own_no_price", "own_steps")),
    T("own_steps", "own",
      {"en": "Ownership steps", "ar": "خطوات التمليك"},
      {"en": "1) The evaluator builds a pack: patterns, categories, years, and percentage; the desk prices every matching titled plate. 2) The evaluator submits. 3) Each committee seat votes accept or reject with a remark. 4) The Director General accepts or rejects; an accept records sample ADTR and SMS lines (not sent). 5) A company opens its plate from the approved pack, attaches the papers, and submits. 6) ITC reviews the papers and approves or returns them. Payment is outside this POC.",
       "ar": "1) ينشئ المقيّم حزمة: الأنماط والفئات والسنوات والنسبة، ويسعّر المكتب كل لوحة مملّكة مطابقة. 2) يرسلها المقيّم. 3) يصوّت كل مقعد في اللجنة بالقبول أو الرفض مع ملاحظة. 4) يقرر المدير العام؛ والقبول يسجل نماذج لسجل مركز الترخيص ورسالة SMS (لا تُرسل). 5) تفتح الشركة لوحتها من الحزمة المعتمدة وترفق المستندات وترسل. 6) يراجع المركز المستندات ويعتمدها أو يعيدها. الدفع خارج هذا النموذج."},
      ("ownership steps", "process", "workflow steps", "what happens after", "after the committee", "committee votes", "next step", "خطوات التمليك", "المراحل", "بعد التصويت", "بعد اللجنة"),
      ("own_roles", "own_documents", "own_dg_reject")),
    T("own_roles", "own",
      {"en": "Who does what in ownership", "ar": "من يفعل ماذا في التمليك"},
      {"en": "Company: opens a request for a priced plate and uploads papers. Evaluator: builds and submits pattern packs. Committee seats: vote independently. Director General: final decision. ITC admin: reviews company papers, records sales, manages users and settings. Your role comes from your account; the admin sets it under Manage users.",
       "ar": "الشركة: تفتح طلباً للوحة مسعّرة وترفع المستندات. المقيّم: ينشئ حزم الأنماط ويرسلها. مقاعد اللجنة: تصوّت كل منها مستقلة. المدير العام: القرار النهائي. مشرف المركز: يراجع مستندات الشركات ويسجل المبيعات ويدير المستخدمين والإعدادات. دورك يأتي من حسابك ويحدده المشرف من إدارة المستخدمين."},
      ("roles", "who approves", "who decides", "approves", "approve", "evaluator", "committee", "director general", "admin", "role", "الادوار", "المقيم", "اللجنة", "المدير العام", "المشرف", "دوري", "يوافق", "يعتمد", "مين"),
      ("own_steps", "account_help")),
    T("own_documents", "own",
      {"en": "Papers for an ownership request", "ar": "مستندات طلب التمليك"},
      {"en": "A company attaches the official letter and the trade licence as PDFs (up to 8 MB each), plus any extra documents the admin lists for its company type. An individual does not attach company papers and finishes on TAMM.",
       "ar": "ترفق الشركة الخطاب الرسمي والرخصة التجارية بصيغة PDF (حتى 8 ميغابايت لكل ملف)، إضافة إلى أي مستندات إضافية يحددها المشرف لنوع الشركة. الفرد لا يرفق مستندات شركة ويُكمل عبر تم."},
      ("documents", "papers", "letter", "licence", "license", "pdf", "upload", "attach", "المستندات", "الخطاب", "الرخصة", "رفع", "ارفاق"),
      ("own_steps",)),
    T("own_no_price", "own",
      {"en": "Why a pack has no price", "ar": "لماذا لا يوجد سعر للحزمة"},
      {"en": "The ownership price needs auction sales of the same category and pattern. The sold book has no sales at all in categories 4, 7, 8, and 9, and few in 5, 6, and 10, so many lines come out empty. Turn on Across categories to borrow other categories (and then the auction model), or wait for the older ownership and auction prices the client is sending.",
       "ar": "يحتاج سعر التمليك إلى مبيعات مزاد بنفس الفئة والنمط. لا يحتوي سجل المبيعات على أي بيع في الفئات 4 و7 و8 و9، وقليل في 5 و6 و10، لذا تبقى أسطر كثيرة بلا سعر. فعّل خيار عبر الفئات للاستعانة بفئات أخرى (ثم نموذج المزاد)، أو انتظر بيانات الأسعار القديمة من العميل."},
      ("no price", "empty", "not priced", "why zero", "category 4", "no sales", "لا يوجد سعر", "بلا سعر", "فارغ", "الفئة 4", "blank", "prices blank", "price blank", "missing price", "no ownership price", "فاضي", "فاضيه", "ما فيه سعر", "مافي سعر"),
      ("own_formula",)),
    T("own_individual", "own",
      {"en": "Individuals and TAMM", "ar": "الأفراد ومنصة تم"},
      {"en": "An individual does not use the company form. After the Director General approves the price, an individual finishes on TAMM: open, choose the plate, pay. In this POC those are sample steps recorded on the desk; nothing is sent to TAMM.",
       "ar": "الفرد لا يستخدم نموذج الشركات. بعد اعتماد المدير العام للسعر يُكمل الفرد عبر تم: الفتح ثم اختيار اللوحة ثم الدفع. في هذا النموذج هي خطوات تجريبية تُسجَّل في المكتب ولا يُرسل شيء إلى تم."},
      ("individual", "tamm", "person", "citizen", "الفرد", "تم", "الافراد"),
      ("own_steps",)),
    T("own_dg_reject", "own",
      {"en": "When the Director General rejects", "ar": "عندما يرفض المدير العام"},
      {"en": "In this POC the Director General's decision is final. An accept approves the pack even if committee members declined; a reject closes it, and the evaluator starts a new pack.",
       "ar": "في هذا النموذج قرار المدير العام نهائي. القبول يعتمد الحزمة حتى لو رفضها بعض أعضاء اللجنة، والرفض يغلقها ويبدأ المقيّم حزمة جديدة."},
      ("reject", "rejected", "decline", "dg decision", "chairman", "said no", "says no", "turned down", "try again", "appeal", "resubmit", "رفض", "مرفوض", "قرار المدير", "قال لا", "نعيد", "مرة ثانية"),
      ("own_steps",)),
    T("data_sources", None,
      {"en": "Where the numbers come from", "ar": "من أين تأتي الأرقام"},
      {"en": "Premium auction book: 10,799 sales, 14 February 2023 to 21 July 2026. Unsold inventory: 363,448 plates. ADTR extracts: titled list 25,399 plates, grants 9,912 (September 2025 to September 2026), transfers 27,143 (January 2023 to 15 September 2026). The ADTR files carry no amounts.",
       "ar": "سجل المزاد المميز: 10,799 عملية بيع من 14 فبراير 2023 إلى 21 يوليو 2026. المخزون غير المباع: 363,448 لوحة. ملفات مركز الترخيص: قائمة مملّكة 25,399 لوحة، ومنح 9,912 (سبتمبر 2025 إلى سبتمبر 2026)، وتنازلات 27,143 (يناير 2023 إلى 15 سبتمبر 2026). ملفات المركز بلا مبالغ."},
      ("data", "source", "sources", "where", "files", "dates", "how many sales", "up to date", "البيانات", "المصدر", "الملفات", "اخر تحديث"),
      ("estimate_how",)),
    T("exact_search", "book",
      {"en": "Searching for a plate", "ar": "البحث عن لوحة"},
      {"en": "Search is an exact plate number: 333 finds plate 333, not plates that contain 333. Add the kind, digits, or category to narrow it further.",
       "ar": "البحث برقم لوحة مطابق: 333 يجد اللوحة 333 وليس اللوحات التي تحتوي 333. أضف النوع أو الخانات أو الفئة لتضييق النتائج."},
      ("search", "find plate", "contains", "exact", "partial", "بحث", "ابحث", "يحتوي", "مطابق"),
      ("page_book", "page_available")),
    T("pattern_names", None,
      {"en": "Pattern names", "ar": "أسماء الأنماط"},
      {"en": "Palindrome reads the same both ways (1221). All same digits (777). Round has three or more trailing zeros (5000). Sequence rises or falls by one (1234). Paired is XXYY (1122); alternating is XYXY (1212). Year is a 4-digit 1950 to 2030 (a year wins over a palindrome: 2002 is a year). Run is three or more of the same digit in a row. Meaningful numbers come from the client's list (786, 1971, 8888).",
       "ar": "الطردي العكسي يُقرأ بالاتجاهين (1221). المتماثل كل خاناته واحدة (777). الدائري ينتهي بثلاثة أصفار أو أكثر (5000). التسلسل يصعد أو ينزل بواحد (1234). الأزواج XXYY مثل 1122، والتبادل XYXY مثل 1212. السنة رقم رباعي من 1950 إلى 2030 (السنة تسبق الطردي: 2002 سنة). التكرار ثلاث خانات متماثلة متتالية أو أكثر. الأرقام ذات المعنى من قائمة العميل (786 و1971 و8888)."},
      ("pattern", "patterns", "palindrome", "repdigit", "round", "sequence", "paired", "alternating", "xxyy", "xyxy", "run", "year plate", "النمط", "الانماط", "طردي", "متماثل", "دائري", "تسلسل", "ازواج", "تبادل", "تكرار"),
      ("meaningful_numbers",)),
    T("meaningful_numbers", "market",
      {"en": "Meaningful numbers", "ar": "الأرقام ذات المعنى"},
      {"en": "Meaningful numbers are the client's combination list: numbers with a known meaning, such as 786 (Bismillah), 1971 (UAE founding year), 212 (National Day), 8888 (great prosperity), 143 (I love you). Auction Dashboard shows each with its highest auction sale, and Auction strategy can favour them.",
       "ar": "الأرقام ذات المعنى هي قائمة التركيبات من العميل: أرقام لها معنى معروف مثل 786 (البسملة) و1971 (سنة التأسيس) و212 (اليوم الوطني) و8888 (رخاء عظيم) و143 (أحبك). تعرض لوحة المزاد كلاً منها مع أعلى بيع له، ويمكن لاستعداد المزاد تفضيلها."},
      ("meaningful", "combination", "combinations", "786", "lucky", "ذات معنى", "تركيبات", "المعنى"),
      ("pattern_names",)),
    T("trend", "value",
      {"en": "Trend", "ar": "الاتجاه"},
      {"en": "Trend compares the average sale of similar plates (same kind, length, and pattern) over the last 12 months with the 12 months before. It needs at least 8 sales on each side; with fewer, the desk says there are not enough sales instead of drawing a path.",
       "ar": "الاتجاه يقارن متوسط بيع اللوحات المشابهة (نفس النوع والطول والنمط) في آخر 12 شهراً بالأشهر الاثني عشر التي قبلها. يحتاج 8 مبيعات على الأقل في كل جانب، وإلا يقول المكتب إن المبيعات غير كافية بدلاً من رسم مسار."},
      ("trend", "rising", "falling", "direction", "growth", "الاتجاه", "صاعد", "هابط", "النمو"),
      ("asof",)),
    T("asof", "value",
      {"en": "Buy-by date", "ar": "تاريخ الشراء"},
      {"en": "A buy-by date carries today's estimate forward with the 12-month trend of similar plates, capped between 70% and 135%. The season of that month is shown for context but not multiplied in. With too few sales the estimate stays flat.",
       "ar": "تاريخ الشراء ينقل تقدير اليوم إلى الأمام باتجاه الاثني عشر شهراً للوحات المشابهة، بحد بين 70% و135%. يظهر موسم ذلك الشهر للسياق دون أن يُضرب في السعر. ومع قلة المبيعات يبقى التقدير ثابتاً."},
      ("buy by", "buy-by", "future date", "as of", "next year", "تاريخ الشراء", "تاريخ مستقبلي", "بعد سنة"),
      ("trend",)),
    T("channel_live", "market",
      {"en": "Live and electronic auctions", "ar": "المزاد الحضوري والإلكتروني"},
      {"en": "Live means sold in the auction room; electronic means sold online. Almost every sale on file is electronic (10,742 of 10,799); the 57 live sales come from one auction.",
       "ar": "الحضوري يعني البيع في قاعة المزاد، والإلكتروني يعني البيع عبر الإنترنت. معظم المبيعات في الملف إلكترونية (10,742 من 10,799)، والمبيعات الحضورية الـ57 من مزاد واحد."},
      ("live", "electronic", "online", "channel", "sold via", "حضوري", "الكتروني", "طريقة البيع"),
      ("page_market",)),
    T("categories", None,
      {"en": "Plate categories", "ar": "فئات اللوحات"},
      {"en": "Private plates carry a category number (1 to 23, and 50 for the Golden Jubilee series). Lower categories are older and usually worth more; a number that repeats its category (13 on category 13) gets a lift. Classic plates are red and motorcycles have their own kind. The ownership service covers categories 4 to 10.",
       "ar": "تحمل اللوحات الخصوصي رقم فئة (1 إلى 23، و50 لسلسلة اليوبيل الذهبي). الفئات الأقل أقدم وغالباً أغلى، والرقم الذي يكرر فئته (13 على الفئة 13) يرتفع سعره. اللوحات الكلاسيكية حمراء وللدراجات النارية نوعها الخاص. خدمة التمليك تشمل الفئات 4 إلى 10."},
      ("category", "categories", "series", "golden jubilee", "classic", "motorcycle", "الفئة", "الفئات", "اليوبيل", "كلاسيك", "دراجة"),
      ("premium_vs_ordinary",)),
    T("ai_help", None,
      {"en": "What Plate AI can do", "ar": "ماذا يستطيع Plate AI"},
      {"en": "I can open any page, filter Auction Dashboard, Past sales, and Unsold, value a plate, compare years or auctions, fill and build Auction strategy, save your preferences, and explain how the desk works. Every number I show comes from the desk itself. I cannot vote, submit, or approve an ownership request, and I never invent a price.",
       "ar": "أستطيع فتح أي صفحة، وتصفية لوحة المزاد والمبيعات السابقة وغير المباعة، وتقدير لوحة، ومقارنة السنوات أو المزادات، وتعبئة استعداد المزاد وبناء القائمة، وحفظ تفضيلاتك، وشرح طريقة عمل المكتب. كل رقم أعرضه يأتي من المكتب نفسه. لا أستطيع التصويت أو الإرسال أو اعتماد طلب تمليك، ولا أخترع سعراً."},
      ("what can you do", "help", "capabilities", "who are you", "what are you", "plate ai", "can you vote", "vote for me", "submit for me", "approve for me", "approve request", "approve it", "approve the request", "vote yes", "اعتمد الطلب", "وافق على الطلب", "بماذا تساعد", "ماذا تستطيع", "مساعدة", "من انت", "وش تقدر", "تصوت عني", "what can u do", "what do you do", "what can this do"),
      ("shortcuts",)),
    T("shortcuts", None,
      {"en": "Shortcuts", "ar": "الاختصارات"},
      {"en": "Press Ctrl+K (or Cmd+K on a Mac) anywhere to open Plate AI and type. Esc closes it. As you type, the line under the box shows what will happen before you press Enter. Click any suggestion to send it.",
       "ar": "اضغط Ctrl+K (أو Cmd+K على ماك) في أي مكان لفتح Plate AI والكتابة. Esc يغلقه. أثناء الكتابة يوضح السطر تحت المربع ما سيحدث قبل الضغط على Enter. اضغط أي اقتراح لإرساله."},
      ("shortcut", "keyboard", "ctrl k", "hotkey", "اختصار", "لوحة المفاتيح"),
      ("ai_help",)),
    T("account_help", None,
      {"en": "Your account", "ar": "حسابك"},
      {"en": "Change your password from the account menu at the bottom of the sidebar. If you forget it, use Forgot password on the sign-in page to get a 6-digit code by email. New accounts start as Company; an administrator gives staff roles under Manage users.",
       "ar": "غيّر كلمة المرور من قائمة الحساب أسفل الشريط الجانبي. إن نسيتها استخدم نسيت كلمة المرور في صفحة الدخول لتصلك رمز من 6 أرقام بالبريد. الحسابات الجديدة تبدأ بدور شركة، ويمنح المشرف أدوار الموظفين من إدارة المستخدمين."},
      ("password", "account", "sign in", "login", "forgot", "my role", "كلمة المرور", "الحساب", "تسجيل الدخول", "نسيت"),
      ("own_roles",)),
)

BY_ID = {t.id: t for t in TOPICS}


def _doc_tokens(t: Topic) -> list[str]:
    parts = list(t.keys) + list(t.title.values())
    return tokens(" ".join(parts))


_DOCS = {t.id: _doc_tokens(t) for t in TOPICS}
_DF: dict[str, int] = {}
for _toks in _DOCS.values():
    for _tok in set(_toks):
        _DF[_tok] = _DF.get(_tok, 0) + 1
_N = len(TOPICS)


def _idf(tok: str) -> float:
    return math.log(1 + (_N - _DF.get(tok, 0) + 0.5) / (_DF.get(tok, 0) + 0.5))


def search(text: str, *, tab: str | None = None, limit: int = 3) -> list[tuple[float, Topic]]:
    """Best topics for a question, strongest first. Phrase hits outweigh single words."""
    f = " " + fold(text) + " "
    q = set(tokens(text))
    scored: list[tuple[float, Topic]] = []
    for t in TOPICS:
        score = 0.0
        for key in t.keys:
            k = fold(key)
            if f" {k} " in f or (len(k) > 4 and k in f):
                score += 1.6 + 0.5 * k.count(" ")
        doc = set(_DOCS[t.id])
        score += sum(_idf(tok) * 0.55 for tok in q & doc)
        if tab and t.tab == tab and score > 0:
            score += 0.35
        if score > 0:
            scored.append((round(score, 3), t))
    scored.sort(key=lambda x: -x[0])
    return scored[:limit]


_THIS_PAGE = re.compile(
    r"\b(this|current) (page|screen|tab|view)\b|where am i|what am i looking at|"
    r"(هذه|هاي|هذي) ?(الصفحه|الشاشه)|وين انا|ايش هذه الصفحه|ما هذه الصفحه"
)


def page_topic(tab: str | None) -> Topic | None:
    return BY_ID.get(f"page_{tab}") if tab else None


def best(text: str, *, tab: str | None = None, floor: float = 1.6) -> Topic | None:
    if _THIS_PAGE.search(fold(text)) and page_topic(tab):
        return page_topic(tab)
    hits = search(text, tab=tab, limit=1)
    if hits and hits[0][0] >= floor:
        return hits[0][1]
    return None


def card(topic: Topic, lang: str) -> dict:
    lg = "ar" if lang == "ar" else "en"
    return {
        "type": "help",
        "topic": topic.id,
        "title": topic.title[lg],
        "body": topic.answer[lg],
        "tab": topic.tab,
        "follow": [{"id": f, "title": BY_ID[f].title[lg]} for f in topic.follow if f in BY_ID],
    }
