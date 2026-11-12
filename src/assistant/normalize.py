"""Deterministic EN/AR extraction. Same actions either language. No LLM."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from src.assistant.schema import MAX_LOTS, MIN_LOTS, SOLD_PATTERNS

EASTERN = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
# Letters/digits only. Arabic punctuation (؟،) must not count as a word character,
# or "في أكتوبر؟" fails to see the month.
_WB = r"a-z0-9\u0621-\u063a\u0641-\u064a"

KIND_WORDS: dict[str, str] = {
    "private": "private",
    "privet": "private",
    "privat": "private",
    "pirvate": "private",
    "prviate": "private",
    "خصوصي": "private",
    "خصوصيه": "private",
    "خاصة": "private",
    "خاص": "private",
    "خصوصى": "private",
    "classic": "classic",
    "clasic": "classic",
    "classik": "classic",
    "كلاسيك": "classic",
    "كلاسك": "classic",
    "كلاسيكية": "classic",
    "motorcycle": "motorcycle",
    "motorcycles": "motorcycle",
    "motorcyle": "motorcycle",
    "motorcicle": "motorcycle",
    "motorbike": "motorcycle",
    "motor bike": "motorcycle",
    "bike": "motorcycle",
    "moto": "motorcycle",
    "دراجة": "motorcycle",
    "دراجات": "motorcycle",
    "موتوسايكل": "motorcycle",
    "دراجه": "motorcycle",
    "نارية": "motorcycle",
    "موتوسيكل": "motorcycle",
    "دباب": "motorcycle",
    "دبابات": "motorcycle",
    "سيكل": "motorcycle",
    "بايك": "motorcycle",
    "white plates": "private",
    "white plate": "private",
    "لوحات بيضاء": "private",
    "لوحة بيضاء": "private",
    "red plates": "classic",
    "red plate": "classic",
    "لوحات حمراء": "classic",
    "لوحة حمراء": "classic",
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
    "auction off",
    "put up for auction",
    "put them up for auction",
    "sell some plates",
    "auction list",
    "build an auction",
    "plan an auction",
    "prepare an auction",
    "set up an auction",
    "line up an auction",
    "lot list",
    "قائمة مزاد",
    "قائمه مزاد",
    "قائمة المزاد",
    "قائمه المزاد",
    "اجهز مزاد",
    "جهز مزاد",
    "نجهز مزاد",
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
    "auction strategy",
    "خطوات المزاد",
    "استعداد المزاد",
    "استراتيجية المزاد",
    "استراتيجيه المزاد",
    "i want to sell",
    "i wanna sell",
    "want to sell",
    "lets sell",
    "let's sell",
    "sell plates",
    "start selling",
    "ابي ابيع",
    "ابغى ابيع",
    "ابي أبيع",
    "نبي نبيع",
    "خلنا نبيع",
    "خليني ابيع",
    "خلينا نبيع",
    "ارغب في بيع",
    "اود بيع",
    "اريد ان ابيع",
    "اريد بيع",
    "بيع لوحات",
    "لوحات للبيع",
)

PATTERN_WORDS: dict[str, str] = {
    "palindrome": "palindrome",
    # The desk's own Arabic labels: طردي عكسي (palindrome), متماثل (repdigit), أرقام السنوات (year).
    "طردي عكسي": "palindrome",
    "الطردي العكسي": "palindrome",
    "عكسي طردي": "palindrome",
    "طردي": "palindrome",
    "الطردي": "palindrome",
    "طرديه": "palindrome",
    "طردية": "palindrome",
    "الطرديه": "palindrome",
    "الطردية": "palindrome",
    "متماثل": "repdigit",
    "المتماثل": "repdigit",
    "متماثله": "repdigit",
    "متماثلة": "repdigit",
    "المتماثله": "repdigit",
    "المتماثلة": "repdigit",
    "ارقام متماثله": "repdigit",
    "أرقام متماثلة": "repdigit",
    "الارقام المتماثله": "repdigit",
    "الأرقام المتماثلة": "repdigit",
    "ارقام السنوات": "year",
    "أرقام السنوات": "year",
    "ارقام سنوات": "year",
    "palindromes": "palindrome",
    "palindrom": "palindrome",
    "palindromic": "palindrome",
    "palendrome": "palindrome",
    "mirror": "palindrome",
    "reads the same backwards": "palindrome",
    "متناظر": "palindrome",
    "مرايه": "palindrome",
    "مرآة": "palindrome",
    "متناظرة": "palindrome",
    "يقرأ من الجهتين": "palindrome",
    "يقرا من الجهتين": "palindrome",
    "يقرى من الجهتين": "palindrome",
    "xyx": "palindrome",
    "xyyx": "palindrome",
    "xyzyx": "palindrome",
    "xyxyx": "palindrome",
    "repdigit": "repdigit",
    "repdigits": "repdigit",
    "rep digit": "repdigit",
    "rep-digit": "repdigit",
    "repeated digits": "repdigit",
    "same digits": "repdigit",
    "same number": "repdigit",
    "all same": "repdigit",
    "all the same": "repdigit",
    "repeating": "repdigit",
    "repeats": "repdigit",
    "نفس الأرقام": "repdigit",
    "نفس الارقام": "repdigit",
    "أرقام مكررة": "repdigit",
    "ارقام مكررة": "repdigit",
    "كلها نفس": "repdigit",
    "كل الأرقام واحدة": "repdigit",
    "كل الارقام واحدة": "repdigit",
    "xxx": "repdigit",
    "xxxx": "repdigit",
    "xxxxx": "repdigit",
    "round": "round",
    "zeros": "round",
    "trailing zeros": "round",
    "أصفار": "round",
    "اصفار": "round",
    "رقم مستدير": "round",
    "دائري": "round",
    "الدائري": "round",
    "دائريه": "round",
    "الدائريه": "round",
    "ارقام دائريه": "round",
    "ارقام مستديره": "round",
    "x000": "round",
    "x0000": "round",
    "xx00": "round",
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
    "1212": "alternating",
    "1221": "palindrome",
    "أزواج": "paired",
    "ازواج": "paired",
    "ازواج رباعيه": "paired",
    "أزواج رباعية": "paired",
    "aabb": "paired",
    "abab": "alternating",
    "abba": "palindrome",
    "xxyy": "paired",
    "xyxy": "alternating",
    "alternating": "alternating",
    "alternate": "alternating",
    "تبادل": "alternating",
    "looks like a year": "year",
    "like a year": "year",
    "year plate": "year",
    "year plates": "year",
    "year pattern": "year",
    "years pattern": "year",
    "يشبه سنة": "year",
    "يشبه سنه": "year",
    "شبه سنة": "year",
    "نمط سنة": "year",
    "نمط السنه": "year",
    "لوحة سنة": "year",
    "لوحات السنة": "year",
    "run": "run",
    "runs": "run",
    "تكرار": "run",
    "متتال": "run",
    "111x": "run",
    "xxxy": "run",
    "xxxxy": "run",
    "combination": "combination",
    "combinations": "combination",
    "combo": "combination",
    "combos": "combination",
    "تركيبة": "combination",
    "تركيبات": "combination",
    "تركيبه": "combination",
    "meaningful": "combination",
    "meaningful numbers": "combination",
    "أرقام ذات معنى": "combination",
    "ارقام ذات معنى": "combination",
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
    "skip patterns",
    "skip the patterns",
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
    "rebuild",
    "rebuild it",
    "rebuild the list",
    "regenerate the list",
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
    "ابني القائمة",
    "ابن القائمة",
    "جدد القائمة",
    "اعد بناء القائمة",
    "أعد بناء القائمة",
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
    "i want to change it",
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
    "غير النوع",
    "غير العدد",
    "غير التاريخ",
    "غير المستهدف",
    "غير الانماط",
    "غير الأنماط",
    "عدل النوع",
    "عدل التاريخ",
    "عدل المستهدف",
    "i meant",
    "i mean classic",
    "i mean private",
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
    # Levantine / Iraqi month names, folded (no hamza, ه for ة).
    "كانون الثاني": 1,
    "شباط": 2,
    "اذار": 3,
    "نيسان": 4,
    "ايار": 5,
    "حزيران": 6,
    "تموز": 7,
    "اب": 8,
    "ايلول": 9,
    "تشرين الاول": 10,
    "تشرين الثاني": 11,
    "كانون الاول": 12,
}

# Number words, EN + AR, for lots / digits / categories / splits. Never applied to plate numbers.
_NUM_WORDS: dict[str, int] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80,
    "واحد": 1, "واحده": 1, "اثنين": 2, "اثنان": 2, "ثنتين": 2, "ثلاث": 3, "ثلاثه": 3, "اربع": 4, "اربعه": 4,
    "خمس": 5, "خمسه": 5, "ست": 6, "سته": 6, "سبع": 7, "سبعه": 7, "ثمان": 8, "ثماني": 8, "ثمانيه": 8,
    "تسع": 9, "تسعه": 9, "عشر": 10, "عشره": 10, "عشرين": 20, "ثلاثين": 30, "اربعين": 40, "خمسين": 50,
    "ستين": 60, "سبعين": 70, "ثمانين": 80,
}

# "then", "after that", "بعدين", "ثم": one message, several steps.
_TURN_SPLIT = re.compile(
    r"\s*(?:,\s*)?(?:\band then\b|\bthen\b|\bafter that\b|\bafterwards\b|;|"
    r"(?<![" + _WB + r"])(?:بعدين|وبعدين|ثم|وبعدها|بعدها|وبعد ذلك)(?![" + _WB + r"]))\s*"
)

TAB_WORDS = {
    "marketplace": "marketplace",
    "market place": "marketplace",
    "the marketplace": "marketplace",
    "listings for sale": "marketplace",
    "عروض السوق": "marketplace",
    "اعلانات البيع": "marketplace",
    "اعلانات السوق": "marketplace",
    "market": "market",
    "analysis": "market",
    "auction dashboard": "market",
    "السوق": "market",
    "ماركت": "market",
    "الماركت": "market",
    "التحليل": "market",
    "تحليل": "market",
    "لوحة المزاد": "market",
    "افتح السوق": "market",
    "روح السوق": "market",
    "ودني السوق": "market",
    "افتح التحليل": "market",
    "روح التحليل": "market",
    "ودني التحليل": "market",
    "estimate": "value",
    "valuat": "value",
    "تقدير": "value",
    "التقدير": "value",
    "التسعير": "value",
    "قدر": "value",
    "قدّر": "value",
    "auction strategy": "pattern",
    "strategy": "pattern",
    "استراتيجية": "pattern",
    "استراتيجيه": "pattern",
    "خطوات المزاد": "pattern",
    "استعداد المزاد": "pattern",
    "خطوات": "pattern",
    "unsold": "available",
    "nobody bought": "available",
    "didnt sell": "available",
    "didn't sell": "available",
    "did not sell": "available",
    "didnt get sold": "available",
    "never got sold": "available",
    "no one bought": "available",
    "nobody has bought": "available",
    "never sold": "available",
    "not sold yet": "available",
    "haven't sold": "available",
    "havent sold": "available",
    "محد اشتراها": "available",
    "محد اشتراه": "available",
    "ما احد اشتراها": "available",
    "ما انباعت": "available",
    "اللي ما انباعت": "available",
    "ما تباعت": "available",
    "غير مباعة": "available",
    "غير مباعه": "available",
    "غير المباعة": "available",
    "غير المباعه": "available",
    "value tab": "value",
    "pricing": "value",
    "تقدير السعر": "value",
    "للسوق": "market",
    "auction wizard": "pattern",
    "the wizard": "pattern",
    "past sales": "book",
    "sold": "book",
    "البيوع": "book",
    "المبيعات السابقة": "book",
    "compare": "compare",
    "comparison": "compare",
    "مقارنة": "compare",
    "مقارنه": "compare",
    "المقارنة": "compare",
    "المقارنه": "compare",
    "قارن": "compare",
    "ownership books": "books",
    "ownership book": "books",
    "ownership data": "books",
    "ownership records": "books",
    "transfers dashboard": "books",
    "transfers": "books",
    "التنازلات": "books",
    "transfer dashboard": "books",
    "moved more than once": "books",
    "اللوحات التي انتقلت اكثر من مره": "books",
    "انتقلت اكثر من مره": "books",
    "سجلات الملكية": "books",
    "سجلات الملكيه": "books",
    "معاملات الملكية": "books",
    "معاملات الملكيه": "books",
    "بيانات الملكية": "books",
    "لوحة التنازل": "books",
    "ownership dashboard": "odesk",
    "grants and titled": "odesk",
    "titled stock": "odesk",
    "لوحة الملكية": "odesk",
    "التمليك والمخزون المملوك": "odesk",
    "التمليك والمخزون": "odesk",
    "ownership": "own",
    "mulkiya": "own",
    "mulkia": "own",
    "plate ownership": "own",
    "owning": "own",
    "own the plate": "own",
    "ملكية": "own",
    "الملكية": "own",
    "تملك": "own",
    "تملك اللوحة": "own",
}

# Compare: two sides named in one breath.
COMPARE_CUES = (
    "compare",
    "comparison",
    "versus",
    " vs ",
    " vs. ",
    "against",
    "side by side",
    "قارن",
    "مقارنة",
    "مقارنه",
    "مقابل",
    " ضد ",
    "فرق بين",
    "الفرق بين",
    "وش الفرق",
    "شو الفرق",
    "جنب بعض",
    "side by side",
    "next to",
    " beside ",
    "better than",
    "worse than",
    "better or worse",
    "احسن من",
    "افضل من",
    "اسوا من",
    " جنب ",
)

PREFS_CLEAR_PHRASES = (
    "forget my preferences",
    "forget my preference",
    "forget my prefs",
    "clear my preferences",
    "clear my preference",
    "clear my prefs",
    "delete my preferences",
    "delete my preference",
    "remove my preferences",
    "reset my preferences",
    "reset my preference",
    "forget what i like",
    "forget my settings",
    "امسح تفضيلاتي",
    "احذف تفضيلاتي",
    "انسى تفضيلاتي",
    "انس تفضيلاتي",
    "الغ تفضيلاتي",
    "صفر تفضيلاتي",
)

PREFS_SAVE_PHRASES = (
    "save my preferences",
    "save my preference",
    "save my prefs",
    "save my defaults",
    "save as my preference",
    "save this as my preference",
    "save these as my preferences",
    "save this as my default",
    "make this my default",
    "make these my defaults",
    "set my preferences",
    "set my defaults",
    "update my preferences",
    "remember my",
    "remember this",
    "remember that",
    "remember i",
    "i usually",
    "i normally",
    "i always",
    "my usual is",
    "احفظ تفضيلاتي",
    "احفظ هذا كتفضيل",
    "احفظ هذي",
    "احفظ هذه",
    "خزن تفضيلاتي",
    "تذكر اني",
    "تذكر ان",
    "تذكّر اني",
    "تذكّر ان",
    "تذكر تفضيل",
    "خلها الافتراضي",
    "خليها الافتراضي",
    "عادة ابي",
    "عادة اريد",
    "عادة اشتري",
    "دايما ابي",
    "دائما اريد",
)

PREFS_SHOW_PHRASES = (
    "what are my preferences",
    "what's my preference",
    "what are my prefs",
    "show my preferences",
    "show me my preferences",
    "list my preferences",
    "my saved preferences",
    "what did you save",
    "what have you saved",
    "what do you remember",
    "what do you have saved",
    "ما تفضيلاتي",
    "ما هي تفضيلاتي",
    "شو تفضيلاتي",
    "وش تفضيلاتي",
    "اعرض تفضيلاتي",
    "ورني تفضيلاتي",
    "وريني تفضيلاتي",
    "تفضيلاتي المحفوظه",
    "تفضيلاتي المحفوظة",
    "ماذا حفظت",
    "شو حفظت",
    "وش حفظت",
    "شو تتذكر",
    "ماذا تتذكر",
)

PREFS_APPLY_PHRASES = (
    "use my preferences",
    "use my preference",
    "use my prefs",
    "apply my preferences",
    "apply my preference",
    "apply my prefs",
    "apply my defaults",
    "use my defaults",
    "use my usual",
    "my usual settings",
    "my usual filters",
    "my preferences",
    "my prefs",
    "what i like",
    "استخدم تفضيلاتي",
    "طبق تفضيلاتي",
    "طبّق تفضيلاتي",
    "حط تفضيلاتي",
    "خلي تفضيلاتي",
    "تفضيلاتي",
    "اعداداتي المعتاده",
    "اعداداتي المعتادة",
)


def ascii_digits(text: str) -> str:
    return (text or "").translate(EASTERN)


def _fold(text: str) -> str:
    s = ascii_digits(text or "")
    s = re.sub(r"[\u064b-\u065f\u0670]", "", s)
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    s = s.replace("\u0640", "")
    return s.lower().strip()


_WORD_RE = re.compile(
    r"(?<![" + _WB + r"])(و?)("
    + "|".join(sorted(map(re.escape, _NUM_WORDS), key=len, reverse=True))
    + r")(?![" + _WB + r"])"
)


def words_to_digits(fold: str) -> str:
    """'twenty five plates' -> '25 plates', 'خمس وعشرين لوحه' -> '25 لوحه'. Whole words only."""
    if not fold:
        return fold

    def _sub(m: re.Match) -> str:
        return (m.group(1) or "") + str(_NUM_WORDS[m.group(2)])

    out = _WORD_RE.sub(_sub, fold)
    # tens + units: "20 5" (EN order) or "5 و20" (AR order) -> 25
    out = re.sub(r"(?<!\d)([2-8]0)[\s-]+([1-9])(?!\d)", lambda m: str(int(m.group(1)) + int(m.group(2))), out)
    out = re.sub(r"(?<!\d)([1-9])\s*و\s*([2-8]0)(?!\d)", lambda m: str(int(m.group(1)) + int(m.group(2))), out)
    return out


def split_turns(text: str) -> list[str]:
    """One message with several steps: 'private 4 digit in market then compare 2025 vs 2024'."""
    raw = ascii_digits(text or "").strip()
    if not raw:
        return [raw]
    parts = [p.strip(" ,.;") for p in _TURN_SPLIT.split(raw)]
    parts = [p for p in parts if len(p) >= 3]
    return parts if len(parts) > 1 else [raw]


_REL_MONTH = (
    ("this month", 0),
    ("current month", 0),
    ("هذا الشهر", 0),
    ("هذي الشهر", 0),
    ("هالشهر", 0),
    ("الشهر الحالي", 0),
    ("الشهر هذا", 0),
    ("last month", -1),
    ("previous month", -1),
    ("الشهر الماضي", -1),
    ("الشهر الفايت", -1),
    ("الشهر اللي راح", -1),
    ("الشهر السابق", -1),
    ("next month", 1),
    ("coming month", 1),
    ("الشهر القادم", 1),
    ("الشهر الجاي", 1),
    ("الشهر المقبل", 1),
)


def parse_relative_month(text: str) -> tuple[int, int] | None:
    """(year, month) for 'this month', 'last month', 'next month' and the Arabic forms."""
    fold = _fold(text)
    today = date.today()
    for phrase, off in _REL_MONTH:
        if _fold(phrase) in fold:
            y, m = today.year, today.month + off
            if m < 1:
                y, m = y - 1, 12
            elif m > 12:
                y, m = y + 1, 1
            return y, m
    m = re.search(r"(?:in|after|بعد)\s+(\d{1,2})\s*(?:months?|شهر|شهور|اشهر)", words_to_digits(fold))
    if m:
        n = int(m.group(1))
        if 1 <= n <= 36:
            y, mo = today.year, today.month + n
            while mo > 12:
                y, mo = y + 1, mo - 12
            return y, mo
    return None


_DIGIT_STEP_UP = (
    "one more digit",
    "more digits",
    "add a digit",
    "another digit",
    "longer numbers",
    "زيد خانه",
    "زد خانه",
    "خانه زياده",
    "خانه اكثر",
    "زيد الخانات",
    "ارقام اطول",
)
_DIGIT_STEP_DOWN = (
    "one less digit",
    "one fewer digit",
    "fewer digits",
    "less digits",
    "drop a digit",
    "remove a digit",
    "shorter numbers",
    "نقص خانه",
    "خفف خانه",
    "قلل الخانات",
    "خانه اقل",
    "ارقام اقصر",
)


def parse_digit_step(text: str) -> int | None:
    """+1 / -1 for 'one more digit', 'fewer digits', 'زيد خانة', 'خانة أقل'."""
    fold = _fold(text)
    if any(_fold(p) in fold for p in _DIGIT_STEP_UP):
        return 1
    if any(_fold(p) in fold for p in _DIGIT_STEP_DOWN):
        return -1
    return None


def parse_amount(text: str) -> int | None:
    s = ascii_digits(text or "")
    s = s.replace(",", "").replace("،", "").replace("\u00a0", " ")
    fold = words_to_digits(_fold(s))  # "عشرة مليون", "three million"
    # "مليون ونص" / "2 مليون ونص" / "a million and a half": a whole number of millions and a half, never half a million
    m_half = re.search(
        r"(?:(\d+(?:\.\d+)?)\s*)?(?:a\s+|one\s+)?(?:million|مليون|ملايين)\s*(?:و\s*(?:نص|نصف)|and a half)(?![a-z\u0621-\u064a])",
        fold,
    )
    if m_half:
        return int(round((float(m_half.group(1)) if m_half.group(1) else 1.0) * 1_000_000 + 500_000))
    m_and_half = re.search(r"\b(\d+|one|a)\s+and a half million\b", fold)
    if m_and_half:
        whole = m_and_half.group(1)
        return int((int(whole) if whole.isdigit() else 1) * 1_000_000 + 500_000)
    if any(p in fold for p in ("نصف مليون", "نص مليون", "half a million", "half million")):
        return 500_000
    if any(p in fold for p in ("مليونين", "مليونان")):
        return 2_000_000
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
        r"(\d+(?:\.\d+)?)\s*(billion|b\b|مليار|million|m\b|مليون|ملايين|thousand|k\b|الاف|الاف|الف|ألف)?",
        fold,
        re.I,
    ):
        n = float(m.group(1))
        unit = (m.group(2) or "").lower()
        mul = 1
        if unit in ("billion", "b", "مليار"):
            mul = 1_000_000_000
        elif unit in ("million", "m", "مليون", "ملايين"):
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
    # "is a million fair?", "هل مليون سعر معقول؟": one million, said without a number (not "how many millions")
    if best is None and re.search(r"(?:^|\s)(?:a\s+|one\s+)?(?:million|مليون)(?![a-zء-ي])", fold) and not re.search(
        r"(?:how many|كم)\s+(?:million|مليون)", fold
    ):
        best = 1_000_000
    return best


# "over 1 million", "under 50,000", "between 300k and 1 million", "بأكثر من مليون", "بأقل من 100 ألف", "بين 300 ألف ومليون"
_PRICE_OVER = re.compile(
    r"\b(?:over|above|more than|greater than|higher than|at least|exceeding|upwards of|north of|in excess of)\s+"
    r"|(?:باكثر من|اكثر من|بفوق|فوق|باعلى من|اعلى من|يزيد عن|تزيد عن|يتجاوز|تتجاوز)\s*"
)
_PRICE_UNDER = re.compile(
    r"\b(?:under|below|less than|lower than|cheaper than|at most|no more than)\s+"
    r"|(?:باقل من|اقل من|تحت|بادنى من|ادنى من|لا يتجاوز|لا تتجاوز)\s*"
)
_PRICE_BETWEEN = re.compile(r"\bbetween\s+(.{1,25}?)\s+(?:and|to)\s+(.{1,25})|بين\s+(.{1,25}?)\s+(?:و\s*|الى\s+)(.{1,25})")


def _amount_at(tail: str) -> int | None:
    """The money a threshold names, read from the words right after it ("1 million in 2025" -> 1,000,000)."""
    t = tail.strip()
    if re.match(r"(?:a |one )?million\b|مليون(?!ين|ان)", t):
        return 1_000_000
    head = re.split(r"\s+(?:in|for|of|during|since|from|by|and|or|with|في|خلال|من|و|مع)\s+|[?؟,،;]|\.(?!\d)", t, maxsplit=1)[0]
    amt = parse_amount(head)
    return amt if amt and amt >= 1_000 else None


def parse_price_range(text: str) -> tuple[int | None, int | None]:
    """A sale-price floor and ceiling a question names, in dirhams: (over, under). Amounts only, never plates."""
    fold = re.sub(r"(?<=\d)[,،](?=\d{3})", "", _fold(ascii_digits(text or "")))
    m = _PRICE_BETWEEN.search(fold)
    if m:
        a = _amount_at(m.group(1) or m.group(3) or "")
        b = _amount_at(m.group(2) or m.group(4) or "")
        if a and b:
            return min(a, b), max(a, b)
    lo = hi = None
    m = _PRICE_OVER.search(fold)
    if m:
        lo = _amount_at(fold[m.end() : m.end() + 40])
    m = _PRICE_UNDER.search(fold)
    if m:
        hi = _amount_at(fold[m.end() : m.end() + 40])
    return lo, hi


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


def parse_date(text: str, limits: dict | None = None, *, relative: bool = False) -> str | None:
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
        # Short names ("اب", "mar") only as whole words, so "ابحث" is not August.
        if len(name) <= 3 and not re.search(rf"(?<![a-z\u0621-\u063a\u0641-\u064a]){re.escape(name)}(?![a-z\u0621-\u063a\u0641-\u064a])", fold):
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
    if relative:
        rel = parse_relative_month(text)
        if rel:
            y, mo = rel
            return _valid_iso(y, mo, 15, limits) or _valid_iso(y, mo, 1, limits)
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
    # longer phrases first; Latin ones as whole words ("paired plates" holds "red plate", which means classic)
    for phrase, kind in sorted(KIND_WORDS.items(), key=lambda kv: -len(kv[0])):
        p = _fold(phrase)
        if re.search(r"[a-z]", p):
            if re.search(rf"(?<![a-z]){re.escape(p)}(?:s|es)?(?![a-z])", fold):
                return kind
        elif p in fold:
            return kind
    return None


def wants_start_strategy(text: str) -> bool:
    """User wants to open Auction strategy, without naming a kind."""
    fold = _fold(text)
    if re.search(r"^\s*(?:are|is|should|would|does|do|هل)\b.*\b(?:worth|يستاهل|تستاهل)", fold) or "worth selling" in fold:
        return False  # "are classics worth selling" asks about classics; it does not start a list
    if parse_auction_no(text):
        return False  # "auction 80" is a past auction; "auction of 50 plates" is not caught here
    if re.search(r"لوح[هة]\s+(?:ال)?مزاد|auction dashboard", fold):
        return False  # "لوحة المزاد" is the Auction Dashboard's name, not "start an auction"
    token = re.sub(r"[!?.،,]+$", "", fold).strip()
    if token in {_fold(p) for p in ("المزاد", "مزاد", "auction", "the auction", "auctions")}:
        return True
    if any(_fold(p) in fold for p in START_STRATEGY_PHRASES):
        return True
    sell = rf"(?<![{_WB}])(?:ال)?(?:بيع|ابيع|نبيع|sell|selling)(?![{_WB}])"
    auc = rf"(?<![{_WB}])(?:ال)?(?:مزاد|مزادات|auction|auctions)(?![{_WB}])"
    want = rf"(?<![{_WB}])(?:ارغب|اود|احب|ابغى|ابي|اريد|نريد|نود|want)(?![{_WB}])"
    if re.search(rf"{want}.{{0,32}}{sell}", fold):
        return True
    if re.search(rf"{sell}.{{0,40}}{auc}", fold) or re.search(rf"{auc}.{{0,40}}{sell}", fold):
        return True
    if re.search(r"\b(place|start|make|hold|create|run|plan|set up|setup|prepare|organi[sz]e|arrange|build|do|line up)\b.{0,24}\bauction\b", fold):
        return True
    if re.search(r"(سوي|اسوي|نسوي|ابدا|نبدا|حط).{0,16}مزاد", fold):
        return True
    if re.search(r"(?:افتح|ادخل|روح|ودني|خذني|go to|open|take me).{0,20}(?:ال)?(?:مزاد|auction)", fold):
        if any(p in fold for p in ("الحي", "الكترون", "electronic", "live auction", "المزاد الحي")):
            return False
        return True
    return False


_MASK_TOKEN = re.compile(r"^[0-9xyzkwv]+$")
_MASK_RX: dict[str, re.Pattern[str]] = {}


def _pattern_phrase_in(fold: str, phrase: str) -> bool:
    """Masks like XYYX match as whole tokens so XYX does not fire inside XYXY."""
    p = _fold(phrase)
    if not p:
        return False
    if _MASK_TOKEN.fullmatch(p):
        rx = _MASK_RX.get(p)
        if rx is None:
            rx = re.compile(rf"(?<![0-9a-z]){re.escape(p)}(?![0-9a-z])")
            _MASK_RX[p] = rx
        return bool(rx.search(fold))
    return p in fold


def parse_patterns(text: str) -> list[str] | None:
    fold = _fold(text)
    if any(_phrase_in(fold, p) for p in ANY_PHRASES) or is_shrug(text):
        return ["any"]
    found: list[str] = []
    for phrase, pat in sorted(PATTERN_WORDS.items(), key=lambda kv: -len(kv[0])):
        if _pattern_phrase_in(fold, phrase) and pat not in found:
            found.append(pat)
    return found or None


_SELLING = re.compile(
    r"\bsell|\bauction|\blist\b|\blots?\b|\bline up\b|بيع|ابيع|نبيع|نبي|مزاد|قائمه|قائمة|لوت"
)
_VALUING = re.compile(r"estimat|\bworth\b|\bvalue\b|\bprice of\b|سعر|قدر|تقدير|بكم|شحال|تسوى|تسوي")


def parse_lots(text: str) -> int | None:
    fold = _fold(text)
    if any(p in fold for p in ("plate", "lot", "لوحة", "لوحه", "لوحات", "total", "اجمالي", "how many", "عدد")):
        fold = words_to_digits(fold)
    # "500 plates" is often a mistake vs 8-200; still extract
    m = re.search(
        r"\b(\d{1,3})\s+(?:(?:private|classic|motorcycle|خصوصي|كلاسيك|دراجة|نارية)\s+)?(?:plates?|lots?|لوحة|لوحه|لوحات)\b",
        fold,
    )
    if m:
        return int(m.group(1))
    m = re.search(r"\b(\d{1,3})\s*(?:total|إجمالي|اجمالي)\b", fold)
    if m:
        return int(m.group(1))
    # "plan an auction for 25 privates", "نبي نبيع 40 خصوصي": a count of plates of a kind, when the sentence is
    # about selling or an auction list (not "value 777 private", which is a plate number).
    m = re.search(r"(?<![\d.,])(\d{1,3})\s*(?:privates?|classics?|motor ?(?:cycle|bike)s?|خصوصي|كلاسيك|دراج\S*)", fold)
    if m and _SELLING.search(fold) and not _VALUING.search(fold):
        n = int(m.group(1))
        if 1 <= n <= MAX_LOTS:
            return n
    m = re.search(r"(?:list size|how many|عدد)\D{0,12}(\d{1,3})", fold)
    if m:
        n = int(m.group(1))
        if 1 <= n <= MAX_LOTS:
            return n
    m = re.search(
        r"(?:actually|make (?:it|that)|change (?:it |that )?to|instead|give me|give us|عطني|عطنا|خل(?:ي|ّي)|خل(?:ها|ه|يها|يه|وها|وه)|غير(?:ها|ه)|سو(?:ها|ه)|صير)\D{0,10}(\d{1,3})",
        fold,
    )
    if m:
        n = int(m.group(1))
        if 1 <= n <= MAX_LOTS and not any(p in fold for p in ("digit", "خانة", "خانه", "خانات")):
            return n
    if re.fullmatch(r"\d{1,3}", fold.strip()):
        n = int(fold.strip())
        if MIN_LOTS <= n <= MAX_LOTS:
            return n
    return None


def parse_category(text: str) -> int | None:
    """Private-plate category 1–50. Needs the word category, so plate 17 stays a plate."""
    fold = words_to_digits(_fold(text))
    if any(_fold(p) in fold for p in ("golden jubilee", "اليوبيل الذهبي", "يوبيل ذهبي")):
        return 50
    # Arabic may stick "and" / "with" / "to" / "the" onto the word: وفئه 5, بالفئه 5, للفئه 5
    m = re.search(
        r"(?:\b(?:category|cat\.?)|(?<![ء-ي])(?:و|ف|ب|ل)?(?:ال|لل)?فئ[ةه])\s*(?:#|no\.?|number|رقم)?\s*(\d{1,2})\b",
        fold,
    )
    if not m:
        return None
    n = int(m.group(1))
    if 1 <= n <= 50:
        return n
    return None


def parse_digits(text: str) -> int | None:
    fold_raw = _fold(text)
    fold = words_to_digits(fold_raw)
    # "كل الأرقام واحدة" is a pattern name; words_to_digits turns واحدة into 1.
    if re.search(r"كل\s+(?:ال)?(?:ارقام|رقم)\s+واحد", fold_raw):
        fold = re.sub(r"كل\s+(?:ال)?(?:ارقام|رقم)\s+1\b", "كل الارقام واحده", fold)
    for phrase, n in (
        ("احادي", 1),
        ("احاديه", 1),
        ("ثنائي", 2),
        ("ثنائيه", 2),
        ("ثلاثي", 3),
        ("ثلاثيه", 3),
        ("رباعي", 4),
        ("رباعيه", 4),
        ("خماسي", 5),
        ("خماسيه", 5),
    ):
        if _phrase_in(fold_raw, phrase) or _phrase_in(fold, phrase):
            return n
    m = re.search(r"\b([1-5])\s*-?\s*digits?\b", fold)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(?:with|of|having|has)\s+([1-5])\s*(?:numbers|nums|figures)\b", fold) or re.search(
        r"\b([1-5])\s*-?\s*(?:number|numbers)\s+plates?\b", fold
    )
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


# "an auction of 50 plates", "مزاد 50 لوحة كلاسيك", "قائمة مزاد 40 خصوصي": a list size, not auction number 50.
_LIST_SIZE_AFTER = re.compile(
    r"\s*(?:-\s*)?(?:plates?|lots?|privates?|classics?|motor ?(?:cycle|bike)s?|لوحه|لوحة|لوحات|لوح|خصوصي|كلاسيك|دراج)"
)


def parse_auction_no(text: str) -> str | None:
    fold = _fold(text)
    for m in re.finditer(r"\bauction\s*#?\s*(\d{1,4})\b", fold):
        if not _LIST_SIZE_AFTER.match(fold, m.end()):
            return m.group(1)
    # "لمزاد 86", "بالمزاد 86": Arabic glues the preposition on.
    for m in re.finditer(rf"(?<![{_WB}])(?:لل|ل|بال|ب)?(?:ال)?مزاد\s*#?\s*(\d{{1,4}})(?!\d)", fold):
        if not _LIST_SIZE_AFTER.match(fold, m.end()):
            return m.group(1)
    return None


def parse_kind_mix(text: str, *, partial: bool = False) -> dict[str, int] | None:
    fold = words_to_digits(_fold(text))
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
    """A single 0–MAX_LOTS answer to 'how many private/classic/motorcycle?'."""
    fold = words_to_digits(_fold(text))
    token = fold.strip()
    if re.fullmatch(r"\d{1,3}", token):
        n = int(token)
        if 0 <= n <= MAX_LOTS:
            return n
    m = re.fullmatch(r"(\d{1,3})\s+(?:plates?|lots?|لوحة|لوحه|لوحات)", token)
    if m:
        n = int(m.group(1))
        if 0 <= n <= MAX_LOTS:
            return n
    return None


def parse_plate_q(text: str) -> str | None:
    fold = _fold(text)
    m = re.search(rf"(?<![{_WB}])(?:ال)?(?:plate|لوحة|لوحه)\s*(\d{{1,5}})(?!\d)", fold)
    if m:
        return m.group(1)
    # isolated 1-5 digit token not part of a money/date: "500k", "AED 750,000", "2 million", "300 الف" are prices
    money = re.sub(
        r"(?:\baed|\bdhs)\s*\d[\d,.]*|\d[\d,.]*\s*(?:k|m|mn|million|thousand|aed|dhs|dirhams?|درهم|الف|الاف|مليون)(?![a-zء-ي])"
        r"|\d{1,3}(?:,\d{3})+",
        " ",
        fold,
    )
    candidates = re.findall(r"(?<!\d)(\d{1,5})(?!\d)", money)
    cat = parse_category(text)
    if cat is not None:
        candidates = [c for c in candidates if int(c) != cat]
    mo = parse_month_no(text)
    if mo is not None:
        month_names = [_fold(name) for name, n in MONTHS.items() if n == mo]
        cleaned = []
        for c in candidates:
            dayish = len(c) <= 2 and any(
                re.search(rf"(?<!\d){re.escape(c)}(?!\d)\s*(?:st|nd|rd|th)?\s*{re.escape(mn)}", fold) for mn in month_names
            )
            if dayish:
                continue
            cleaned.append(c)
        candidates = cleaned
    if len(candidates) > 1:
        # "estimate 500 by march 2027": a year next to a month name or a time cue is not a plate.
        has_month = mo is not None
        kept = []
        for c in candidates:
            if len(c) == 4 and 1950 <= int(c) <= 2035:
                cue = re.search(rf"(?:in|by|for|during|year|until|سنة|سنه|عام|في|خلال|حتى|لغاية|اعتبارا)\s+{c}\b", fold)
                if has_month or cue:
                    continue
            kept.append(c)
        candidates = kept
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


_SHRUG_EXACT = {
    "whatever",
    "idc",
    "meh",
    "nvm",
    "nevermind",
    "never mind",
    "up to you",
    "you decide",
    "you choose",
    "no big deal",
    "not important",
    "unimportant",
    "عادي",
    "عادي الحال",
    "ما عليه",
    "بلاها",
    "براحتك",
    "براحتكم",
    "خلها",
    "خله",
    "سيبها",
    "مو لازم",
    "مش لازم",
}

_SHRUG_NEG_IMPORTANT = re.compile(
    rf"(?<![{_WB}])(?:ليس(?:ت)?|مو|مش|ولا|غير)\s+(?:ب)?(?:مهما?|مهمه|يهم|فارقه?)"
    rf"(?![{_WB}])"
)
_SHRUG_EN = re.compile(
    r"(?:\b(?:it'?s|thats|that's|this is)\s+)?(?:not|isnt|isn't)\s+(?:that\s+|really\s+)?(?:important|bothered)\b"
    r"|\b(?:doesnt|doesn't|dont|don't|do not)\s+(?:really\s+)?(?:matter|care)\b"
    r"|\bnever\s*mind\b"
    r"|\bno preference\b"
    r"|\bskip (?:it|them|this|the patterns?|patterns?)\b"
)


def is_shrug(text: str) -> bool:
    """Waving off a choice: not important, doesn't matter, عادي — roots, not a script."""
    fold = _fold(text)
    if not fold:
        return False
    token = re.sub(r"[!?.،,ًٌٍّ]+$", "", fold).strip()
    if token in {_fold(p) for p in _SHRUG_EXACT}:
        return True
    if _SHRUG_NEG_IMPORTANT.search(fold) or _SHRUG_EN.search(fold):
        return True
    return any(
        _phrase_in(fold, p)
        for p in (
            "ما يهم",
            "مو فارق",
            "مو فارقه",
            "مافي داعي",
            "ما في داعي",
            "لا داعي",
        )
    )


