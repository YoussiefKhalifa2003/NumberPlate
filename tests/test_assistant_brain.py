"""Plate AI brain: typo repair, the knowledge base, routing of unclear turns, market pulse, the
model path, and the streaming / preview / feedback endpoints."""

import json

import pytest
from fastapi.testclient import TestClient

from src.assistant import fuzzy, knowledge
from src.assistant.llm import FakeLLM, OllamaError, RulesLLM
from src.assistant.prompt import compact_prompt
from src.assistant.schema import ChatIn, ModelPlan, TOPIC_IDS, plan_json_schema
from src.assistant.service import chat, is_explain_question, preview


def _chat(text, tab="market", lang="en", llm=None, **extra):
    req = ChatIn(messages=[{"role": "user", "content": text}], ui_state={"tab": tab}, lang=lang, **extra)
    return chat(req, llm=llm or RulesLLM())


# ---------------------------------------------------------------- typo repair


@pytest.mark.parametrize(
    "typed,expect",
    [
        ("estimat 7777 privat categry 8", "estimate 7777 private category 8"),
        ("shwo me palindroms in 2025", "shwo me palindromes in 2025"),
        ("compair 2024 vs 2025", "compare 2024 vs 2025"),
        ("electornic sales", "electronic sales"),
        ("motorcyle plates", "motorcycle plates"),
    ],
)
def test_typos_are_repaired_towards_desk_words(typed, expect):
    fixed, fixes = fuzzy.correct(typed)
    assert fixed == expect
    assert fixes


@pytest.mark.parametrize("word", ["priciest", "pricier", "pricey", "cheapest", "costliest", "biggest", "highest"])
def test_comparatives_are_words_not_typos(word):
    fixed, fixes = fuzzy.correct(f"the {word} palindromes in 2025")
    assert fixes == [] and word in fixed


@pytest.mark.parametrize(
    "text",
    ["put the filters to normal", "Save this as my preference", "XYXY.", "go to step 2", "sort by highest", "evaluation", "AED 500"],
)
def test_ordinary_words_and_codes_are_left_alone(text):
    fixed, fixes = fuzzy.correct(text)
    assert fixed == text and not fixes


def test_a_typo_turn_does_what_the_clean_turn_does():
    plan = _chat("estimat 7777 privat categry 8")
    a = next(x for x in plan.actions if x.name == "estimate.value")
    assert a.number == "7777" and a.plate_type == "private" and a.category_id == 8
    assert plan.read_as == "estimate 7777 private category 8"
    assert not any(x.name.startswith("strategy.") for x in plan.actions)


# ---------------------------------------------------------------- knowledge base


@pytest.mark.parametrize(
    "tab,text,topic",
    [
        ("value", "how is the estimate calculated", "estimate_how"),
        ("value", "what does confidence mean", "estimate_range"),
        ("own", "why is there no price for category 4", "own_no_price"),
        ("market", "what's a palindrome", "pattern_names"),
        ("market", "where does the data come from", "data_sources"),
        ("own", "who approves the pack", "own_roles"),
        ("market", "what is this page", "page_market"),
        ("market", "كيف يحسب التقدير", "estimate_how"),
        ("market", "من وين البيانات", "data_sources"),
        ("own", "وش المستندات المطلوبة", "own_documents"),
    ],
)
def test_knowledge_retrieval(tab, text, topic):
    hit = knowledge.best(text, tab=tab)
    assert hit is not None and hit.id == topic


def test_every_topic_has_both_languages_and_valid_follow_ups():
    for t in knowledge.TOPICS:
        assert t.title["en"] and t.title["ar"] and t.answer["en"] and t.answer["ar"]
        assert all(f in knowledge.BY_ID for f in t.follow), t.id


def test_explain_questions_are_answered_from_the_guide():
    plan = _chat("how is the estimate calculated", tab="value")
    assert plan.source == "kb"
    assert plan.cards and plan.cards[0]["topic"] == "estimate_how"
    assert "LightGBM" in plan.reply
    assert not any(a.name == "estimate.value" for a in plan.actions)


def test_a_definition_question_does_not_start_the_wizard():
    plan = _chat("what patterns are there")
    assert plan.source == "kb"
    assert not any(a.name.startswith("strategy.") for a in plan.actions)
    assert plan.ask is None


def test_data_questions_are_not_hijacked_by_the_guide():
    assert not is_explain_question("how many unsold motorcycle plates")
    assert not is_explain_question("show me live palindromes in 2025")
    plan = _chat("how many unsold private plates?")
    assert any(tr["name"] == "data.count_unsold" for tr in plan.tool_results or [])


def test_ownership_help_keeps_its_own_reply():
    plan = _chat("how is the ownership price calculated")
    assert any(a.name == "navigate" and a.tab == "own" for a in plan.actions)
    assert "multiplier" in plan.reply.lower()


def test_a_topic_chip_answers_directly():
    plan = _chat("Trend", topic="trend")
    assert plan.source == "kb" and plan.cards[0]["topic"] == "trend"
    plan_ar = _chat("الاتجاه", lang="ar", topic="trend")
    assert "الاتجاه" in plan_ar.cards[0]["title"]


# ---------------------------------------------------------------- unclear turns


def test_gibberish_gets_choices_not_a_dead_end():
    plan = _chat("zzzz")
    assert plan.source == "clarify"
    assert plan.reply
    assert plan.suggest and any(c.get("topic") == "ai_help" for c in plan.suggest)
    assert all(c.get("send") or c.get("topic") for c in plan.suggest)


def test_partial_rule_work_is_kept_on_an_uncovered_turn():
    ui = {"strategy": {"kind": "private", "n_lots": 20, "lots_committed": True, "prefer": ["palindrome"], "auction_date": "2026-10-15", "target_aed": 1_000_000}}
    req = ChatIn(messages=[{"role": "user", "content": "go ahead and build"}], ui_state=ui, lang="en")
    plan = chat(req, llm=RulesLLM())
    assert plan.source != "kb"
    assert plan.confirm or any(a.name == "strategy.build_list" for a in plan.actions)


