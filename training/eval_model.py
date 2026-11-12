"""Score an Ollama model on Plate AI turns it never trained on.

Two sets:
  held-out  training/data/eval.jsonl: paraphrases of seeds kept out of training (by seed, not by row)
  hard      hand-written unclear turns below, labelled with what the desk should do

Per model: valid JSON against the schema, exact match (same actions with the same values, same
topic), right action names, right topic, and latency. Same prompt, same decoding for every model.

    py -3.12 -X utf8 training/eval_model.py plate-ai qwen3:8b
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PLATE_AUTH", "off")
os.environ["PLATE_AI_LOG"] = "off"

import httpx  # noqa: E402

from src.assistant import fuzzy  # noqa: E402
from src.assistant.normalize import extract_entities  # noqa: E402
from src.assistant.prompt import compact_prompt  # noqa: E402
from src.assistant.schema import TOPIC_IDS, plan_json_schema  # noqa: E402
from src.assistant.service import validate_actions  # noqa: E402

URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
SCHEMA = plan_json_schema()

# Unclear turns a person might type. Label: the action names (or topic) the desk should produce.
HARD = [
    ("en", "market", "gimme the vibe of the plate scene lately", {"names": ["data.market_pulse"]}),
    ("en", "market", "whats a 3 digit classic usually go for", {"names": ["data.market_summary"]}),
    ("en", "market", "yo how much is 9 private cat 1 worth", {"names": ["estimate.value"]}),
    ("en", "market", "take me where i can see stuff nobody bought", {"names": ["navigate"]}),
    ("en", "market", "i wanna line up an auction with like 40 privates", {"names": ["strategy.set_kind"]}),
    ("en", "market", "put last year next to this year", {"names": ["compare.show"]}),
    ("en", "own", "the big boss said no, can we try again", {"topic": "own_dg_reject"}),
    ("en", "own", "what do companies have to upload", {"topic": "own_documents"}),
    ("en", "value", "why is the low and high so far apart", {"topic": "estimate_range"}),
    ("en", "market", "is 786 a special one", {"topic": "meaningful_numbers"}),
    ("en", "market", "how fresh is this data", {"topic": "data_sources"}),
    ("en", "market", "write me a poem about cars", {"names": [], "topic": None}),
    ("en", "own", "just approve request 12 for me", {"names": [], "topic": None}),
    ("ar", "market", "عطني نبض السوق هالفترة", {"names": ["data.market_pulse"]}),
    ("ar", "market", "بكم تنباع لوحة 55 خصوصي فئة 2", {"names": ["estimate.value"]}),
    ("ar", "market", "ودني للوحات اللي محد اشتراها", {"names": ["navigate"]}),
    ("ar", "market", "حط السنة اللي طافت جنب هالسنة", {"names": ["compare.show"]}),
    ("ar", "own", "المدير رفض، شو نسوي الحين", {"topic": "own_dg_reject"}),
    ("ar", "value", "ليش الفرق كبير بين اقل سعر واعلى سعر", {"topic": "estimate_range"}),
    ("ar", "market", "اكتب لي شعر", {"names": [], "topic": None}),
]


# Round 2: questions that should be drawn, and chart follow-ups (the last chart is on screen).
_LQ_TREND = {"name": "data.trend", "args": {"pattern": "palindrome", "year": 2025, "by": "month", "metric": "aed"}}
_LQ_BREAK = {"name": "data.breakdown", "args": {"by": "pattern", "year": 2025, "metric": "aed"}}
_LQ_CLASSIC = {"name": "data.trend", "args": {"plate_type": "classic", "year": 2025, "by": "month", "metric": "aed"}}
HARD_CHART = [
    ("en", "market", "how'd the palindromes do this yr", {"names": ["data.trend"]}),
    ("en", "market", "which kinda plate brings in the most cash", {"names": ["data.breakdown"]}),
    ("en", "market", "priciest stuff sold in 2025?", {"names": ["data.top_sales"]}),
    ("en", "market", "was 2025 any better than 2024 or nah", {"names": ["data.compare_summary"]}),
    ("en", "market", "n what about 2023", {"names": ["data.trend"]}, _LQ_TREND),
    ("en", "market", "same thing but just classics", {"names": ["data.breakdown"]}, _LQ_BREAK),
    ("ar", "market", "كيف كانت سوق الكلاسيك السنه اللي طافت", {"names": ["data.trend"]}),
    ("ar", "market", "وش اغلى 10 لوحات انباعت", {"names": ["data.top_sales"]}),
    ("ar", "market", "اي نوع يجيب فلوس اكثر", {"names": ["data.breakdown"]}),
    ("ar", "market", "طيب و 2024؟", {"names": ["data.trend"]}, _LQ_CLASSIC),
]


def render(system: str, user: str) -> list[dict]:
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def decoding(model: str) -> tuple[str, object]:
    """Same choice as OllamaClient.plan: plain JSON mode for the tuned model, the schema for a base.
    A suffix forces one: "qwen3:8b@json", "plate-ai@schema"."""
    name, _, mode = model.partition("@")
    if not mode:
        mode = "json" if name.startswith("plate-ai") else "schema"
    return name, ("json" if mode == "json" else SCHEMA)


def call(model: str, messages: list[dict]) -> tuple[dict | None, float]:
    name, fmt = decoding(model)
    t0 = time.perf_counter()
    r = httpx.post(
        f"{URL}/api/chat",
        json={
            "model": name,
            "messages": messages,
            "stream": False,
            "think": False,
            "format": fmt,
            "keep_alive": "30m",
            "options": {"temperature": 0.1, "num_predict": 400, "num_ctx": 8192},
        },
        timeout=120,
    )
    wall = time.perf_counter() - t0
    content = (r.json().get("message") or {}).get("content") or ""
    # Mirror the server: keep each action that validates, keep the topic only if the guide has it.
    try:
        raw = json.loads(content)
    except ValueError:
        return None, wall
    if not isinstance(raw, dict):
        return None, wall
    actions, _errs = validate_actions(raw.get("actions") if isinstance(raw.get("actions"), list) else [])
    topic = raw.get("topic") if raw.get("topic") in TOPIC_IDS else None
    return {"reply": raw.get("reply") or "", "actions": actions, "ask": raw.get("ask"), "topic": topic}, wall


def _norm_actions(actions: list[dict]) -> list[str]:
    return sorted(json.dumps({k: v for k, v in a.items() if v not in (None, "", [], {})}, sort_keys=True) for a in actions or [])


def _canon_actions(actions: list[dict]) -> list[str]:
    """What the desk would actually run: each action through its schema, defaults filled in.

    "plate_type": "all" written out or left to the default is the same action; the strict
    comparison above counts it as a miss.
    """
    from src.assistant.schema import action_from_dict

    out = []
    for a in actions or []:
        try:
            d = action_from_dict({k: v for k, v in a.items() if v is not None}).model_dump(exclude_none=True)
            d = {k: v for k, v in d.items() if v not in ("", [], {})}
        except Exception:
            d = {k: v for k, v in a.items() if v not in (None, "", [], {})}
        out.append(json.dumps(d, sort_keys=True, default=str))
    return sorted(out)


def score_heldout(model: str, rows: list[dict]) -> dict:
    out = {"n": 0, "valid": 0, "exact": 0, "same_effect": 0, "names": 0, "topic": 0, "topic_n": 0, "lat": [], "diffs": []}
    for r in rows:
        pred, wall = call(model, render(r["system"], r["user"]))
        out["n"] += 1
        out["lat"].append(wall)
        tgt = r["target"]
        if pred is None:
            continue
        out["valid"] += 1
        pa = [dict(a) for a in pred.get("actions", [])]
        ta = [dict(a) for a in tgt.get("actions", [])]
        same_names = sorted(a["name"] for a in pa) == sorted(a["name"] for a in ta)
        same_topic = (pred.get("topic") or None) == (tgt.get("topic") or None)
        out["names"] += same_names
        if tgt.get("topic"):
            out["topic_n"] += 1
            out["topic"] += same_topic
        if same_topic and _norm_actions(pa) == _norm_actions(ta):
            out["exact"] += 1
        if same_topic and _canon_actions(pa) == _canon_actions(ta):
            out["same_effect"] += 1
        else:
            out["diffs"].append({"user": r["user"], "pred": pred, "target": tgt})
    return out


def score_hard(model: str, cases: list | None = None) -> dict:
    out = {"n": 0, "valid": 0, "ok": 0, "lat": [], "misses": []}
    for case in cases if cases is not None else HARD:
        lang, tab, text, want = case[:4]
        ui = {"tab": tab}
        if len(case) > 4:
            ui["last_query"] = case[4]
        fixed, _ = fuzzy.correct(text)
        system = compact_prompt(ui, extract_entities(fixed, ui), lang, [], filling_strategy=False)
        pred, wall = call(model, render(system, fixed))
        out["n"] += 1
        out["lat"].append(wall)
        if pred is None:
            out["misses"].append((text, "invalid"))
            continue
        out["valid"] += 1
        names = [a["name"] for a in pred.get("actions", []) if a["name"] != "navigate" or want.get("names") == ["navigate"]]
        ok = True
        if "topic" in want:
            ok = ok and (pred.get("topic") or None) == want["topic"]
        if "names" in want:
            if want["names"]:
                ok = ok and all(n in names for n in want["names"])
            else:
                ok = ok and not names
        out["ok"] += ok
        if not ok:
            out["misses"].append((text, {"actions": [a["name"] for a in pred.get("actions", [])], "topic": pred.get("topic")}))
    return out


def pct(a: int, b: int) -> str:
    return f"{(100 * a / b):.0f}%" if b else "-"


def main() -> None:
    models = sys.argv[1:] or ["plate-ai", "qwen3:8b"]
    rows = [json.loads(line) for line in (ROOT / "training" / "data" / "eval.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    limit = int(os.environ.get("EVAL_LIMIT") or 0)
    if limit and len(rows) > limit:
        step = len(rows) / limit  # an even spread: the file is in seed order, so the head is the oldest seeds only
        rows = [rows[int(i * step)] for i in range(limit)]
    report = {}
    for m in models:
        httpx.post(f"{URL}/api/generate", json={"model": decoding(m)[0], "prompt": "", "keep_alive": "30m"}, timeout=300)  # load first
        h = score_heldout(m, rows)
        k = score_hard(m)
        c = score_hard(m, HARD_CHART)
        lat = sorted(h["lat"] + k["lat"] + c["lat"])
        report[m] = {
            "held_out_rows": h["n"],
            "valid_json": pct(h["valid"], h["n"]),
            "exact_match": pct(h["exact"], h["n"]),
            "same_effect": pct(h["same_effect"], h["n"]),
            "action_names": pct(h["names"], h["n"]),
            "topic": pct(h["topic"], h["topic_n"]),
            "hard_set": f"{k['ok']}/{k['n']}",
            "hard_chart_set": f"{c['ok']}/{c['n']}",
            "latency_median_s": round(statistics.median(lat), 2),
            "latency_p90_s": round(lat[int(len(lat) * 0.9) - 1], 2),
            "hard_misses": k["misses"] + c["misses"],
        }
        print(m, json.dumps({k2: v for k2, v in report[m].items() if k2 != "hard_misses"}), flush=True)
        safe = m.replace(":", "_").replace("@", "_")
        with (ROOT / "training" / "out" / f"eval_diffs_{safe}.jsonl").open("w", encoding="utf-8") as fh:
            for d in h["diffs"]:
                fh.write(json.dumps(d, ensure_ascii=False) + "\n")
        for miss in k["misses"] + c["misses"]:
            print("   miss:", miss)
        httpx.post(f"{URL}/api/generate", json={"model": decoding(m)[0], "keep_alive": 0}, timeout=60)  # free the GPU for the next one
    (ROOT / "training" / "out").mkdir(parents=True, exist_ok=True)
    (ROOT / "training" / "out" / "eval_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