def looks_like_question(text: str) -> bool:
    """They are asking, not answering the last wizard field."""
    raw = text or ""
    if "?" in raw or "؟" in raw:
        return True
    fold = _fold(raw)
    return any(
        p in fold
        for p in (
            "what is",
            "what's",
            "what are",
            "why ",
            "how do",
            "how does",
            "explain",
            "اشرح",
            "شرح",
            "ليش",
            "لماذا",
            "ايش يعني",
            "شو يعني",
            "وش يعني",
            "شنو يعني",
            "ماذا",
        )
    )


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
    "هلا",
    "هلا والله",
    "هاي",
    "شلونك",
    "شلونج",
    "ما قصرت",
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
    if is_keep(text):
        return None
    fold = _fold(text)
    if any(p in fold for p in ("target", "مستهدف", "المبيعات المستهدفه", "target sales", "the price", "السعر")):
        return "target_aed"
    if any(p in fold for p in ("date", "when", "تاريخ", "موعد", "اليوم")):
        return "auction_date"
    if any(p in fold for p in ("pattern", "style", "نمط", "انماط", "الانماط")):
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


_OWN_TOPIC_COMMITTEE = (
    "committee",
    "after the committee",
    "committee votes",
    "the chairman",
    "director general",
    "تصويت اللجنه",
    "تصويت اللجنة",
    "ماذا يحدث بعد",
    "بعد تصويت",
    "المدير العام",
    "الرئيس يعتمد",
)
_OWN_TOPIC_MULTIPLIER = (
    "ownership multiplier",
    "the multiplier",
    "مضاعف التملك",
    "مضاعف الملكيه",
    "مضاعف الملكية",
)
_OWN_TOPIC_FORMULA = (
    "ownership price",
    "how is the ownership",
    "how is the ownership price",
    "سعر التملك",
    "كيف يحسب",
    "كيف يُحسب",
    "معادلة التملك",
    "معادله التملك",
)