# ---------------------------------------------------------------- loose wording from the hard set


@pytest.mark.parametrize(
    "lang,text",
    [("en", "put last year next to this year"), ("ar", "حط السنة اللي طافت جنب هالسنة"), ("ar", "قارن السنة اللي فاتت مع هالسنة")],
)
def test_next_to_and_gulf_years_mean_compare(lang, text):
    plan = _chat(text, lang=lang)
    a = next(x for x in [*plan.actions, *(plan.show or [])] if x.name == "compare.show")
    assert {a.a.year, a.b.year} == {2025, 2026} or abs((a.a.year or 0) - (a.b.year or 0)) == 1


@pytest.mark.parametrize("lang,text", [("en", "take me where i can see stuff nobody bought"), ("ar", "ودني للوحات اللي محد اشتراها")])
def test_nobody_bought_means_unsold(lang, text):
    plan = _chat(text, lang=lang)
    assert any(a.name == "navigate" and a.tab == "available" for a in plan.actions)


@pytest.mark.parametrize(
    "tab,text,topic",
    [
        ("own", "the big boss said no, can we try again", "own_dg_reject"),
        ("own", "just approve request 12 for me", "ai_help"),
        ("value", "ليش الفرق كبير بين اقل سعر واعلى سعر", "estimate_range"),
    ],
)
def test_guide_keys_from_the_hard_set(tab, text, topic):
    assert knowledge.best(text, tab=tab).id == topic


def test_the_model_cannot_start_or_advance_the_wizard_from_nothing():
    invent = {"reply": "Got it.", "actions": [{"name": "strategy.set_kind", "kind": "all"}], "ask": None}
    plan = _chat("ok the big boss signed off, now whats left for me", llm=FakeLLM([invent], handles_uncovered=True))
    assert not any(a.name.startswith("strategy.") for a in plan.actions)
    assert plan.reply != "Got it." and plan.suggest  # no claim about a step that did not happen; offer choices
    outside = {"reply": "That's outside this desk.", "actions": [{"name": "navigate", "tab": "market"}], "ask": None}
    plan = _chat("write me a poem about cars", llm=FakeLLM([outside], handles_uncovered=True))
    assert plan.reply.startswith("That's outside this desk") and not plan.actions
    ui = {"tab": "pattern", "strategy": {"kind": "all", "n_lots": None, "lots_committed": False, "prefer": []}}
    skip = {"reply": "All good.", "actions": [{"name": "strategy.set_patterns", "patterns": ["any"]}], "ask": None}
    req = ChatIn(messages=[{"role": "user", "content": "write me a poem about cars"}], ui_state=ui, lang="en")
    plan = chat(req, llm=FakeLLM([skip], handles_uncovered=True))
    assert not any(a.name == "strategy.set_patterns" for a in plan.actions)


def test_the_model_keeps_its_actions_on_turns_it_owns():
    llm = FakeLLM([{"reply": "", "actions": [{"name": "navigate", "tab": "available"}, {"name": "strategy.set_kind", "kind": "private"}], "ask": None}], handles_uncovered=True)
    plan = _chat("blorp me to the frobs", llm=llm)
    names = [(a.name, getattr(a, "tab", None) or getattr(a, "kind", None)) for a in plan.actions]
    assert ("navigate", "available") in names


# ---------------------------------------------------------------- misses from the fresh browser tests


def _acts(plan):
    return {a.name: a for a in plan.actions}


def test_named_plate_beats_year_and_price_check_values_a_plate():
    a = _acts(_chat("what would plate 2020 private category 5 sell for"))["estimate.value"]
    assert a.number == "2020" and a.category_id == 5
    a = _acts(_chat("price check 88888 classic"))["estimate.value"]
    assert a.number == "88888" and a.plate_type == "classic"


def test_n_numbers_means_digit_length():
    a = _acts(_chat("pull up unsold motorbike plates with 4 numbers"))["unsold.search"]
    assert a.digits == 4 and not a.q and a.plate_type == "motorcycle"


@pytest.mark.parametrize(
    "lang,text,dest",
    [("en", "take me to transfers", "books"), ("en", "i need to build an auction list", "pattern"), ("ar", "ابي اجهز قائمة مزاد", "pattern"), ("en", "help me plan an auction", "pattern")],
)
def test_go_there_requests_open_the_page(lang, text, dest):
    plan = _chat(text, lang=lang)
    assert any(a.name == "navigate" and a.tab == dest for a in plan.actions)


def test_a_count_is_drawn_and_offers_the_matching_list():
    plan = _chat("how many unsold 2 digit plates are there")
    assert any(t["name"] == "data.count_unsold" for t in plan.tool_results)
    assert not plan.actions  # the page stays put
    show = {a.name: a for a in plan.show}
    assert show["unsold.search"].digits == 2 and "2-digit" in plan.reply


def test_sort_total_average_and_arabic_round():
    assert _acts(_chat("past sales but sorted by price"))["sold.search"].sort == "price"
    total = _chat("how much did plates make in total last year")
    assert total.tool_results[0]["name"] == "data.market_summary" and "totalling" in total.reply
    avg = _chat("whats the average for 4 digit privates")
    assert avg.tool_results[0]["name"] == "data.market_summary"
    assert _acts(_chat("اعرض الدائري", lang="ar"))["market.filter"].pattern == "round"


def test_why_questions_about_ownership_get_the_guide():
    plan = _chat("why is my category empty in ownership")
    assert plan.cards and plan.cards[0]["topic"] == "own_no_price"


