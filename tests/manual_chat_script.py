"""Manual EN/AR script for the live server: 20 sentences per language, every tab and action.

Run the server first (py -3.11 -m uvicorn app:app --port 8766), then:
    py -3.11 -m tests.manual_chat_script            # prints each reply and the actions
    py -3.11 -m tests.manual_chat_script --lang ar  # one language only

Read the transcript in the browser too: this file is the checklist for the recorded demo.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request

BASE = "http://127.0.0.1:8766"

MARKET = {"tab": "market", "market": {"plate_type": "private", "digits": 4, "year": "all", "group_by": "digits", "metric": "aed"}}
COMPARE = {"tab": "compare", "compare": {"a": {"year": 2025}, "b": {"year": 2024}, "plate_type": "all"}}
VALUE = {"tab": "value", "estimate": {"plate": "7777", "plate_type": "private", "category_id": 17}}
PREFS = {"tab": "market", "prefs": {"kind": "private", "digits": 4, "patterns": ["palindrome"], "budget_aed": 150000}}
UNSOLD = {"tab": "available", "unsold": {"plate_type": "private", "digits": 4}}

SCRIPT = {
    "en": [
        ("show me private 4 digit plates in market", MARKET),
        ("same but electronic", MARKET),
        ("one more digit", MARKET),
        ("show me last month", MARKET),
        ("how much did they sell in 2025", MARKET),
        ("what is the typical price for 3-digit classic", MARKET),
        ("which auction was biggest", MARKET),
        ("compare 2025 vs 2024", MARKET),
        ("live vs electronic", COMPARE),
        ("swap sides", COMPARE),
        ("only classic", COMPARE),
        ("estimate 7777 private category 17", MARKET),
        ("what would it go for in october", VALUE),
        ("remember I usually want private 4 digit palindromes under 150 thousand", MARKET),
        ("what are my preferences", PREFS),
        ("use my preferences", PREFS),
        ("unsold 5 digit classic", MARKET),
        ("how many unsold private 4 digit", UNSOLD),
        ("private 4 digit palindromes in market then compare 2025 vs 2024", MARKET),
        ("forget my preferences", PREFS),
    ],
    "ar": [
        ("ورني الخصوصي ٤ خانات في السوق", MARKET),
        ("نفس الشي بس إلكتروني", MARKET),
        ("زيد خانة", MARKET),
        ("الشهر الماضي", MARKET),
        ("كم باعوا في ٢٠٢٥", MARKET),
        ("كم المعتاد للكلاسيك ٣ خانات", MARKET),
        ("اكبر مزاد", MARKET),
        ("قارن 2025 مقابل 2024", MARKET),
        ("حضوري مقابل إلكتروني", COMPARE),
        ("بدله", COMPARE),
        ("الكلاسيك فقط", COMPARE),
        ("قدّر ٧٧٧٧ خصوصي فئة ١٧", MARKET),
        ("كم تجيب في أكتوبر", VALUE),
        ("تذكر اني عادة ابي خصوصي ٤ خانات متناظر", MARKET),
        ("شو تفضيلاتي", PREFS),
        ("استخدم تفضيلاتي", PREFS),
        ("غير المباعة كلاسيك ٥ خانات", MARKET),
        ("كم لوحة غير مباعة خصوصي ٤ خانات", UNSOLD),
        ("ورني الخصوصي ٤ خانات في السوق بعدين قارن 2025 مقابل 2024", MARKET),
        ("امسح تفضيلاتي", PREFS),
    ],
}


def ask(text: str, ui: dict, lang: str) -> dict:
    body = json.dumps({"messages": [{"role": "user", "content": text}], "ui_state": ui, "lang": lang}).encode("utf-8")
    req = urllib.request.Request(f"{BASE}/api/assistant/chat", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--lang", choices=["en", "ar"], default=None)
    args = p.parse_args()
    langs = [args.lang] if args.lang else ["en", "ar"]
    bad = 0
    for lang in langs:
        print(f"\n=== {lang.upper()} ===")
        for text, ui in SCRIPT[lang]:
            try:
                plan = ask(text, ui, lang)
            except Exception as exc:  # server down, model down
                print(f"!! {text}: {exc}")
                bad += 1
                continue
            names = [a.get("name") for a in plan.get("actions", [])]
            tools = [t.get("name") for t in (plan.get("tool_results") or [])]
            reply = (plan.get("reply") or plan.get("ask") or "").strip()
            flag = "" if (names or tools or reply) else "!! "
            if flag:
                bad += 1
            print(f"{flag}> {text}\n    actions={names} tools={tools}\n    reply={reply!r}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