def parse_own_topic(text: str) -> str | None:
    """Mulkiya workflow help — not Ownership Dashboard (grants / titled stock)."""
    fold = _fold(text)
    if any(_fold(p) in fold for p in _OWN_TOPIC_COMMITTEE):
        return "committee"
    if any(_fold(p) in fold for p in _OWN_TOPIC_MULTIPLIER):
        return "multiplier"
    if any(_fold(p) in fold for p in _OWN_TOPIC_FORMULA):
        return "formula"
    return None


def parse_tab(text: str) -> str | None:
    fold = re.sub(r"[?!؟،,.;:]+", " ", _fold(text))
    for phrase, tab in sorted(TAB_WORDS.items(), key=lambda kv: -len(kv[0])):
        if phrase == "valuat":
            # Prefix of valuate/valuation, not a substring of evaluator/evaluation.
            if re.search(rf"(?<![a-z\u0621-\u063a\u0641-\u064a])valuat(?!or|ion)", fold):
                return tab
            continue
        if _phrase_in(fold, phrase):
            return tab
    if parse_own_topic(text):
        return "own"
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
    if tab == "value" and parse_buy_date(text):
        return True
    if tab == "compare" and (parse_compare(text) or kind):
        return True
    return False


_TYPICAL_CUES = (
    "worth selling",
    "worth it",
    "يستاهل",
    "تستاهل",
    "avg price",
    "avg sale",
    "avg value",
    "the average",
    "average for",
    "average of",
    "avg for",
    "متوسط السعر",
    "متوسط سعر",
    "typical price",
    "typical sale",
    "typical value",
    "average price",
    "average sale",
    "average value",
    "median price",
    "median sale",
    "usually sell",
    "usually go",
    "normally sell",
    "normally go",
    "on average",
    "what do they go for",
    "what does it usually",
    "how much is a",
    "what do 4-digit",
    "what do 3-digit",
    "what do 5-digit",
    "المعتاد",
    "وسط المبيعات",
    "وسط البيع",
    "متوسط السعر",
    "متوسط سعر",
    "متوسط البيع",
    "كم متوسط",
    "كم المتوسط",
    "كم الوسط",
    "كم تسوى",
    "كم تسوي",
    "وش سعر",
    "شو سعر",
    "قد ايش",
    "كم سعر",
    "عاده تنباع",
    "عادة تنباع",
    "عاده تروح",
    "بكم تنباع",
    "بكم تروح",
    "وسيط السعر",
)
_TOTAL_CUES = (
    "total number",
    "in total",
    "make in total",
    "made in total",
    "how much did plates make",
    "how much did we make",
    "how much did they make",
    "how much was made",
    "total sales",
    "total sold",
    "total revenue",
    "sales total",
    "sum of sales",
    "how much did they sell",
    "how much was sold",
    "how much sold",
    "how much money",
    "how much in sales",
    "how much revenue",
    "كم باعوا",
    "كم باعت",
    "كم مجموع",
    "اجمالي البيوع",
    "اجمالي المبيعات",
    "اجمالي البيع",
    "مجموع البيوع",
    "مجموع المبيعات",
    "كم بلغت",
    "كم وصلت المبيعات",
    "كم وصلت البيوع",
    "كم الايرادات",
    "كم فلوس",
    "summary",
    "overview",
    "ملخص",
    "نظره عامه",
    "pull in",
    "pulled in",
    "bring in",
    "brought in",
    "rake in",
    "raked in",
    "how much did they earn",
    "how much did it earn",
    "how much did we earn",
    "generated in",
)
_PULSE_CUES = (
    "hottest",
    "ماشي في السوق",
    "ماشي الحين",
    "ماشي هالايام",
    "ماشي حاليا",
    "نمط ماشي",
    "وش ماشي",
    "ايش ماشي",
    "شو ماشي",
    "السوق هالايام",
    "السوق هالفتره",
    "what's hot",
    "whats hot",
    "what is hot",
    "hot right now",
    "trending",
    "what sells best",
    "sells best",
    "sell best",
    "selling best",
    "best sellers",
    "best selling",
    "best-selling",
    "top patterns",
    "top pattern",
    "market pulse",
    "how is the market",
    "how's the market",
    "hows the market",
    "market doing",
    "what's popular",
    "whats popular",
    "most popular",
    "want most",
    "most wanted",
    "in demand",
    "الاكثر طلب",
    "عليها طلب",
    "مطلوبه",
    "in demand",
    "what's selling",
    "whats selling",
    "الرائج",
    "الاكثر طلب",
    "الأكثر طلبا",
    "الاكثر مبيع",
    "الأكثر مبيعا",
    "وضع السوق",
    "حال السوق",
    "كيف السوق",
    "وش يبيع",
    "ايش يبيع",
    "اللي يبيع",
    "وش ماشي في السوق",
    "نبض السوق",
)
_LATEST_AUCTION = re.compile(
    r"\b(?:last|latest|most recent|newest|previous)\s+auction\b|\bwhen\s+(?:was|were|is)\s+the\s+(?:last|latest)\b"
    r"|(?:اخر|آخر|احدث|أحدث)\s+(?:ال)?مزاد|متى\s+(?:كان\s+)?(?:اخر|آخر)\s+(?:ال)?مزاد"
)
_COUNT_AUCTIONS = re.compile(r"\bhow many auctions\b|\bnumber of auctions\b|\bauctions? count\b|كم\s+(?:ال)?مزاد|عدد\s+المزادات|كم\s+مزادات")
_BIGGEST_CUES = (
    "biggest auction",
    "largest auction",
    "best auction",
    "top auction",
    "busiest auction",
    "strongest auction",
    "which auction",
    "what auction",
    "اكبر مزاد",
    "اي مزاد",
    "اضخم مزاد",
    "افضل مزاد",
    "اقوى مزاد",
    "اكثر مزاد",
)