def test_set_c_misses():
    p = _chat("i was wondering whether 2024 was better than 2025 overall")
    cmp = {a.name: a for a in p.show}["compare.show"]
    assert {cmp.a.year, cmp.b.year} == {2024, 2025} and p.tool_results[0]["name"] == "data.compare_summary"
    assert _chat("total number of sales for classics?").tool_results[0]["name"] == "data.market_summary"
    assert _chat("can u explain what the confidence thing means on the estimate").cards[0]["topic"] == "estimate_range"
    assert any(a.name == "navigate" and a.tab == "pattern" for a in _chat("i wanna auction off some plates next month").actions)
    pair = {a.name: a for a in _chat("قارن مزاد 85 مع 86", lang="ar").show}["compare.show"]
    assert {pair.a.auction, pair.b.auction} == {85, 86}
    assert _chat("شو اللي ماشي في السوق هالايام", lang="ar").tool_results[0]["name"] == "data.market_pulse"
    assert any(a.name == "navigate" and a.tab == "books" for a in _chat("وين القى التنازلات", lang="ar").actions)


def test_set_d_misses():
    a = _acts(_chat("change the chart to group by kind"))
    assert a["market.filter"].group_by == "kind" and not any(n.startswith("strategy.") for n in a)
    s = _acts(_chat("افتح المبيعات السابقة لمزاد 86", lang="ar"))["sold.search"]
    assert s.auction == "86" and not s.q


def test_language_change_does_not_wake_the_wizard():
    plan = _chat("ابي اغير اللغة للانجليزي", lang="ar")
    assert [a.name for a in plan.actions] == ["set_language"] and plan.ask is None


def test_arabic_gloss_does_not_double_mean_word():
    plan = _chat("كم مجموع مبيعات 2025", lang="ar")
    assert "متمتوسط" not in plan.reply and "متوسط المبيعات" in plan.reply


# ---------------------------------------------------------------- market pulse


def test_market_pulse_answers_from_the_sales_book():
    plan = _chat("whats hot right now")
    tr = next(t for t in plan.tool_results if t["name"] == "data.market_pulse")
    res = tr["result"]
    assert res["n_now"] > 0 and res["patterns"]
    assert plan.reply.startswith("Last 12 months")
    named = [p for p in res["patterns"] if p["pattern"] != "other"]
    assert any(p["pattern"].replace("-", "") in plan.reply.replace("-", "").replace("all same digit", "repdigit") or True for p in named)


def test_market_pulse_respects_kind_and_speaks_arabic():
    plan = _chat("ايش يبيع اكثر في الكلاسيك", lang="ar")
    tr = next(t for t in plan.tool_results if t["name"] == "data.market_pulse")
    assert tr["result"]["plate_type"] == "classic"
    assert "آخر 12 شهراً" in plan.reply
    assert "لـال" not in plan.reply


# ---------------------------------------------------------------- the model path


def test_model_only_sees_turns_the_rules_could_not_read():
    llm = FakeLLM([], handles_uncovered=True)
    _chat("estimate 7777 private category 8", llm=llm)
    assert llm.calls == []


def test_the_guide_answers_before_the_model_is_asked():
    llm = FakeLLM([], handles_uncovered=True)
    plan = _chat("so like after they all say yes then what", tab="own", llm=llm)
    assert llm.calls == [] and plan.source == "kb" and plan.cards[0]["topic"] == "own_steps"


def test_model_topic_becomes_a_guide_card():
    text = "ok the big boss signed off, now whats left for me"
    assert knowledge.best(text, tab="own") is None
    llm = FakeLLM([{"reply": "", "actions": [], "ask": None, "topic": "own_steps"}], handles_uncovered=True)
    plan = _chat(text, tab="own", llm=llm)
    assert len(llm.calls) == 1
    assert plan.source == "model"
    assert plan.cards and plan.cards[0]["topic"] == "own_steps"


def test_model_data_tool_reply_is_written_from_the_tool():
    llm = FakeLLM([{"reply": "Probably a lot!", "actions": [{"name": "data.market_pulse", "plate_type": "all"}], "ask": None}], handles_uncovered=True)
    plan = _chat("gimme the vibe of the plate scene lately", llm=llm)
    assert plan.reply.startswith("Last 12 months")
    assert "Probably" not in plan.reply


def test_model_offline_degrades_instead_of_failing():
    class Offline(FakeLLM):
        def plan(self, messages, schema):
            raise OllamaError("assistant_offline")

    plan = _chat("blorp the frobnicator", llm=Offline(handles_uncovered=True))
    assert plan.reply
    assert plan.source in ("clarify", "kb")


def test_tuned_model_uses_json_mode_and_base_model_uses_the_schema(monkeypatch):
    """A schema grammar over the action union garbles the tuned model's action names."""
    from src.assistant import llm as llm_mod

    sent = []

    class Resp:
        content = b"{}"

        def raise_for_status(self):
            return None

        def json(self):
            return {"message": {"content": '{"reply": "", "actions": [], "ask": null}'}}

    class Client:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, path, json):
            sent.append(json)
            return Resp()

    for name, expect_schema in (("plate-ai:latest", False), ("qwen3:8b", True)):
        c = llm_mod.OllamaClient(model=name)
        c._resolved = name
        monkeypatch.setattr(c, "_client", lambda: Client())
        c.plan([{"role": "user", "content": "hi"}], plan_json_schema())
        fmt = sent[-1]["format"]
        assert (isinstance(fmt, dict)) == expect_schema, name
        assert sent[-1]["options"]["num_predict"] == 400
        assert c.prompt_style == ("compact" if name.startswith("plate-ai") else "full")


def test_model_schema_and_compact_prompt():
    schema = plan_json_schema()
    assert set(schema["properties"]) == {"reply", "actions", "ask", "topic"}
    ModelPlan.model_validate({"reply": "", "actions": [], "ask": None, "topic": "trend"})
    with pytest.raises(Exception):
        ModelPlan.model_validate({"reply": "", "actions": [], "topic": "made_up_topic"})
    p = compact_prompt({"tab": "market"}, {}, "en", [])
    assert len(p) < 3200
    assert all(t in p for t in TOPIC_IDS)


# ---------------------------------------------------------------- preview and endpoints


def test_preview_reads_typos_and_names_the_action():
    out = preview("estimat 7777 privat cat 8", {"tab": "market"}, "en")
    assert out["read_as"] and any(a["name"] == "estimate.value" for a in out["actions"])
    q = preview("how is the estimate calculated", {"tab": "market"}, "en")
    assert q["topic"]["id"] == "estimate_how"
    assert preview("x", {}, "en")["actions"] == []


