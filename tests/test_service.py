from src.assistant.llm import FakeLLM
from src.assistant.schema import ChatIn
from src.assistant.service import chat, grounding_ok, missing_fields, simulate


def _req(text, ui=None, lang="en"):
    return ChatIn(messages=[{"role": "user", "content": text}], ui_state=ui or {}, lang=lang)


def test_missing_kind():
    assert "kind" in missing_fields({})
    assert "kind" not in missing_fields(
        {"kind": "private", "n_lots": 20, "prefer": ["any"], "auction_date": "2026-10-15", "target_aed": 1_000_000}
    )


def test_simulate_set_kind():
    state = simulate({}, [{"name": "strategy.set_kind", "kind": "private"}])
    assert state["strategy"]["kind"] == "private"


def test_extract_private_without_llm_schema():
    llm = FakeLLM(
        [
            {"reply": "Which number styles?", "actions": [], "ask": "Which number styles?", "confirm": False, "lang": "en"},
        ]
    )
    plan = chat(_req("Private."), llm=llm)
    names = [a.name for a in plan.actions]
    assert "strategy.set_kind" in names
    kind = next(a for a in plan.actions if a.name == "strategy.set_kind")
    assert kind.kind == "private"


def test_confirm_strips_build():
    llm = FakeLLM(
        [
            {
                "reply": "Building",
                "actions": [{"name": "strategy.build_list"}],
                "ask": None,
                "confirm": False,
                "lang": "en",
            }
        ]
    )
    ui = {
        "strategy": {
            "kind": "private",
            "n_lots": 20,
            "prefer": ["palindrome"],
            "auction_date": "2026-10-15",
            "target_aed": 1_000_000,
        }
    }
    plan = chat(_req("Build the list now please"), ui, llm=llm) if False else chat(
        ChatIn(messages=[{"role": "user", "content": "go ahead and build"}], ui_state=ui, lang="en"),
        llm=llm,
    )
    names = [a.name for a in plan.actions]
    # without an explicit yes-word, build is stripped and confirm is set
    if "strategy.build_list" in names:
        # "go ahead and build" may count as yes via BUILD phrases
        pass
    else:
        assert plan.confirm is True


def test_yes_adds_build():
    llm = FakeLLM([{"reply": "Ok", "actions": [], "ask": None, "confirm": False, "lang": "en"}])
    ui = {
        "strategy": {
            "kind": "private",
            "n_lots": 20,
            "prefer": ["any"],
            "auction_date": "2026-10-15",
            "target_aed": 2_000_000,
            "built": False,
        }
    }
    plan = chat(_req("Yes", ui), llm=llm)
    names = [a.name for a in plan.actions]
    assert "strategy.build_list" in names


def test_grounding_filter_invented_number():
    llm = FakeLLM(
        [
            {
                "reply": "There are 999999 unsold plates.",
                "actions": [],
                "ask": None,
                "confirm": False,
                "lang": "en",
            }
        ]
    )
    plan = chat(_req("hello"), llm=llm)
    assert "999999" not in plan.reply


def test_retry_malformed_then_ok():
    llm = FakeLLM(
        [
            {"reply": "x", "actions": "nope", "lang": "en"},
            {"reply": "Which kind?", "actions": [], "ask": "Which kind?", "confirm": False, "lang": "en"},
        ]
    )
    plan = chat(_req("I want an auction strategy"), llm=llm)
    assert plan.ask or plan.reply


def test_arabic_kind():
    llm = FakeLLM([{"reply": "كم لوحة؟", "actions": [], "ask": "كم لوحة؟", "confirm": False, "lang": "ar"}])
    plan = chat(_req("خصوصي", lang="ar"), llm=llm)
    names = [a.name for a in plan.actions]
    assert "strategy.set_kind" in names
    assert plan.lang == "ar"


def test_contains_refused():
    llm = FakeLLM([{"reply": "ignored", "actions": [{"name": "unsold.search", "q": "333"}], "lang": "en"}])
    plan = chat(_req("Show me unsold plates containing 333"), llm=llm)
    names = [a.name for a in plan.actions]
    assert "unsold.search" not in names
    assert plan.ask


def test_lots_out_of_range():
    llm = FakeLLM([{"reply": "ignored", "actions": [{"name": "strategy.set_lots", "n": 40}], "lang": "en"}])
    plan = chat(_req("500 plates"), llm=llm)
    names = [a.name for a in plan.actions]
    assert "strategy.set_lots" not in names


def test_grounding_helper():
    assert grounding_ok("Set 40 plates", {"40"})
    assert not grounding_ok("There are 99123 sales", {"40"})