_META_CUES = (
    "in the file",
    "on file",
    "on the file",
    "how many records",
    "what's in the file",
    "what is in the file",
    "whats in the file",
    "what is on file",
    "how big is the file",
    "file counts",
    "كم في الملف",
    "ماذا في الملف",
    "شو في الملف",
    "ايش في الملف",
    "محتوى الملف",
    "محتويات الملف",
    "حجم الملف",
    "كم سجل",
)
_EXPORT_CUES = (
    "export the list",
    "export list",
    "export it",
    "export excel",
    "export to excel",
    "export xlsx",
    "download the list",
    "download excel",
    "download the excel",
    "download xlsx",
    "save as excel",
    "save the excel",
    "export csv",
    "download csv",
    "export the excel",
    "تصدير القائمة",
    "صدر القائمة",
    "صدرها",
    "صدر الملف",
    "حمل الاكسل",
    "حمل الإكسل",
    "حمل الملف",
    "نزل الاكسل",
    "نزّل الاكسل",
    "تحميل الاكسل",
    "تحميل القائمة",
    "تنزيل الاكسل",
)


def wants_export(text: str) -> bool:
    fold = _fold(text)
    token = re.sub(r"[!?.،,]+$", "", fold).strip()
    if token in {_fold(p) for p in ("export", "csv", "xlsx", "excel", "تصدير", "صدر", "اكسل", "الإكسل", "الاكسل")}:
        return True
    return any(_fold(p) in fold for p in _EXPORT_CUES)


def parse_wizard_step(text: str, ui_state: dict[str, Any] | None = None) -> int | None:
    fold = words_to_digits(_fold(text))
    token = re.sub(r"[!?.،,]+$", "", fold).strip()
    named = {
        "step 1": 1, "step one": 1, "first step": 1, "الخطوه 1": 1, "الخطوه الاولى": 1, "المرحله الاولى": 1,
        "step 2": 2, "step two": 2, "second step": 2, "الخطوه 2": 2, "الخطوه الثانيه": 2, "الخطوه التانيه": 2,
        "step 3": 3, "step three": 3, "third step": 3, "الخطوه 3": 3, "الخطوه الثالثه": 3,
        "step 4": 4, "step four": 4, "fourth step": 4, "الخطوه 4": 4, "الخطوه الرابعه": 4,
        "go to preview": 4, "معاينه القائمه": 4,
    }
    preview_only = {"preview": 4, "the preview": 4, "معاينه": 4, "المعاينه": 4}
    here = str((ui_state or {}).get("tab") or "")
    if token in named:
        return named[token]
    if here == "pattern" and token in preview_only:
        return preview_only[token]
    for phrase, n in named.items():
        if _phrase_in(fold, phrase):
            return n
    if any(_fold(p) in fold for p in ("step", "خطوه", "الخطوه", "مرحله", "المرحله")):
        m = re.search(r"(?:step|خطوه|الخطوه|مرحله|المرحله)\s*(?:#|no\.?|رقم)?\s*([1-4])", fold)
        if m:
            return int(m.group(1))
    if here != "pattern":
        return None
    strat = (ui_state or {}).get("strategy") if isinstance((ui_state or {}).get("strategy"), dict) else {}
    try:
        now = int(strat.get("step") or 1)
    except (TypeError, ValueError):
        now = 1
    if token in {"next", "التالي", "التالى"}:
        return min(4, now + 1)
    if token in {"back", "رجوع", "السابق"}:
        return max(1, now - 1)
    return None