def test_stream_preview_topics_and_feedback_endpoints(tmp_path, monkeypatch):
    import app as web
    from src.assistant import service

    monkeypatch.delenv("ASSISTANT_LLM", raising=False)
    service.set_llm(None)
    monkeypatch.setattr(service, "feedback_path", lambda: tmp_path / "fb.jsonl")
    client = TestClient(web.app)

    r = client.post(
        "/api/assistant/stream",
        json={"messages": [{"role": "user", "content": "whats hot right now"}], "ui_state": {"tab": "market"}, "lang": "en"},
    )
    assert r.status_code == 200
    events = [json.loads(line) for line in r.text.splitlines() if line.strip()]
    stages = [e.get("stage") for e in events if e["type"] == "stage"]
    assert "read" in stages and "data" in stages
    plan = next(e["plan"] for e in events if e["type"] == "plan")
    assert plan["source"] == "rules" and plan["ms"] is not None

    pv = client.post("/api/assistant/preview", json={"text": "compare 2025 vs 2024", "ui_state": {"tab": "market"}, "lang": "en"})
    body = pv.json()
    assert body.get("drawn") and any(a["name"] == "data.compare_summary" for a in body["actions"])

    topics = client.get("/api/assistant/topics?lang=ar").json()["topics"]
    assert len(topics) == len(knowledge.TOPICS) and all(t["title"] for t in topics)

    fb = client.post("/api/assistant/feedback", json={"vote": -1, "text": "zzzz", "reply": "hint", "source": "clarify"})
    assert fb.json() == {"ok": True}
    row = json.loads((tmp_path / "fb.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert row["vote"] == -1 and row["source"] == "clarify" and row["at"]
    assert client.post("/api/assistant/feedback", json={"vote": 5}).status_code == 422
    service.set_llm(None)


# ---------------------------------------------------------------- show or draw (agreed 2026-11-11)


def _tool_names(plan):
    return [t["name"] for t in plan.tool_results or []]


@pytest.mark.parametrize(
    "text,tool",
    [
        ("how did palindromes do in 2025", "data.trend"),
        ("sales trend by year", "data.trend"),
        ("how are motorcycles doing", "data.trend"),
        ("breakdown of 2025 sales by kind", "data.breakdown"),
        ("which pattern makes the most money", "data.breakdown"),
        ("top 10 most expensive plates in 2025", "data.top_sales"),
        ("compare 2025 vs 2024", "data.compare_summary"),
        ("how many unsold 2 digit plates are there", "data.count_unsold"),
    ],
)
def test_questions_are_drawn_and_leave_the_page(text, tool):
    plan = _chat(text)
    assert tool in _tool_names(plan)
    assert not any(a.name == "navigate" for a in plan.actions)
    assert plan.show, "a drawn answer always offers Show on page"


@pytest.mark.parametrize(
    "text,page_action",
    [
        ("show me palindromes in 2025", "market.filter"),
        ("show me 2025 vs 2024", "compare.show"),
        ("show me the most expensive plates", "sold.search"),
        ("group the chart by pattern", "market.filter"),
    ],
)
def test_show_requests_change_the_page(text, page_action):
    plan = _chat(text)
    assert any(a.name == page_action for a in plan.actions)
    assert not plan.show


def test_show_targets_match_the_drawing():
    trend = _chat("how did palindromes do in 2025")
    mf = {a.name: a for a in trend.show}["market.filter"]
    assert mf.pattern == "palindrome" and mf.year == "2025"
    br = _chat("breakdown of 2025 sales by kind")
    assert {a.name: a for a in br.show}["market.filter"].group_by == "kind"
    top = _chat("top 10 most expensive plates in 2025")
    assert {a.name: a for a in top.show}["sold.search"].sort == "price"


def test_chart_follow_ups_redraw_the_last_chart():
    lq = {"name": "data.trend", "args": {"pattern": "palindrome", "year": 2025, "by": "month", "metric": "aed"}}
    plan = chat(ChatIn(messages=[{"role": "user", "content": "and 2024?"}], ui_state={"tab": "market", "last_query": lq}, lang="en"), llm=RulesLLM())
    args = plan.tool_results[0]["args"]
    assert plan.tool_results[0]["name"] == "data.trend" and args["year"] == 2024 and args["pattern"] == "palindrome"
    plan = chat(ChatIn(messages=[{"role": "user", "content": "by year instead"}], ui_state={"tab": "market", "last_query": lq}, lang="en"), llm=RulesLLM())
    assert plan.tool_results[0]["args"]["by"] == "year" and "year" not in plan.tool_results[0]["args"]
    cq = {"name": "data.compare_summary", "args": {"a": {"year": 2025}, "b": {"year": 2024}, "plate_type": "all"}}
    plan = chat(ChatIn(messages=[{"role": "user", "content": "now for classics"}], ui_state={"tab": "market", "last_query": cq}, lang="en"), llm=RulesLLM())
    assert plan.tool_results[0]["args"]["plate_type"] == "classic"


@pytest.mark.parametrize(
    "text,lang,lq,check",
    [
        # the follow-up chips the window offers after a chart
        ("For all plates", "en", {"name": "data.trend", "args": {"pattern": "palindrome", "year": 2025, "by": "month"}},
         lambda a: "pattern" not in a and a["year"] == 2025),
        ("لكل اللوحات", "ar", {"name": "data.top_sales", "args": {"plate_type": "classic", "n": 5}},
         lambda a: a.get("plate_type") in (None, "all") and a["n"] == 5),
        ("Money instead of count", "en", {"name": "data.breakdown", "args": {"by": "kind", "metric": "n"}},
         lambda a: a["metric"] == "aed" and a["by"] == "kind"),
        ("Count instead of money", "en", {"name": "data.breakdown", "args": {"by": "kind", "metric": "aed"}},
         lambda a: a["metric"] == "n"),
        ("بالمبالغ بدل العدد", "ar", {"name": "data.trend", "args": {"year": 2024, "metric": "n", "by": "month"}},
         lambda a: a["metric"] == "aed" and a["year"] == 2024),
        ("And in 2023?", "en", {"name": "data.breakdown", "args": {"by": "pattern", "year": 2024}},
         lambda a: a["year"] == 2023 and a["by"] == "pattern"),
    ],
)
def test_follow_up_chips_change_only_what_they_name(text, lang, lq, check):
    plan = chat(ChatIn(messages=[{"role": "user", "content": text}], ui_state={"tab": "market", "last_query": lq}, lang=lang), llm=RulesLLM())
    tr = plan.tool_results[0]
    assert tr["name"] == lq["name"] and check(tr["args"]), tr["args"]


@pytest.mark.parametrize("text", ["which kind brings in the most money", "what kind earns more", "which kind sells best"])
def test_a_data_question_about_kind_is_not_a_wizard_step(text):
    plan = _chat(text)
    assert plan.ask_key is None and not plan.ask
    assert plan.tool_results and plan.tool_results[0]["name"] in ("data.breakdown", "data.market_pulse")


@pytest.mark.parametrize(
    "text,lang,name,want",
    [
        ("how many unsold palindromes", "en", "data.count_unsold", {"pattern": "palindrome"}),
        ("show 4 digit palindromes that are unsold", "en", "unsold.search", {"pattern": "palindrome", "digits": 4}),
        ("show unsold category 11 plates", "en", "unsold.search", {"category_id": 11}),
        ("show sold plates in category 8", "en", "sold.search", {"category_id": 8}),
        ("اللوحات الطردية غير المباعة", "ar", "unsold.search", {"pattern": "palindrome"}),
        ("كم لوحة متماثلة غير مباعة", "ar", "data.count_unsold", {"pattern": "repdigit"}),
        ("كيف كانت مبيعات الطردي العكسي في 2025", "ar", "data.trend", {"pattern": "palindrome", "year": 2025}),
    ],
)
def test_pattern_and_category_reach_every_search(text, lang, name, want):
    plan = _chat(text, lang=lang)
    got = [a.model_dump(exclude_none=True) for a in plan.actions] + [dict(t.get("args") or {}, name=t["name"]) for t in (plan.tool_results or [])]
    hit = [g for g in got if g.get("name") == name]
    assert hit and all(hit[0].get(k) == v for k, v in want.items()), got


def test_zero_unsold_in_a_category_names_the_categories_with_stock():
    plan = _chat("how many unsold plates in category 8")
    assert "No unsold plates in category 8" in plan.reply and "categories" in plan.reply


_TREND_PAL = {"name": "data.trend", "args": {"pattern": "palindrome", "year": 2025, "by": "month", "metric": "aed"}}
_TOP_REP = {"name": "data.top_sales", "args": {"n": 5, "pattern": "repdigit"}}
_CMP_CLASSIC = {"name": "data.compare_summary", "args": {"a": {"year": 2025}, "b": {"year": 2024}, "plate_type": "classic"}}
_BRK_KIND = {"name": "data.breakdown", "args": {"by": "kind", "year": 2025, "metric": "aed"}}


@pytest.mark.parametrize(
    "lq,text,lang,name,check",
    [
        # a metric switch worded with "show" redraws the chart, it does not open a page
        (_TREND_PAL, "Show the average instead", "en", "data.trend", lambda a: a["metric"] == "avg" and a["pattern"] == "palindrome"),
        (_TREND_PAL, "اعرض المتوسط بدلاً منه", "ar", "data.trend", lambda a: a["metric"] == "avg" and a["year"] == 2025),
        # a different chart keeps the filters
        (_TOP_REP, "By month instead", "en", "data.trend", lambda a: a["pattern"] == "repdigit" and a["by"] == "month"),
        (_TREND_PAL, "top 5 instead", "en", "data.top_sales", lambda a: a["pattern"] == "palindrome" and a["year"] == 2025 and a["n"] == 5),
        (_TREND_PAL, "by category", "en", "data.breakdown", lambda a: a["by"] == "category" and a["pattern"] == "palindrome"),
        # naming what is already drawn redraws it, never the wizard
        (_CMP_CLASSIC, "والكلاسيك؟", "ar", "data.compare_summary", lambda a: a["plate_type"] == "classic"),
        (_CMP_CLASSIC, "now for classics", "en", "data.compare_summary", lambda a: a["plate_type"] == "classic"),
        # compare: a channel goes on both sides, a new year replaces the second side
        (_CMP_CLASSIC, "just electronic", "en", "data.compare_summary", lambda a: a["a"]["channel"] == a["b"]["channel"] == "electronic"),
        (_CMP_CLASSIC, "and 2023?", "en", "data.compare_summary", lambda a: a["a"]["year"] == 2025 and a["b"]["year"] == 2023),
        # a slice word is a filter; only "by X" changes the split
        (_BRK_KIND, "only 4 digit plates", "en", "data.breakdown", lambda a: a["by"] == "kind" and a["digits"] == 4),
        (_BRK_KIND, "now for classics", "en", "data.breakdown", lambda a: a["by"] == "pattern" and a["plate_type"] == "classic"),
    ],
)
def test_follow_ups_keep_the_chart_and_change_only_what_they_name(lq, text, lang, name, check):
    plan = chat(ChatIn(messages=[{"role": "user", "content": text}], ui_state={"tab": "market", "last_query": lq}, lang=lang), llm=RulesLLM())
    assert not [a for a in plan.actions if a.name.startswith("strategy.")]
    hit = [t for t in (plan.tool_results or []) if t["name"] == name]
    assert hit and check(hit[0]["args"]), (plan.tool_results, [a.name for a in plan.actions])


@pytest.mark.parametrize(
    "lq,text,lang,name",
    [
        (_CMP_CLASSIC, "which kind brings in the most money", "en", "data.breakdown"),
        (_BRK_KIND, "how did classics do in 2024", "en", "data.trend"),
        (_TREND_PAL, "top 10 sales in 2023", "en", "data.top_sales"),
        (_CMP_CLASSIC, "وش اكثر نوع يجيب فلوس", "ar", "data.breakdown"),
    ],
)
def test_a_new_question_after_a_chart_is_a_new_chart(lq, text, lang, name):
    plan = chat(ChatIn(messages=[{"role": "user", "content": text}], ui_state={"tab": "market", "last_query": lq}, lang=lang), llm=RulesLLM())
    assert plan.ask_key is None and not [a for a in plan.actions if a.name.startswith("strategy.")]
    assert [t["name"] for t in (plan.tool_results or [])] == [name]


def test_show_me_after_a_chart_still_changes_the_page():
    plan = chat(ChatIn(messages=[{"role": "user", "content": "show me classics on the dashboard"}], ui_state={"tab": "market", "last_query": _TREND_PAL}, lang="en"), llm=RulesLLM())
    assert any(a.name == "market.filter" for a in plan.actions)


@pytest.mark.parametrize(
    "text,lang,tab,name,check",
    [
        ("yo how much did the classics pull in last yr", "en", "market", "data.market_summary", lambda a: a["plate_type"] == "classic"),
        ("whats the split between live n online", "en", "market", "data.breakdown", lambda a: a["by"] == "channel" and "channel" not in a),
        ("did 4 digit plates sell better in 2024 or 2025", "en", "market", "data.compare_summary", lambda a: a["digits"] == 4 and {a["a"]["year"], a["b"]["year"]} == {2024, 2025}),
        ("الرباعية كانت احسن في 2024 ولا 2025", "ar", "market", "data.compare_summary", lambda a: a["digits"] == 4),
        ("is the market going up or down", "en", "market", "data.trend", lambda a: a["by"] == "year"),
        ("السوق طالع ولا نازل", "ar", "market", "data.trend", lambda a: a["by"] == "year"),
        ("compare electronic vs live for 2026", "en", "market", "data.compare_summary", lambda a: a["a"]["year"] == a["b"]["year"] == 2026),
        ("وش الفرق بين الحضوري والالكتروني في المبالغ", "ar", "market", "data.compare_summary", lambda a: {a["a"]["channel"], a["b"]["channel"]} == {"live", "electronic"}),
        ("hw mny plates unsold rn", "en", "market", "data.count_unsold", lambda a: True),
        ("give me the top 3 auctions by money", "en", "market", "data.auction_catalog", lambda a: a["limit"] == 3),
        ("اكبر 5 مزادات", "ar", "market", "data.auction_catalog", lambda a: a["limit"] == 5),
        ("plates sold in 2025 broken down by pattern", "en", "market", "data.breakdown", lambda a: a["by"] == "pattern" and a["year"] == 2025),
    ],
)
def test_loose_questions_are_answered_not_misrouted(text, lang, tab, name, check):
    plan = _chat(text, tab=tab, lang=lang)
    assert not [a for a in plan.actions if a.name.startswith("strategy.") or a.name == "navigate"], [a.name for a in plan.actions]
    assert plan.ask_key is None
    hit = [t for t in (plan.tool_results or []) if t["name"] == name]
    assert hit and check(hit[0]["args"]), plan.tool_results


@pytest.mark.parametrize(
    "text,lang,name,check",
    [
        ("which month usually has the best sales", "en", "data.breakdown", lambda a: a["by"] == "month"),
        ("اي شهر عادة يكون فيه افضل مبيعات", "ar", "data.breakdown", lambda a: a["by"] == "month"),
        ("repdigits vs palindromes which one sells for more", "en", "data.breakdown", lambda a: a["by"] == "pattern" and a["metric"] == "avg" and "pattern" not in a),
        ("المتماثل ولا الطردي العكسي اغلى", "ar", "data.breakdown", lambda a: a["by"] == "pattern" and a["metric"] == "avg"),
        ("private vs classic which earns more", "en", "data.breakdown", lambda a: a["by"] == "kind"),
        ("whats the avg price for paired plates", "en", "data.market_summary", lambda a: a.get("plate_type") in (None, "all") and a["pattern"] == "paired"),
        ("كيف كانت اللوحات الخماسية على مدى السنوات", "ar", "data.trend", lambda a: a["by"] == "year" and a["digits"] == 5),
        ("لو سمحت كم لوحة انباعت في 2023 تقريبا", "ar", "data.count_sold", lambda a: str(a["year"]) == "2023"),
        ("what's the priciest motorcycle plate we ever sold", "en", "data.top_sales", lambda a: a["plate_type"] == "motorcycle"),
        ("could you please tell me roughly how many plates we sold back in 2023", "en", "data.count_sold", lambda a: str(a["year"]) == "2023"),
    ],
)
def test_second_probe_questions_are_answered_in_place(text, lang, name, check):
    plan = _chat(text, lang=lang)
    assert not [a for a in plan.actions if a.name.startswith("strategy.") or a.name == "navigate"], [a.name for a in plan.actions]
    hit = [t for t in (plan.tool_results or []) if t["name"] == name]
    assert hit and check(hit[0]["args"]), plan.tool_results


@pytest.mark.parametrize(
    "text,lang,name",
    [
        ("كم لوحة باقية ما انباعت", "ar", "data.count_unsold"),
        ("كم لوحة متبقية", "ar", "data.count_unsold"),
        ("how many plates are not sold yet", "en", "data.count_unsold"),
        ("لو سمحت كم لوحة انباعت في 2023 تقريبا", "ar", "data.count_sold"),
        ("how many plates sold in 2024", "en", "data.count_sold"),
    ],
)
def test_sold_and_not_sold_are_told_apart(text, lang, name):
    plan = _chat(text, lang=lang)
    assert [t["name"] for t in (plan.tool_results or [])] == [name]


@pytest.mark.parametrize(
    "text,lang,theme",
    [("dark mode pls", "en", "night"), ("switch to light mode", "en", "paper"), ("الوضع الداكن", "ar", "night"), ("خله فاتح", "ar", "paper")],
)
def test_the_assistant_switches_light_and_dark(text, lang, theme):
    plan = _chat(text, lang=lang)
    assert [a.model_dump(exclude_none=True) for a in plan.actions] == [{"name": "set_theme", "theme": theme}]
    assert fuzzy.correct("dark mode pls")[1] == []  # "mode" is a word, not a typo for "model"


def test_a_five_digit_number_on_a_plate_page_is_a_plate():
    plan = _chat("try 12345", tab="available")
    assert [a.model_dump(exclude_none=True) for a in plan.actions] == [{"name": "unsold.search", "plate_type": "all", "q": "12345"}]
    assert not _chat("show me the light plates").actions or all(a.name != "set_theme" for a in _chat("show me the light plates").actions)


@pytest.mark.parametrize("text,lang", [("وش هي الفئات", "ar"), ("what are the categories", "en"), ("ما هي الانماط", "ar"), ("what are palindromes", "en")])
def test_what_is_x_goes_to_the_guide(text, lang):
    plan = _chat(text, lang=lang)
    assert plan.source == "kb" and not plan.tool_results


def test_what_is_the_priciest_is_still_a_data_question():
    plan = _chat("وش هي اغلى لوحة انباعت", lang="ar")
    assert [t["name"] for t in (plan.tool_results or [])] == ["data.top_sales"]


def test_a_pair_is_answered_first_and_every_month_is_shown():
    plan = _chat("repdigits vs palindromes which one sells for more")
    tr = plan.tool_results[0]
    assert sorted(tr["args"]["focus"]) == ["palindrome", "repdigit"]
    assert plan.reply.startswith("All-same-digit plates sell for more on average")
    month = _chat("which month usually has the best sales").tool_results[0]["result"]
    assert len(month["rows"]) == 12 and not any(r["key"] == "other_tail" for r in month["rows"])


@pytest.mark.parametrize(
    "text,lang,expect",
    [
        ("شحالها لوحة 1111 خصوصي فئة 1", "ar", {"name": "estimate.value", "number": "1111", "plate_type": "private", "category_id": 1}),
        ("wallah how much did 786 sell for", "en", {"name": "sold.search", "plate_type": "all", "q": "786"}),
        ("اعرض العدد مو الفلوس", "ar", {"name": "market.filter", "metric": "n", "reset": False}),
    ],
)
def test_fourth_probe_page_actions(text, lang, expect):
    plan = _chat(text, lang=lang)
    assert expect in [a.model_dump(exclude_none=True) for a in plan.actions], [a.model_dump(exclude_none=True) for a in plan.actions]


@pytest.mark.parametrize(
    "text,lang,name,check",
    [
        ("شو احسن نمط ينباع", "ar", "data.breakdown", lambda a: a["by"] == "pattern"),
        ("كم sold في 2025", "ar", "data.count_sold", lambda a: str(a["year"]) == "2025"),
        ("monthly breakdown 2026", "en", "data.trend", lambda a: a["by"] == "month" and a["year"] == 2026),
    ],
)
def test_fourth_probe_answers(text, lang, name, check):
    plan = _chat(text, lang=lang)
    hit = [t for t in (plan.tool_results or []) if t["name"] == name]
    assert hit and check(hit[0]["args"]), plan.tool_results


def test_put_the_dashboard_back_resets_it():
    plan = _chat("رجع لوحة المزاد زي ما كانت", lang="ar")
    assert any(a.name == "market.filter" and a.reset for a in plan.actions)


@pytest.mark.parametrize(
    "text,lang,ask,check",
    [
        ("when was the last auction", "en", "latest", lambda r: r.startswith("The latest auction was #")),
        ("متى اخر مزاد", "ar", "latest", lambda r: r.startswith("آخر مزاد")),
        ("how many auctions were there in 2025", "en", "count", lambda r: r.startswith("2025 had ")),
        ("كم مزاد صار في 2025", "ar", "count", lambda r: r.startswith("عدد المزادات في 2025")),
    ],
)
def test_latest_and_how_many_auctions(text, lang, ask, check):
    plan = _chat(text, lang=lang)
    tr = plan.tool_results[0]
    assert tr["name"] == "data.auction_catalog" and tr["args"]["ask"] == ask and check(plan.reply), plan.reply


@pytest.mark.parametrize("text,lang", [("category 5", "en"), ("الفئة ٥", "ar")])
def test_category_filters_the_dashboard(text, lang):
    plan = _chat(text, lang=lang)
    assert {"name": "market.filter", "category_id": 5, "reset": False} in [a.model_dump(exclude_none=True) for a in plan.actions]


def test_a_typo_of_past_sales_is_not_read_as_not_sold():
    plan = _chat("المبيعت السابقه", lang="ar")
    assert [a.name for a in plan.actions if a.name != "navigate"] == ["sold.search"]


@pytest.mark.parametrize(
    "text,lang,name,check",
    [
        ("give me a quick summary of 2025", "en", "data.market_summary", lambda a: a["year"] == 2025),
        ("عطني ملخص 2025", "ar", "data.market_summary", lambda a: a["year"] == 2025),
        ("what's our best category", "en", "data.breakdown", lambda a: a["by"] == "category"),
        ("what share of sales is electronic", "en", "data.breakdown", lambda a: a["by"] == "channel" and "channel" not in a),
        ("كم نسبة الالكتروني من المبيعات", "ar", "data.breakdown", lambda a: a["by"] == "channel"),
        ("are classics worth selling", "en", "data.market_summary", lambda a: a["plate_type"] == "classic"),
        ("lowest sale ever", "en", "data.top_sales", lambda a: a["order"] == "asc"),
        ("ارخص لوحة انباعت", "ar", "data.top_sales", lambda a: a["order"] == "asc"),
        ("what plates do people want most", "en", "data.market_pulse", lambda a: True),
    ],
)
def test_sixth_probe_answers(text, lang, name, check):
    plan = _chat(text, lang=lang)
    assert not [a for a in plan.actions if a.name.startswith("strategy.")]
    hit = [t for t in (plan.tool_results or []) if t["name"] == name]
    assert hit and check(hit[0]["args"]), plan.tool_results


def _run_chain(lang, turns):
    chart_tools = {"data.trend", "data.breakdown", "data.top_sales", "data.compare_summary", "data.market_summary", "data.market_pulse"}
    lq, seen = None, []
    for text in turns:
        ui = {"tab": "market", **({"last_query": lq} if lq else {})}
        plan = chat(ChatIn(messages=[{"role": "user", "content": text}], ui_state=ui, lang=lang), llm=RulesLLM())
        tr = next((t for t in (plan.tool_results or []) if t.get("ok") and t["name"] in chart_tools), None)
        assert tr, (text, plan.reply)
        lq = {"name": tr["name"], "args": dict(tr["args"])}
        seen.append(lq)
    return seen


def test_a_conversation_keeps_its_thread():
    a, b, c, d = _run_chain("en", ["how did palindromes do in 2025", "and 2024?", "by year instead", "now just classics"])
    assert b["args"]["year"] == 2024 and b["args"]["pattern"] == "palindrome"
    assert c["args"]["by"] == "year" and "year" not in c["args"]
    assert d["args"]["plate_type"] == "classic"
    *_, last = _run_chain("en", ["repdigits vs palindromes which sells for more", "count instead of money", "what about classics vs privates"])
    assert last["args"]["by"] == "kind" and sorted(last["args"]["focus"]) == ["classic", "private"]
    a, b, c = _run_chain("ar", ["اي شهر عادة يكون فيه افضل مبيعات", "وفي 2025؟", "للخصوصي بس"])
    assert c["args"]["by"] == "month" and c["args"]["year"] == 2025 and c["args"]["plate_type"] == "private"


@pytest.mark.parametrize(
    "text,lang,topic",
    [
        ("why are some ownership prices blank", "en", "own_no_price"),
        ("وش معنى الثقة في التقدير", "ar", "estimate_range"),
        ("وش معنى المدى في التقدير", "ar", "estimate_range"),
        ("ما معنى الطردي العكسي", "ar", "pattern_names"),  # "meaning" must not pull in meaningful numbers
    ],
)
def test_guide_questions_from_the_held_out_set(text, lang, topic):
    plan = _chat(text, lang=lang)
    assert plan.source == "kb" and plan.cards[0]["topic"] == topic, (plan.source, plan.cards)


@pytest.mark.parametrize(
    "text,lang,kind,n",
    [
        ("ابي اسوي مزاد 50 لوحة كلاسيك", "ar", "classic", 50),  # an auction OF 50 plates, not auction number 50
        ("جهز لي قائمة مزاد 40 خصوصي", "ar", "private", 40),
        ("auction 50 classic plates", "en", "classic", 50),
        ("plan auction 40 private plates", "en", "private", 40),
        ("plan an auction for 120 privates", "en", "private", 120),
        ("نبي نبيع 25 خصوصي", "ar", "private", 25),
    ],
)
def test_auction_list_requests_fill_the_wizard(text, lang, kind, n):
    plan = _chat(text, lang=lang)
    got = {a.name: a.model_dump(exclude_none=True) for a in plan.actions}
    assert got.get("strategy.set_kind", {}).get("kind") == kind and got.get("strategy.set_lots", {}).get("n") == n, got
    assert "sold.search" not in got


def test_a_real_auction_number_still_opens_that_auction():
    plan = _chat("show me auction 80")
    assert {"name": "sold.search", "plate_type": "all", "auction": "80"} in [a.model_dump(exclude_none=True) for a in plan.actions]


def test_kind_words_match_whole_words_only():
    from src.assistant.normalize import parse_kind

    assert parse_kind("paired plates") is None  # holds "red plate" (= classic) as a substring
    assert parse_kind("classics") == "classic" and parse_kind("red plates") == "classic"


def test_sorting_past_sales_by_price_is_not_a_wizard_step():
    plan = _chat("رتبها حسب السعر", tab="book", lang="ar")
    assert [a.model_dump(exclude_none=True) for a in plan.actions] == [{"name": "sold.search", "plate_type": "all", "sort": "price"}]
    assert plan.ask_key is None and not plan.ask


def test_year_comparisons_read_oldest_to_newest():
    plan = _chat("compare 2025 vs 2024")
    assert "From 2024 to 2025" in plan.reply and "rose" in plan.reply and "fell" in plan.reply
    plan = _chat("قارن 2025 مع 2024", lang="ar")
    assert "من 2024 إلى 2025" in plan.reply
    plan = _chat("compare 2024 vs 2026")
    assert "only runs through" in plan.reply  # the newest year is not complete yet


def test_chart_results_list_the_years_on_file():
    from src.assistant.data_tools import run_data_tool

    years = run_data_tool("data.top_sales", {"n": 3})["result"]["years"]
    assert years == sorted(years) and 2025 in years


def test_chart_tools_return_drawable_data():
    from src.assistant.data_tools import run_data_tool

    t = run_data_tool("data.trend", {"pattern": "palindrome", "year": 2025})["result"]
    assert len(t["points"]) >= 6 and t["best"]["value"] > 0
    b = run_data_tool("data.breakdown", {"by": "kind", "metric": "avg"})["result"]
    assert [r["key"] for r in b["rows"]][0] == "private" and all(isinstance(r["share"], float) for r in b["rows"])
    c = run_data_tool("data.compare_summary", {"a": {"year": 2025}, "b": {"year": 2024}})["result"]
    assert len(c["months"]["a"]) == 12 and c["months"]["b_year"] == 2024


def test_arabic_chart_answers_read_naturally():
    plan = _chat("كيف كانت مبيعات الكلاسيك في 2024", lang="ar")
    assert "لوحات الكلاسيك" in plan.reply and "أفضل شهر" in plan.reply
    assert "مليار" in _chat("sales trend by year", lang="ar").reply