_SALES_SUBJECT = re.compile(
    r"(sales|sale|sell|sold|selling|market|auction|auctions|plates|plate|palindromes?|patterns?|classics?|privates?|"
    r"motorcycles?|motorbikes?|repdigits?|digits?|money|revenue|prices?|19\d\d|20\d\d|"
    r"المبيعات|المبيع|مبيعات|السوق|المزاد|المزادات|اللوحات|لوحات|الاسعار|اسعار|الكلاسيك|الخصوصي|الدراجات|"
    r"الطردي|طردي|المتماثل|متماثل|الدائري|دائري|المكرر|التكرار|التبادل|متبادل|التسلسل|تسلسل|الانماط|النمط)"
)
_TREND_STRONG = (
    "trend",
    "over time",
    "by month",
    "per month",
    "each month",
    "every month",
    "monthly",
    "month by month",
    "month on month",
    "by year",
    "per year",
    "each year",
    "every year",
    "yearly",
    "year by year",
    "over the years",
    "year over year",
    "timeline",
    "seasonality",
    "اتجاه",
    "على مدى",
    "performed",
    "performance",
    "how did they perform",
    "كل شهر",
    "شهري",
    "شهريا",
    "حسب الشهر",
    "حسب الشهور",
    "كل سنه",
    "سنوي",
    "سنويا",
    "حسب السنه",
    "حسب السنوات",
    "تطور",
    "خلال السنوات",
    "going up",
    "going down",
    "up or down",
    "rising or falling",
    "growing or shrinking",
    "طالع ولا نازل",
    "طالع او نازل",
    "صاعد ولا نازل",
    "يرتفع ولا ينزل",
)
_TREND_YEARLY = (
    "by year", "per year", "each year", "every year", "yearly", "year by year", "over the years", "year over year",
    "كل سنه", "سنوي", "سنويا", "حسب السنه", "حسب السنوات", "خلال السنوات",
    # "is the market going up or down": the years side by side answer it
    "going up", "going down", "up or down", "rising or falling", "growing or shrinking",
    "طالع ولا نازل", "طالع او نازل", "صاعد ولا نازل", "يرتفع ولا ينزل",
    "على مدى السنوات", "على مدى السنين", "على مر السنين", "على مر السنوات", "عبر السنين", "عبر السنوات",
)
_BREAKDOWN_STRONG = (
    "breakdown",
    "break down",
    "broken down",
    "split by",
    "split of",
    "split between",
    "distribution",
    "share of",
    "shares of",
    "proportion",
    "percentage of",
    "per pattern",
    "per kind",
    "per category",
    "per digit",
    "each pattern",
    "each kind",
    "each category",
    "توزيع",
    "نسبة",
    "نسبه",
    "لكل نمط",
    "لكل فئة",
    "لكل فئه",
    "لكل نوع",
    "حسب النمط",
    "حسب الفئة",
    "حسب الفئه",
    "حسب النوع",
    "حسب الخانات",
    "حسب عدد الخانات",
    "حسب طريقة البيع",
    "حسب طريقه البيع",
    "حسب القناة",
    "by digits",
    "by digit",
    "by pattern",
    "by kind",
    "by type",
    "by category",
    "by channel",
)
_BREAKDOWN_WHICH = re.compile(
    r"\b(which|what)\s+(pattern|patterns|kind|kinds|type|types|category|categories|digit|digits|length|channel|month|months)\b"
    r"|(اي|أي|اية|ايه|وش|ايش|شو|شنو|ما هي|ما هو|وش هي|وش هو|ايش هي|ايش هو)\s+(?:(?:اكثر|اقل|افضل|احسن|اعلى|اعلي)\s+)?(نمط|النمط|الانماط|انماط|فئه|الفئه|الفئات|فئات|نوع|النوع|الانواع|انواع|خانات|عدد الخانات|طريقه البيع|طريقة البيع|شهر|الشهور|الاشهر)"
)
_TOP_CUES = (
    "most expensive",
    "priciest",
    "highest sales",
    "highest sale",
    "biggest sales",
    "biggest sale",
    "best sales",
    "highest sold",
    "top sales",
    "top plates",
    "record sales",
    "record sale",
    "اغلى",
    "أغلى",
    "اعلى المبيعات",
    "أعلى المبيعات",
    "اكبر المبيعات",
    "أكبر المبيعات",
    "اعلى سعر بيع",
)
_TOP_N = re.compile(r"\btop\s*(\d{1,2}|ten|five|twenty|three)\b|(?:اغلى|اغلي|أغلى|اعلى|اعلي|أعلى|افضل|أفضل|اكبر|أكبر)\s+(\d{1,2})(?!\d)")
_SORTISH = ("first", "sort", "sorted", "order by", "ordered", "رتب", "ترتيب", "من الاغلى", "من الأغلى", "الاغلى اول", "الأغلى أول")
_EXPLAINISH = ("calculat", "computed", "work", "mean", "explain", "يحسب", "ينحسب", "يعني", "اشرح")


_GROUPING = re.compile(r"\b(group|regroup|grouped)\b|chart by|(?:^|\s)(اجمع|جمع|جمعها|جمعه)(?:\s|$)|الرسم حسب|الرسم البياني حسب")
_DEFINING = re.compile(r"\b(mean|means|meaning|explain|define|what does|what is a|what's a)\b|يعني|اشرح|وش معن[ىي]|ما معن[ىي]")
_DEFINE_Q = re.compile(
    r"\bwhat does\b.{0,40}\bmean\b|\bwhat do\b.{0,40}\bmean\b|\bmeaning of\b|\bdefine\b|^\s*explain\b|\bwhat is an?\b|\bwhat'?s an?\b"
    r"|(?:^|\s)(?:وش|ايش|شو|شنو|ماذا)\s+(?:يعني|معن[ىي])(?:\s|$)|ما معن[ىي]|(?:^|\s)اشرح(?:\s|$)|وضح لي"
    # the whole message is "what is / what are <thing>": "وش هي الفئات", "what are the categories"
    r"|^\s*(?:وش|ايش|شو|شنو|ما)\s+(?:هي|هو)\s+\S+\s*[?؟]?\s*$"
    r"|^\s*what\s+(?:is|are)\s+(?:the\s+|a\s+|an\s+)?[a-z]+\s*\??\s*$"
)


def is_definition_question(text: str) -> bool:
    """'what does XYXY mean', 'وش يعني الطردي العكسي': the guide answers; nothing on screen changes.
    A year in it ('explain 2025 vs 2024') makes it a question about numbers instead."""
    fold = _fold(text)
    return bool(_DEFINE_Q.search(fold)) and parse_year(text) is None


def wants_trend(text: str) -> bool:
    fold = _fold(text)
    if _DEFINING.search(fold):
        return False  # "what does the trend mean" is a guide question
    if any(_fold(p) in fold for p in _TREND_STRONG):
        return not any(p in fold for p in ("group by", "group the", "chart by"))
    if any(p in fold for p in _EXPLAINISH):
        return False
    if re.search(r"\bhow\s+(did|has|have|was|were|are|is|do|does)\b", fold) and _SALES_SUBJECT.search(fold):
        return not re.search(r"\bhow\s+(much|many)\b", fold)
    if re.search(r"كيف\s+(كانت|كان|صار|صارت|ماشي|ماشيه|الوضع|حال|اداء|أداء)", fold) and _SALES_SUBJECT.search(fold):
        return True
    return False


_BEST_DIM = re.compile(r"\b(?:best|top|biggest|leading|strongest|best selling|most popular)\s+(?:selling\s+)?(?:pattern|category|kind|digit length|length|month|channel)s?\b")
_SHARE = re.compile(r"\bshare\b|\bpercentage\b|\bproportion\b|\bpercent\b|نسبه|نسبة")


def share_dim(text: str) -> str | None:
    """"what share of sales is electronic" -> channel; "what share is classic" -> kind."""
    fold = _fold(text)
    if not _SHARE.search(fold):
        return None
    if re.search(r"electronic|online|\blive\b|الكتروني|اونلاين|حضوري", fold):
        return "channel"
    if re.search(r"\bprivate\b|\bclassics?\b|motor ?(?:cycle|bike)s?|خصوصي|كلاسيك|دراج", fold):
        return "kind"
    return None


def wants_breakdown(text: str) -> bool:
    fold = _fold(text)
    if _GROUPING.search(fold) or _DEFINING.search(fold):
        return False  # "group the chart by pattern" changes the dashboard grouping
    if _BEST_DIM.search(fold) or share_dim(text):
        return True  # "what's our best category", "what share of sales is electronic"
    if any(_fold(p) in fold for p in _BREAKDOWN_STRONG):
        return True
    return bool(_BREAKDOWN_WHICH.search(fold)) and bool(
        re.search(
            r"(sell|sold|make|made|earn|bring|money|most|best|biggest|share|price|priced|pricey|expensive|cheap|fetch|worth|highest|lowest|average|"
            r"suit|suits|suitable|fits?\b|good for|"
            r"بيع|مبيعات|يبيع|تبيع|يباع|تباع|ينباع|انباع|اكثر|أكثر|افضل|أفضل|احسن|أحسن|يجيب|تجيب|فلوس|مطلوب|سعر|اسعار|اغلى|اغلي|ارخص|اعلى|اعلي|متوسط|"
            r"مناسب|يناسب|تناسب|انسب|أنسب|يصلح)",
            fold,
        )
    )


_LOWEST = re.compile(r"\b(?:lowest|cheapest|least expensive|smallest)\b|(?:ارخص|أرخص|اقل سعر|أقل سعر|اقل مبلغ)")


def wants_lowest(text: str) -> bool:
    """"cheapest plate ever sold", "ارخص لوحة انباعت": the bottom of the list."""
    return bool(_LOWEST.search(_fold(text)))


def wants_top(text: str) -> bool:
    fold = _fold(text)
    if _BREAKDOWN_WHICH.search(fold) and not _TOP_N.search(fold):
        return False  # "which pattern is the most expensive": patterns ranked, not the top single sales
    if _LOWEST.search(fold) and re.search(r"\bsale|\bsold|\bplate|انباع|بيع|مبيع|لوح", fold):
        return True
    if any(_fold(p) in fold for p in _SORTISH):
        return False  # "past sales, most expensive first" sorts the page
    if _TOP_N.search(fold):
        return True
    return any(_fold(p) in fold for p in _TOP_CUES)


def parse_top_n(text: str) -> int | None:
    fold = _fold(text)
    m = _TOP_N.search(fold)
    if not m:
        return None
    raw = m.group(1) or m.group(2)
    words = {"ten": 10, "five": 5, "twenty": 20, "three": 3}
    n = words.get(raw) if raw in words else int(raw)
    return max(3, min(25, n))


_BY_EXPLICIT = re.compile(
    r"(?:\bby|\bper|\beach|split by|broken down by|حسب|لكل)\s+(?:the\s+)?"
    r"(pattern|patterns|category|categories|digits?|length|channel|kind|kinds|type|types|"
    r"النمط|نمط|الانماط|الفئه|فئه|الفئات|عدد الخانات|الخانات|خانات|طريقه البيع|طريقة البيع|القناه|النوع|نوع|الانواع)"
)
_BY_WORD = {
    "pattern": "pattern", "patterns": "pattern", "النمط": "pattern", "نمط": "pattern", "الانماط": "pattern",
    "category": "category", "categories": "category", "الفئه": "category", "فئه": "category", "الفئات": "category",
    "digit": "digits", "digits": "digits", "length": "digits", "عدد الخانات": "digits", "الخانات": "digits", "خانات": "digits",
    "channel": "channel", "طريقه البيع": "channel", "طريقة البيع": "channel", "القناه": "channel",
    "kind": "kind", "kinds": "kind", "type": "kind", "types": "kind", "النوع": "kind", "نوع": "kind", "الانواع": "kind",
}


def parse_chart_by_explicit(text: str) -> str | None:
    """Only a dimension said as 'by X' / 'حسب X'. After a chart, "only 4 digit plates" is a filter, not a split."""
    m = _BY_EXPLICIT.search(_fold(text))
    return _BY_WORD.get(m.group(1)) if m else None


def parse_chart_by(text: str) -> str | None:
    """The dimension a breakdown splits on. "split by kind for 4 digit plates" splits by kind."""
    fold = _fold(text)
    if re.search(r"\b(which|what)\s+months?\b|(?:^|\s)(?:اي|أي|ايش|وش|انهي)\s+(?:شهر|الشهور|الاشهر)", fold):
        return "month"  # "which month sells best": the calendar month, every year together
    dim = share_dim(text)
    if dim:
        return dim
    m = _BY_EXPLICIT.search(fold)
    if m and _BY_WORD.get(m.group(1)):
        return _BY_WORD[m.group(1)]
    for words, dim in (
        (("pattern", "patterns", "نمط", "الانماط", "انماط", "النمط"), "pattern"),
        (("category", "categories", "فئه", "الفئات", "فئات", "الفئه"), "category"),
        (("digit", "digits", "length", "خانات", "الخانات", "خانه"), "digits"),
        (("live or electronic", "live vs electronic", "live and electronic", "live and online", "online and live", "electronic and live", "live or online", "channel", "online or live", "حضوري", "الكتروني", "طريقة البيع", "طريقه البيع"), "channel"),
        (("kind", "kinds", "type", "types", "نوع", "الانواع", "انواع", "النوع"), "kind"),
    ):
        if any(re.search(rf"(?<![a-zء-ي]){re.escape(_fold(w))}(?![a-zء-ي])", fold) for w in words):
            return dim
    return None


_INSTEAD = re.compile(r"\s(?:instead of|rather than|not|بدل|بدلا من|بدال|مو|مش)\s")


def parse_chart_metric(text: str) -> str | None:
    """The measure asked for. In "money instead of count" / "بالمبالغ بدل العدد" only the first half counts."""
    fold = _fold(text)
    head = _INSTEAD.split(f" {fold} ", maxsplit=1)
    if len(head) > 1:
        picked = _metric_in(head[0])
        if picked:
            return picked
    return _metric_in(fold)


# What a plate goes for is a price: "sells for the most", "highest price", "most expensive", "بأعلى سعر", "أغلى".
_AVG_WORDS = (
    "average", " avg", "mean price", "متوسط", "معدل", "sells for", "sell for", "sold for", "selling for", "go for", "goes for",
    "went for", "highest price", "higher price", "top price", "best price", "most expensive", "priciest", "pricier", "expensive",
    "per plate", "اعلي سعر", "اعلى سعر", "باعلى سعر", "باعلي سعر", "اغلى", "اغلي", "سعر اعلى", "سعرها اعلى",
)
# How often it sells: "sells the most", "best selling", "most popular", "الأكثر مبيعاً", "ينباع أكثر".
_COUNT_SOFT = (
    "sells the most", "sell the most", "sold the most", "most sales", "most sold", "most popular", "best selling", "best-selling",
    "sells best", "sell best", "most often", "most frequently", "الاكثر مبيعا", "ينباع اكثر", "تنباع اكثر", "يتباع اكثر",
    "اكثر شي ينباع", "اكثر مبيعا", "افضل مبيعا", "احسن مبيعا",
)
# "now", "trending", "these days": the last twelve months (the pulse), not every year on file.
_RECENT = re.compile(
    r"\b(?:now|right now|trending|hot|hottest|these days|lately|currently|recently|at the moment)\b|الحين|الحين|هالايام|حاليا|هالفتره|الفتره الاخيره|مؤخرا|ترند"
)


def _metric_in(fold: str) -> str | None:
    if any(p in fold for p in _AVG_WORDS):
        return "avg"
    if any(p in fold for p in ("how many", "number of sales", "count", "volume", "كم عدد", "عدد المبيعات", "عدد", "كم لوحه", "كم لوحة", "كم عمليه", "كم مره")):
        return "n"
    if any(p in fold for p in ("money", "revenue", "value", "aed", "dirham", "total", "المبالغ", "الفلوس", "درهم", "قيمة", "المجموع")):
        return "aed"
    if any(p in fold for p in _COUNT_SOFT):
        return "n"
    return None


def parse_trend_by(text: str) -> str:
    fold = _fold(text)
    return "year" if any(_fold(p) in fold for p in _TREND_YEARLY) else "month"


def parse_data_question(text: str) -> str | None:
    """Question shapes answered from data in one sentence, no LLM.

    ask_typical: "typical price for 3-digit classic", "كم المعتاد للخصوصي ٤ خانات"
    ask_total: "how much did they sell in 2025", "كم باعوا في 2025"
    ask_biggest_auction: "which auction was biggest", "اكبر مزاد"
    """
    fold = _fold(text)
    if any(_fold(p) in fold for p in _PULSE_CUES) and (not _BREAKDOWN_WHICH.search(fold) or _RECENT.search(fold)):
        # "which month / pattern sells best" names its split: a breakdown, below. "which pattern is trending" is now.
        return "ask_pulse"
    if any(_fold(p) in fold for p in _META_CUES):
        return "ask_meta"
    if _LATEST_AUCTION.search(fold):
        return "ask_latest_auction"
    if _COUNT_AUCTIONS.search(fold):
        return "ask_auction_count"
    if any(_fold(p) in fold for p in _BIGGEST_CUES):
        return "ask_biggest_auction"
    if parse_chart_by(text) == "month" and not _DEFINING.search(fold):
        return "ask_breakdown"
    if wants_top(text) and re.search(r"\bauctions\b|المزادات|مزادات", fold) and not parse_auction_no(text):
        return "ask_biggest_auction"  # "top 3 auctions by money" ranks auctions, not single sales
    if wants_top(text):
        return "ask_top"
    if wants_breakdown(text):
        if re.search(r"\bmonthly\b|\bper month\b|\beach month\b|\bby month\b|شهري|كل شهر|حسب الشهر|\byearly\b|\bper year\b|\bby year\b|سنوي", fold) and not parse_chart_by_explicit(text):
            return "ask_trend"  # "monthly breakdown" is a timeline
        return "ask_breakdown"
    if wants_trend(text):
        return "ask_trend"
    if any(_fold(p) in fold for p in _TOTAL_CUES):
        return "ask_total"
    if any(_fold(p) in fold for p in _TYPICAL_CUES):
        q = parse_plate_q(text)
        digits = parse_digits(text)
        cat = parse_category(text)
        if q is not None and (str(digits) == q or str(cat) == q):
            q = None
        if q is None:
            return "ask_typical"
    return None


# "ما انباعت", "باقية", "not sold yet", "still left": unsold, even though the sold word is in there
_NOT_SOLD = re.compile(
    r"(?<![\u0621-\u064a])(?:ما|مو|مب|لم|ماا)\s*(?:انباع|انباعت|تباعت|اتباعت|بيعت|تنباع|انبعات)|باقيه|باقين|باقي\b|متبقيه|المتبقي"
    r"|\bnot\s+(?:yet\s+)?sold\b|\bnever\s+sold\b|\bhaven'?t\s+sold\b|\bstill\s+(?:left|available|unsold)\b|\bleft\s+to\s+sell\b"
)


def parse_intent(text: str, tab: str | None = None) -> str | None:
    """`tab` is the screen the user is looking at; it settles otherwise ambiguous asks."""
    fold = _fold(text)
    prefs = parse_prefs_intent(text)
    if prefs:
        return prefs
    if wants_export(text):
        return "export"
    if parse_wizard_step(text):
        return "wizard_step"
    if two_of_a_kind(text, tab):
        return "ask_breakdown"  # "repdigits vs palindromes", "المتماثل ولا الطردي العكسي اغلى": one split shows both
    if is_compare(text) and not wants_start_strategy(text):
        return "compare"
    if is_definition_question(text):
        return None  # the guide explains it; a pattern word here is not a filter
    # A question about numbers is answered in text on any screen, Compare included.
    data_q = parse_data_question(text)
    if data_q:
        return data_q
    # Ownership is a workflow tab, not Estimate and not a sold-book lookup.
    if parse_tab(text) in ("own", "books", "odesk"):
        return None
    if tab == "compare" and parse_compare(text):
        return "compare"
    if parse_amount(text) and any(p in fold for p in ("target", "مستهدف", "million", "مليون", "dirham", "درهم")):
        if not (any(parse_price_range(text)) and not re.search(r"\btargets?\b|مستهدف|هدف", fold)):
            return None  # an amount with "million" is a lot-list target, unless it is a price band ("sold for over 1 million")
    section_now = parse_section(text)
    targetish = section_now == "target_aed" or any(
        p in fold for p in ("المستهدف", "target sales", "target sale")
    )
    countish = any(
        p in fold
        for p in (
            "how many",
            "how many are",
            "كم sold",
            "كم بيع",
            "كم انباع",
            "كم انباعت",
            "كم مبيعات",
            "كم عدد",
            "كم لوح",
            "كم مبيع",
            "كم منها",
            "عدد اللوح",
            "عدد المباع",
        )
    )
    if not countish and re.match(r"^\s*كم\s", fold) and not re.search(r"سعر|تسوى|يسوى|تسوا|قيمه|تقدير|بكم|كم ب", fold):
        # "كم <pattern / kind / length> انباع" / "كم ... غير مباع": a count with the slice in the middle
        countish = bool(re.search(r"انباع|انباعت|اتباعت|تباعت|بيعت|مباع|المباعه|مبيعات|باقي|متبقي", fold))
    sold_now = any(_fold(p) in fold for p in ("sold", "انباعت", "انباع", "اتباعت", "تباعت", "بيعت", "المباعه")) and not _NOT_SOLD.search(fold)
    if section_now == "n_lots" and tab not in ("available", "book") and not sold_now and not _NOT_SOLD.search(fold):
        countish = False  # "كم لوحة" on the home screen is the auction list size, unless it says "sold"
    unsoldish = any(_fold(p) in fold for p in ("unsold", "غير مباع", "غير المباع", "available", "المخزون")) or bool(_NOT_SOLD.search(fold))
    soldish = (
        any(_fold(p) in fold for p in ("past sales", "sold", "البيوع", "المبيعات", "past sale", "انباعت", "انباع", "اتباعت", "تباعت", "بيعت"))
        or ("المباع" in fold and "غير" not in fold)
    ) and not unsoldish and not targetish
    estimateish = any(
        _fold(p) in fold
        for p in ("estimate", "value this", "value ", "قدّر", "قدر ", "قدر السعر", "سعر اللوح", "تقدر")
    )
    valuing = any(
        p in fold
        for p in (
            "worth",
            "how much is",
            "how much for",
            "how much would",
            "how much will",
            "go for",
            "fetch",
            "sell for",
            "price check",
            "check the price",
            "check price",
            "value of",
            "قيمه اللوح",
            "price of",
            "price for",
            "value this",
            "كم تساوي",
            "كم سعر",
            "سعر اللوح",
            "بكم",
            "كم تجيب",
            "كم راح تجيب",
            "كم بتجيب",
            "كم تسوى",
            "كم تسوي",
            "وش سعر",
            "شو سعر",
            "قد ايش",
            "تخمين",
            "شحال",
            "بشحال",
        )
    )
    auction_hit = parse_auction_no(text) is not None  # "auction 80"; "an auction of 50 plates" is a list size
    wantish = any(
        p in fold
        for p in (
            "i want",
            "want to",
            "i'd like",
            "ابي",
            "أريد",
            "اريد",
            "ارغب",
            "اود",
            "ابغى",
            "ودي",
            "بغيت",
            "ابيك",
            "خلينا نعمل",
            "خلنا نسوي",
            "استراتيج",
            "خطوات",
            "استعداد المزاد",
        )
    )
    showish = any(
        p in fold
        for p in (
            "show me",
            "show ",
            "see ",
            "find ",
            "search ",
            "display ",
            "pull up",
            "bring up",
            "let me see",
            "اعرض",
            "ابحث",
            "ورني",
            "وريني",
            "ورنا",
            "عطني",
            "عطنا",
            "طلع لي",
            "خلنا نشوف",
            "خلني اشوف",
            "نشوف",
            "اشوف",
            "شوف",
            "دور على",
            "دور لي",
            "دور ",
        )
    )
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
    marketish = any(p in fold for p in ("market", "analysis", "السوق", "التحليل", "chart", "الرسم", "trend line", "overview"))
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
    use_refine = refineish and tab in ("available", "book", "market", "value", "compare") and _has_screen_lookup(text, tab)
    price_lo, price_hi = parse_price_range(text)
    if (price_lo or price_hi) and not unsoldish and tab != "pattern" and (
        countish
        or soldish
        or re.search(r"\bhow many\b|\bsales?\b|\bsold\b|\bwent for\b|\bgo(?:es)? for\b|\bfetch(?:ed)?\b|انباع|بيع|مبيعات|^\s*كم\s", fold)
    ):
        # "how many sold for over 1 million", "how many plates went for more than 3 million", "كم انباع بأكثر من مليون":
        # a count of the sales in that price band (only sales have prices; a chart of them is read before this)
        return "count_sold"
    metric_now = parse_market_metric(text)
    if metric_now and (
        tab == "market"
        or marketish
        or any(_fold(p) in fold for p in ("بدل المال", "instead of money", "الرسم", "chart"))
    ):
        if not any(_fold(p) in fold for p in ("past sales", "past sale", "البيوع السابقه", "المبيعات السابقه")):
            return "market_filter"
    if countish and unsoldish:
        return "count_unsold"
    if countish and soldish:
        return "count_sold"
    if countish and tab == "available" and not any(p in fold for p in ("sell", "بيع", "نبيع")):
        return "count_unsold"
    if countish and tab == "book" and not any(p in fold for p in ("sell", "بيع", "نبيع")):
        return "count_sold"
    if parse_plate_q(text) and re.search(
        r"\b(?:did|has|have|was|were)\b.{0,30}\bsell\b|\bsold\s+(?:for|at)\b|\bwent\s+for\b|بكم\s+(?:انباعت|انباع|بيعت|تباعت)|(?:انباعت|بيعت)\s+بكم|"
        r"اخر سعر|سعر البيع السابق|سعر بيعها|اخر مره انباعت|اخر بيع",
        fold,
    ):
        return "search_sold"
    if parse_plate_q(text) and (estimateish or valuing):
        if parse_lots(text) is not None and any(p in fold for p in ("plates", "plate", "لوحة", "لوحات", "lot", "lots")):
            return None
        digits_now = parse_digits(text)
        q_now = parse_plate_q(text)
        if digits_now is not None and (q_now is None or q_now == str(digits_now)):
            return "ask_typical"
        return "estimate"
    if tab == "value" and parse_plate_q(text):
        return "estimate"
    # On Estimate, a month or date is the buy date ("if I buy it in October"), not the wizard.
    if (
        tab == "value"
        and parse_buy_date(text)
        and not wantish
        and not _mentions_auction_date(fold)
        and parse_amount(text) is None
        and parse_lots(text) is None
    ):
        return "estimate"
    if (estimateish or valuing) and parse_buy_date(text) and not _mentions_auction_date(fold):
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
    if auction_hit and "strateg" not in fold and "استراتيج" not in fold and "خطوات" not in fold and "استعداد" not in fold:
        return "search_sold"
    if unsoldish:
        return "search_unsold"
    if soldish:
        return "search_sold"
    if (showish or ((filterish or use_refine) and not wantish)):
        # Strategy values ("20 plates", "60 million", a full date) belong to the wizard.
        if parse_lots(text) is not None or parse_amount(text) is not None or parse_kind_mix(text):
            return None
        if parse_date(text, None):
            return None
        # They named Auction strategy / استعداد المزاد: open that wizard, do not search Unsold.
        if parse_tab(text) == "pattern" or wants_start_strategy(text):
            return None
        # "find 777" on Market is a plate lookup, not a chart filter.
        if (
            parse_plate_q(text)
            and tab in ("market", "pattern", None)
            and not soldish
            and parse_digits(text) is None
            and parse_year(text, tab) is None
        ):
            return "search_unsold"
        # No tab named: keep the user on the screen they are already looking at.
        if tab == "book":
            return "search_sold"
        if tab == "market":
            return "market_filter"
        if tab == "value":
            return "estimate"
        if tab == "compare":
            return "compare"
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
        if any(_fold(p) in fold for p in ("this year", "هذه السنة", "هذي السنة", "السنة دي", "العام الحالي", "هالسنة", "هالسنه", "السنه الحاليه")):
            return str(date.today().year)
        if any(_fold(p) in fold for p in ("last year", "السنة الماضية", "السنه الماضيه", "العام الماضي", "السنة اللي طافت", "السنة اللي فاتت", "السنة اللي راحت")):
            return str(date.today().year - 1)
        if any(_fold(p) in fold for p in ("all years", "كل السنوات", "كل السنين")):
            return "all"
    return None


def parse_month_no(text: str) -> int | None:
    """Whole words only, so 'market' is not read as March."""
    fold = _fold(text)
    for name, mo in sorted(MONTHS.items(), key=lambda kv: -len(kv[0])):
        nf = _fold(name)
        if not re.search(rf"(?<![{_WB}]){re.escape(nf)}(?![{_WB}])", fold):
            continue
        if nf == "may" and not re.search(r"\d|month|شهر", fold):
            continue  # "may" is usually the verb
        return mo
    return None


def parse_sort(text: str) -> str | None:
    fold = _fold(text)
    comparing = any(_fold(c) in f" {fold} " for c in COMPARE_CUES)
    if comparing and any(_fold(p) in fold for p in ("auction", "مزاد", "مزادين")):
        return None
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
        "من الاغلى",
        "من الأغلى",
        "من الاعلي",
        "الاعلي سعرا",
        "الاعلى سعرا",
        "الاعلي سعرا",
        "مرتبه من الاعلي",
        "مرتبة من الأعلى",
        "by price",
        "sorted by price",
        "sort by price",
        "price order",
        "order by price",
        "حسب السعر",
        "بالسعر",
    )
    newest = ("newest", "most recent", "الاحدث", "احدث", "الاخيره", "من الاحدث", "من الأحدث")
    if any(_fold(p) in fold for p in price):
        return "price"
    if any(_fold(p) in fold for p in newest):
        return "date"
    if any(_fold(p) in fold for p in ("latest", "recent")) and not comparing:
        return "date"
    return None


def parse_channel(text: str) -> str | None:
    fold = _fold(text)
    if any(p in fold for p in ("electronic", "online", "الكتروني", "اونلاين", "عبر الانترنت")):
        return "electronic"
    if any(p in fold for p in ("live", "in the room", "حضوري", "في القاعه", "بالقاعه", "القاعه", "قاعه", "المزاد الحي")):
        return "live"
    return None


def parse_sold_pattern(text: str) -> str | None:
    """Past sales supports a single pattern filter."""
    pats = parse_patterns(text) or []
    for p in pats:
        if p in SOLD_PATTERNS:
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
    if not (
        any(p in fold for p in ("group", "break down", "breakdown", "split by", "by ", "حسب", "تجميع", "categories", "الفئات"))
        or _phrase_in(fold, "جمع")
    ):
        return None
        return None
    for group, words in _MARKET_GROUPS.items():
        if any(w in fold for w in words):
            return group
    return None


def parse_market_metric(text: str) -> str | None:
    fold = _fold(text)
    halves = _INSTEAD.split(f" {fold} ", maxsplit=1)
    if len(halves) > 1 and halves[0].strip():
        first = parse_market_metric(halves[0])
        if first:
            return first  # "show count not money", "اعرض العدد مو الفلوس"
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
    if (
        not past
        and any(
            p in fold
            for p in (
                "اعرض المبيعات",
                "ورني المبيعات",
                "وريني المبيعات",
                "بالعدد",
                "اعرض العدد",
                "ورني العدد",
                "وريني العدد",
            )
        )
        and "سابقه" not in fold
        and "سابقة" not in fold
    ):
        return "n"
    if any(p in fold for p in ("instead of money", "not money", "not the money", "بدل المال")):
        return "n"
    if any(p in fold for p in ("money", "aed", "dirham", "درهم", "revenue", "المال", "الدراهم", "القيمة", "القيمه", "بالفلوس")):
        return "aed"
    if re.search(r"\b(?:as|in|the|show)\s+value\b", fold) and "tab" not in fold and "estimat" not in fold and "valuat" not in fold:
        return "aed"
    return None


def _phrase_in(fold: str, phrase: str) -> bool:
    """Whole words/phrases only, so 'reset' does not hit 'preset' and 'clear' does not hit 'clearly'.

    Arabic may stick ال onto the first word: التقدير still matches تقدير. So may "to the", "with the",
    "and the": للمقارنه, بالمزاد, والمبيعات read as المقارنه, المزاد, المبيعات; للوحه as اللوحه.
    """
    nf = _fold(phrase)
    if not nf:
        return False
    if nf.startswith("ال") and len(nf) > 3:
        body = r"(?:ال|لل|بال|وال|ل(?=ل))" + re.escape(nf[2:])
    else:
        # a bare "to" / "with" (لغير المباعه, بتقدير) only on longer phrases, never on a short word
        body = (r"(?:ال|لل|بال|وال|ل|ب)?" if len(nf) >= 5 else r"(?:ال|لل|بال|وال|ل(?=ل))?") + re.escape(nf)
    return bool(re.search(rf"(?<![{_WB}]){body}(?![{_WB}])", fold))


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
        "زي ما كانت",
        "زي ما كان",
        "كما كانت",
        "مثل ما كانت",
        "الوضع الافتراضي",
        "امسح الفلاتر",
        "شيل الفلاتر",
        "بدون فلاتر",
        "صفر الفلاتر",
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
        "مسح التصفية",
        "مسح التصفيه",
        "امسح التصفية",
        "امسح التصفيه",
        "امسح الفلاتر",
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


_DARK = re.compile(
    r"\b(?:dark|night)\s*(?:mode|theme|look|ui|colou?rs?)\b|\b(?:go|make it|switch to|turn on)\s+dark\b|^\s*dark(?:\s+pl[sz]|\s+please)?\s*$"
    r"|الوضع الداكن|الوضع الليلي|الثيم الداكن|(?:^|\s)(?:داكن|ليلي|غامق|دارك)(?:\s|$)"
)
_LIGHT = re.compile(
    r"\b(?:light|day|white)\s*(?:mode|theme|look|ui|colou?rs?)\b|\b(?:go|make it|switch to|turn on)\s+light\b|^\s*light(?:\s+pl[sz]|\s+please)?\s*$"
    r"|الوضع الفاتح|الوضع النهاري|الثيم الفاتح|(?:^|\s)(?:فاتح|نهاري|لايت)(?:\s|$)"
)


def parse_theme(text: str) -> str | None:
    """The page look: 'dark mode pls', 'الوضع الداكن' -> night; 'light mode', 'فاتح' -> paper."""
    fold = _fold(text)
    dark, light = bool(_DARK.search(fold)), bool(_LIGHT.search(fold))
    if dark and not light:
        return "night"
    if light and not dark:
        return "paper"
    return None


def parse_language(text: str) -> str | None:
    """Explicit language switch only. 'in arabic', 'switch to english', 'بالعربي'."""
    fold = re.sub(r"[\u064b-\u0652]", "", _fold(text))  # drop tashkeel: حوّل -> حول
    wants = any(
        p in fold
        for p in ("switch", "change", "speak", "talk", "use ", " in ", "بالـ", "تحدث", "حول", "غير", "بال", "للانجليزي", "للعربي", "انجليزي من فضلك", "عربي من فضلك")
    )
    ar = any(p in fold for p in ("arabic", "عربي", "العربية", "بالعربي", "للعربي"))
    en = any(p in fold for p in ("english", "انجليزي", "إنجليزي", "الانجليزية", "بالانجليزي", "للانجليزي", "انقليزي"))
    if ar and not en:
        return "ar" if wants or fold.strip() in ("arabic", "عربي", "العربية") else None
    if en and not ar:
        return "en" if wants or fold.strip() in ("english", "انجليزي", "إنجليزي") else None
    return None


def buy_date_limits() -> dict[str, str]:
    """Estimate buy-by window: last year through two years ahead, same as the wizard picker."""
    y = date.today().year
    return {"date_min": f"{y - 1}-01-01", "date_max": f"{y + 2}-12-31"}


def _mentions_auction_date(fold: str) -> bool:
    return bool(re.search(r"\bauction\b", fold) and "date" in fold) or ("موعد المزاد" in fold) or ("تاريخ المزاد" in fold)


def parse_buy_date(text: str) -> str | None:
    """A buy-by date for Estimate. Full dates, or a month name (first of that month).

    "in October", "by October 2027", "next month", "اشتري في اكتوبر".
    """
    limits = buy_date_limits()
    full = parse_date(text, limits)
    if full:
        return full
    fold = _fold(text)
    today = date.today()
    if any(p in fold for p in ("next month", "الشهر القادم", "الشهر الجاي", "الشهر المقبل")):
        y, m = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
        return _valid_iso(y, m, 1, limits)
    if any(p in fold for p in ("next year", "السنة القادمة", "السنه القادمه", "السنة الجاية", "العام القادم", "العام المقبل")):
        return _valid_iso(today.year + 1, 1, 1, limits)
    mo = parse_month_no(text)
    if mo is None:
        return None
    ym = re.search(r"\b(20\d{2})\b", fold)
    if ym:
        return _valid_iso(int(ym.group(1)), mo, 1, limits)
    return _next_occurrence(mo, 1, limits)


_YEARS_OR = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)\s*(?:,\s*)?(?:or|ولا|او|أو|ام|أم)\s*(?:in\s+|في\s+)?(?<!\d)(?:19|20)\d\d(?!\d)")


_JOIN = re.compile(r"\s(?:vs\.?|versus|or|against|ولا|او|أو|مقابل|ضد)\s")
_KIND_RX = {
    "private": r"\bprivates?\b|خصوصي",
    "classic": r"\bclassics?\b|كلاسيك",
    "motorcycle": r"\bmotor ?(?:cycle|bike)s?\b|دراج",
}
_PRICEY = re.compile(r"more expensive|pricier|priciest|sells? for more|higher price|worth more|اغلى|اغلي|أغلى|اعلى سعر|سعره اعلى")


def two_of_a_kind(text: str, tab: str | None = None) -> dict[str, Any] | None:
    """Two patterns or two kinds set against each other: {"by": "pattern"|"kind", "metric": "avg"|None}.

    There is no per-side pattern on Compare, but one split by that dimension answers it, side by side.
    Years, auctions or channels in the same sentence leave it to Compare.
    """
    if tab == "pattern":
        return None  # on Auction strategy, "private and classic" is the list being built
    fold = _fold(text)
    if re.search(r"(?<!\d)(?:19|20)\d\d(?!\d).*(?<!\d)(?:19|20)\d\d(?!\d)", fold) or parse_auction_no(text):
        return None
    if re.search(r"\b\d+\s*(?:plates?|lots?|privates?|classics?|motorcycles?)\b|\d+\s*(?:لوحه|لوحة|لوحات|خصوصي|كلاسيك)", fold):
        return None  # "15 private, 10 classic": a lot split for the wizard
    if wants_start_strategy(text):
        return None
    if not (_JOIN.search(f" {fold} ") or is_compare_cue(fold)):
        return None
    pats = [p for p in (parse_patterns(text) or []) if p in SOLD_PATTERNS]
    kinds = [k for k, rx in _KIND_RX.items() if re.search(rx, fold)]
    by = "pattern" if len(set(pats)) >= 2 else "kind" if len(set(kinds)) >= 2 else None
    if not by:
        return None
    if by == "pattern":
        keys = list(dict.fromkeys(pats))[:2]
    else:
        keys = sorted(set(kinds), key=lambda k: re.search(_KIND_RX[k], fold).start())[:2]
    return {"by": by, "metric": "avg" if _PRICEY.search(fold) else None, "keys": keys}


def is_compare_cue(fold: str) -> bool:
    return any(_fold(c) in f" {fold} " for c in COMPARE_CUES)


def is_compare(text: str) -> bool:
    fold = f" {_fold(text)} "
    if _YEARS_OR.search(fold):
        return True  # "better in 2024 or 2025": a year against a year
    return any(_fold(c) in fold for c in COMPARE_CUES)


def parse_compare_side_name(text: str) -> str | None:
    """Which side a follow-up targets on the Compare screen."""
    fold = _fold(text)
    if any(p in fold for p in ("side a", "left side", "the left", "first side", "first one", "الاول", "الاولى", "اليسار", "الجهة الاولى", "الطرف الاول")):
        return "a"
    if any(p in fold for p in ("side b", "right side", "the right", "second side", "second one", "the other", "الثاني", "الثانية", "الثانيه", "اليمين", "الاخر", "الآخر", "الطرف الثاني")):
        return "b"
    return None


def parse_compare(text: str) -> dict[str, Any] | None:
    """Two sides from one sentence. Years, auction numbers, or channels.

    Returns {"years": [a, b]} | {"auctions": [a, b], "year": y | None} | {"channels": [a, b]}
    plus any single-side hints, or None when nothing pairs up.
    """
    fold = _fold(text)
    out: dict[str, Any] = {}
    today = date.today()

    if re.search(r"(latest|last|most recent|newest)\s+(two|2)\s+auctions?", fold) or any(
        p in fold for p in ("اخر مزادين", "آخر مزادين", "اخر مزادان", "احدث مزادين", "اخر 2 مزاد")
    ):
        out["latest_two"] = True
    if (
        re.search(r"\b(swap|flip|reverse|switch)\b.*\b(sides?|them|it)\b", fold)
        or fold.strip() in ("swap", "flip", "swap sides", "بدله", "بدلهم", "بدلها", "اعكس", "اعكسهم", "عكس", "بدل")
        or any(p in fold for p in ("بدل الطرفين", "بدّل الطرفين", "اعكس", "عكس الطرفين", "بدل الجهتين", "بدل الاطراف", "اقلبهم"))
    ):
        out["swap"] = True
    if any(p in fold for p in ("this length", "same length", "this digit", "هذا الطول", "نفس الطول", "نفس الخانات")):
        out["same_length"] = True

    # Channels: live vs electronic, in either order.
    elec = bool(re.search(r"electronic|online|الكتروني|اونلاين", fold))
    live = bool(re.search(r"\blive\b|in the room|حضوري|بالقاعه|في القاعه", fold))
    if elec and live:
        e_pos = re.search(r"electronic|online|الكتروني|اونلاين", fold).start()
        l_pos = re.search(r"\blive\b|in the room|حضوري|بالقاعه|في القاعه", fold).start()
        out["channels"] = ["live", "electronic"] if l_pos < e_pos else ["electronic", "live"]

    # Auction numbers: "auction 70 vs 71", "auctions 70 and 71", "مزاد 70 و 71".
    m = re.search(
        r"(?:auctions?|مزاد|مزادات|المزاد)\s*#?\s*(\d{1,4})\s*(?:vs\.?|versus|and|against|to|with|&|,|مقابل|مع|ويا|و|ضد)\s*(?:auction|مزاد|المزاد)?\s*#?\s*(\d{1,4})",
        fold,
    )
    if m:
        out["auctions"] = [int(m.group(1)), int(m.group(2))]
    else:
        hits = re.findall(r"(?:auction|مزاد|المزاد)\s*#?\s*(\d{1,4})\b", fold)
        if len(hits) >= 2:
            out["auctions"] = [int(hits[0]), int(hits[1])]
        elif len(hits) == 1:
            out["auction"] = int(hits[0])

    # Years: two 4-digit years, or this/last year words.
    years = [int(y) for y in re.findall(r"\b(19\d{2}|20\d{2})\b", fold)]
    words: list[tuple[int, int]] = []
    for phrase, off in (
        ("this year", 0),
        ("current year", 0),
        ("هذه السنه", 0),
        ("هذي السنه", 0),
        ("السنه الحاليه", 0),
        ("العام الحالي", 0),
        ("هالسنه", 0),
        ("هالعام", 0),
        ("last year", -1),
        ("previous year", -1),
        ("السنه الماضيه", -1),
        ("العام الماضي", -1),
        ("السنه اللي قبل", -1),
        ("السنه اللي طافت", -1),
        ("السنه اللي فاتت", -1),
        ("السنه اللي راحت", -1),
        ("السنه الي طافت", -1),
        ("العام اللي فات", -1),
    ):
        pf = _fold(phrase)
        for mm in re.finditer(re.escape(pf), fold):
            words.append((mm.start(), today.year + off))
    if words:
        # Merge positional order of word-years and digit-years.
        pos_years = [(mm.start(), int(mm.group(1))) for mm in re.finditer(r"\b(19\d{2}|20\d{2})\b", fold)]
        merged = sorted(pos_years + words, key=lambda p: p[0])
        years = [y for _, y in merged]
    if "auctions" in out and len(years) == 1:
        out["year"] = years[0]
    elif len(years) >= 2 and "auctions" not in out:
        out["years"] = [years[0], years[1]]
    elif len(years) == 1 and "auctions" not in out:
        out["year"] = years[0]

    if not out:
        return None
    return out


def parse_prefs_intent(text: str) -> str | None:
    fold = _fold(text)
    if any(_fold(p) in fold for p in PREFS_CLEAR_PHRASES):
        return "prefs_clear"
    if any(_fold(p) in fold for p in PREFS_SHOW_PHRASES):
        return "prefs_show"
    if any(_fold(p) in fold for p in PREFS_SAVE_PHRASES):
        return "prefs_save"
    if any(_fold(p) in fold for p in PREFS_APPLY_PHRASES):
        return "prefs_apply"
    return None


def extract_entities(text: str, ui_state: dict[str, Any] | None = None) -> dict[str, Any]:
    limits = None
    if ui_state and isinstance(ui_state.get("strategy"), dict):
        limits = ui_state["strategy"].get("limits")
    raw = text or ""
    fold = _fold(raw)
    amount = parse_amount(raw)
    price_min, price_max = parse_price_range(raw)
    if (price_min or price_max) and not re.search(r"\btargets?\b|\bgoal\b|مستهدف|المستهدف|هدف", fold):
        amount = None  # "sold for over 1 million" is a price floor, not a lot-list target
    lots = parse_lots(raw)
    if lots is not None and (price_min or price_max) and re.search(
        rf"(?<!\d){lots}(?:[.,]\d+)?\s*(?:k|m|mn|million|thousand|الف|الاف|مليون)", fold
    ):
        lots = None  # the 1 in "over 1 million" is part of a price, not a list of one plate
    if lots is not None and amount is not None and lots == amount:
        lots = None
    kind_count = re.search(r"(?<![\d.,])\d{1,3}\s*(?:privates?|classics?|motor ?(?:cycle|bike)s?|خصوصي|كلاسيك|دراج)", fold)
    if lots is not None and lots > 80 and "plate" not in fold and "لوحة" not in fold and "لوحه" not in fold and "lot" not in fold and not kind_count:
        lots = None  # a stray big number is not a list size; "120 privates" is
    digits = parse_digits(raw)
    if lots is not None and digits is not None and lots == digits:
        if any(p in fold for p in ("digit", "خانة", "خانه", "خانات", "ارقام", "أرقام")):
            lots = None
    category = parse_category(raw)
    auction = parse_auction_no(raw)
    mix = parse_kind_mix(raw)
    q = parse_plate_q(raw)
    wizard_step = parse_wizard_step(raw, ui_state)
    if wizard_step is not None:
        q = None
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
    if (
        amount is not None
        and q is not None
        and str(amount) == str(q)
        and current_tab in ("available", "book", "value")
        and not re.search(r"aed|dirham|درهم|million|مليون|target|مستهدف|thousand|الف|\bk\b", fold)
    ):
        amount = None  # "try 12345" on a plate page is the plate field
    if lots is None and current_tab == "pattern" and not tab:
        miss = strat.get("missing") or []
        waiting_lots = "n_lots" in miss or (
            strat.get("kind") in ("private", "classic", "motorcycle") and not strat.get("lots_committed")
        )
        if waiting_lots:
            loose = words_to_digits(fold).strip()
            m_lots = re.fullmatch(r"(\d{1,3})", loose)
            if m_lots:
                n_loose = int(m_lots.group(1))
                if MIN_LOTS <= n_loose <= MAX_LOTS:
                    lots = n_loose
                    if q == str(lots):
                        q = None
    year = parse_year(raw, tab or current_tab)
    if q is not None and year == q:
        named_plate = re.search(rf"(?:plate|لوحة|لوحه)\s*(?:number|no\.?|#|رقم)?\s*{re.escape(q)}(?!\d)", fold)
        if named_plate:
            year = None  # "what would plate 2020 sell for"
        else:
            q = None
    if not tab and wants_start_strategy(raw):
        tab = "pattern"
    intent = parse_intent(raw, tab or current_tab)
    if intent in ("ask_top", "ask_biggest_auction"):
        top_n = _TOP_N.search(fold)
        n_top = (top_n.group(1) or top_n.group(2)) if top_n else None
        if n_top and lots is not None and str(lots) == n_top:
            lots = None
        if n_top and q == n_top:
            q = None
    compare = parse_compare(raw) if (intent == "compare" or (tab or current_tab) == "compare") else None
    if compare and compare.get("years") and q and q in {str(y) for y in compare["years"]}:
        q = None
    if compare and compare.get("auctions"):
        auction = None
        if q and int(q) in compare["auctions"]:
            q = None
    if intent == "compare" and year and compare and (compare.get("years") or compare.get("year") is not None):
        year = None
    here = tab or current_tab
    month = parse_month_no(raw)
    # "last month" on Market / Past sales is a year + month filter.
    rel = parse_relative_month(raw) if month is None and here in ("market", "book") else None
    if rel:
        year = year or str(rel[0])
        month = rel[1]
    if month and not year and here in ("market", "book") and not parse_buy_date(raw):
        shown_m = (ui_state or {}).get("market") if here == "market" else (ui_state or {}).get("book")
        shown_m = shown_m if isinstance(shown_m, dict) else {}
        shown_y = shown_m.get("year")
        if shown_y not in (None, "", "all"):
            year = str(shown_y)
        else:
            # "show december" with every year on screen: the latest December on file, never one still to come
            end_y, end_m = date.today().year, date.today().month
            try:
                from .charts_data import data_end_month

                end_y, end_m = data_end_month()
            except Exception:
                pass
            year = str(end_y if month <= end_m else end_y - 1)
    # "one more digit" / "خانة أقل" step from the digits already on screen.
    step = parse_digit_step(raw)
    if digits is None and step:
        shown_key = {"market": "market", "available": "unsold", "book": "book", "compare": "compare"}.get(here or "")
        shown = (ui_state or {}).get(shown_key) if shown_key else None
        cur = shown.get("digits") if isinstance(shown, dict) else None
        if isinstance(cur, int) and 1 <= cur <= 5:
            digits = min(5, max(1, cur + step))
    out: dict[str, Any] = {
        "kind": kind,
        "kind_mix": mix,
        "patterns": parse_patterns(raw),
        "amount_aed": amount,
        "price_min": price_min,
        "price_max": price_max,
        "n_lots": lots,
        "date": parse_date(raw, limits, relative=here not in ("market", "book")),
        "buy_date": parse_buy_date(raw),
        "compare": compare,
        "compare_side": parse_compare_side_name(raw),
        "q": q,
        "digits": digits,
        "category": category,
        "auction": auction,
        "year": year,
        "sort": parse_sort(raw),
        "channel": parse_channel(raw),
        "sold_pattern": parse_sold_pattern(raw),
        "month": month,
        "group_by": parse_market_group(raw),
        "metric": parse_market_metric(raw),
        "tab": tab,
        "current_tab": current_tab,
        "reset": wants_reset(raw),
        "set_lang": parse_language(raw),
        "set_theme": parse_theme(raw),
        "intent": intent,
        "contains": contains,
        "yes": is_yes(raw),
        "no": is_no(raw),
        "change": is_change(raw),
        "section": parse_section(raw),
        "proceed": is_proceed(raw),
        "smalltalk": is_smalltalk(raw),
        "wizard_step": wizard_step,
        "own_topic": parse_own_topic(raw),
        "normalized_text": ascii_digits(raw),
    }
    bind_screen_intent(out, raw)
    return out


SCREEN_INTENT = {
    "available": "search_unsold",
    "book": "search_sold",
    "market": "market_filter",
    "value": "estimate",
    "compare": "compare",
}

# Market is the home screen: a bare kind still starts Auction strategy.
# Kind on Unsold / Past sales / Estimate updates that view.
_SCREEN_FIELDS = {
    "available": ("q", "digits", "kind", "sold_pattern", "category", "reset"),
    "book": ("q", "digits", "kind", "year", "month", "channel", "sold_pattern", "category", "auction", "sort", "reset"),
    "market": ("digits", "year", "month", "channel", "sold_pattern", "category", "group_by", "metric", "reset"),
    "value": ("q", "kind", "category", "buy_date"),
    "compare": ("compare", "year", "channel", "auction", "digits", "kind", "sold_pattern"),
}


def bind_screen_intent(entities: dict[str, Any], text: str) -> None:
    """On a data screen, a kind / number / year / etc. updates that view, not the wizard."""
    if entities.get("intent") or entities.get("smalltalk"):
        return
    here = entities.get("tab") or entities.get("current_tab")
    if here not in SCREEN_INTENT:
        return
    fold = _fold(text)
    if is_definition_question(text):
        return  # "وش يعني الطردي العكسي" asks what it is, it does not filter the screen
    if entities.get("n_lots") or entities.get("amount_aed") or entities.get("kind_mix"):
        return
    if entities.get("date") and not (here == "value" and not _mentions_auction_date(fold)):
        return
    if entities.get("proceed") or wants_start_strategy(text):
        return
    if any(p in fold for p in ("sell", "selling", "auction list", "بيع", "نبيع", "ابيع", "استراتيج", "خطوات", "استعداد")):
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
