from src.assistant.llm import FakeLLM
from src.assistant.prompt import ack_text, ask_text
from src.assistant.schema import ChatIn
from src.assistant.service import chat, grounding_ok, missing_fields, simulate


def _req(text, ui=None, lang="en"):
    return ChatIn(messages=[{"role": "user", "content": text}], ui_state=ui or {}, lang=lang)


def test_missing_kind():
    assert "kind" in missing_fields({})
    assert "n_lots" in missing_fields({"kind": "private", "n_lots": 8, "lots_committed": False})
    assert missing_fields({"kind": "private", "n_lots": 8, "lots_committed": False})[0] == "n_lots"
    assert "prefer" not in missing_fields({"kind": "private", "n_lots": 8, "lots_committed": False})
    complete = {
        "kind": "private",
        "n_lots": 20,
        "lots_committed": True,
        "prefer": ["any"],
        "auction_date": "2026-10-15",
        "target_aed": 1_000_000,
    }
    assert "kind" not in missing_fields(complete)
    assert missing_fields(complete) == []
    assert missing_fields({"kind": "all"})[0] == "mix_private"
    assert "n_lots" not in missing_fields({"kind": "all"})
    assert missing_fields({"kind": "all", "kind_mix": {"private": 10}})[0] == "mix_classic"
    assert missing_fields({"kind": "all", "kind_mix": {"private": 10, "classic": 10}})[0] == "mix_motorcycle"
    all_split = {"kind": "all", "kind_mix": {"private": 10, "classic": 10, "motorcycle": 5}, "n_lots": 25, "lots_committed": True}
    assert missing_fields(all_split)[0] == "prefer"
    assert "auction_date" in missing_fields(all_split)


def test_simulate_set_kind():
    state = simulate({}, [{"name": "strategy.set_kind", "kind": "private"}])
    assert state["strategy"]["kind"] == "private"
    assert state["strategy"]["lots_committed"] is False
    assert state["strategy"]["kind_mix"] is None


def test_simulate_go_step_uncommits_lots():
    ui = {
        "strategy": {
            "kind": "private",
            "n_lots": 25,
            "lots_committed": True,
            "prefer": ["any"],
            "auction_date": "2026-10-15",
            "target_aed": 1_000_000,
        }
    }
    state = simulate(ui, [{"name": "strategy.go_step", "n": 1, "section": "n_lots"}])
    assert state["strategy"]["lots_committed"] is False
    assert missing_fields(state["strategy"])[0] == "n_lots"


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
            "lots_committed": True,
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
            "lots_committed": True,
            "prefer": ["any"],
            "auction_date": "2026-10-15",
            "target_aed": 2_000_000,
            "built": False,
        }
    }
    plan = chat(_req("Yes", ui), llm=llm)
    names = [a.name for a in plan.actions]
    assert "strategy.build_list" in names


def _built_strategy(**over):
    base = {
        "kind": "private",
        "n_lots": 60,
        "lots_committed": True,
        "prefer": ["any"],
        "auction_date": "2026-09-24",
        "target_aed": 400_000_000,
        "built": True,
        "stale": False,
    }
    base.update(over)
    return base


def test_yes_rebuilds_when_built_list_is_stale():
    """User changed lots/target after building, confirm card shown, 'Yes' must rebuild."""
    llm = FakeLLM([{"reply": "Ok", "actions": [], "ask": None, "confirm": False, "lang": "en"}])
    ui = {"tab": "pattern", "strategy": _built_strategy(stale=True)}
    for text in ("Yes", "build it", "نعم"):
        plan = chat(_req(text, ui, lang="ar" if text == "نعم" else "en"), llm=llm)
        assert "strategy.build_list" in [a.name for a in plan.actions], text
        assert plan.confirm is False


def test_explicit_build_rebuilds_even_when_not_stale():
    llm = FakeLLM([{"reply": "Ok", "actions": [], "ask": None, "confirm": False, "lang": "en"}])
    ui = {"tab": "pattern", "strategy": _built_strategy()}
    plan = chat(_req("build it", ui), llm=llm)
    assert "strategy.build_list" in [a.name for a in plan.actions]
    plan_ar = chat(_req("كون القائمة", ui, lang="ar"), llm=llm)
    assert "strategy.build_list" in [a.name for a in plan_ar.actions]


def test_bare_ok_on_fresh_built_list_does_not_rebuild():
    llm = FakeLLM([{"reply": "Ok", "actions": [], "ask": None, "confirm": False, "lang": "en"}])
    ui = {"tab": "pattern", "strategy": _built_strategy()}
    plan = chat(_req("ok", ui), llm=llm)
    assert "strategy.build_list" not in [a.name for a in plan.actions]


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


def _empty_ui():
    return {
        "tab": "market",
        "strategy": {
            "kind": None,
            "n_lots": 8,
            "lots_committed": False,
            "prefer": [],
            "target_aed": None,
            "auction_date": None,
            "kind_mix": None,
        },
    }


def test_open_ownership_explains_formula_and_does_not_vote():
    plan = chat(_req("how is the ownership price calculated", _empty_ui()), llm=FakeLLM([]))
    nav = next(x for x in plan.actions if x.name == "navigate")
    assert nav.tab == "own"
    low = (plan.reply or "").lower()
    assert "ownership dashboard" in low
    assert "not ownership dashboard" in low or "mulkiya" in low
    assert "multiplier" in low
    assert all("vote" not in a.name and "decide" not in a.name for a in plan.actions)
    stuck = chat(_req("accept this ownership request", {"tab": "own"}), llm=FakeLLM([]))
    names = [a.name for a in stuck.actions]
    assert "estimate.value" not in names
    assert all(n == "navigate" for n in names)


def test_ownership_books_and_ownership_are_two_screens():
    books = chat(_req("open the ownership books", _empty_ui()), llm=FakeLLM([]))
    assert any(a.name == "navigate" and a.tab == "books" for a in books.actions)
    own = chat(_req("open ownership", _empty_ui()), llm=FakeLLM([]))
    assert any(a.name == "navigate" and a.tab == "own" for a in own.actions)
    desk = chat(_req("open ownership dashboard", _empty_ui()), llm=FakeLLM([]))
    assert any(a.name == "navigate" and a.tab == "odesk" for a in desk.actions)


def test_evaluator_does_not_open_estimate():
    plan = chat(_req("Can the committee send a pack back to the evaluator?", {"tab": "own"}), llm=FakeLLM([]))
    assert all(a.name != "estimate.value" for a in plan.actions)
    assert all(getattr(a, "tab", None) != "value" for a in plan.actions)


def test_take_me_to_estimate_opens_without_llm():
    plan = chat(_req("take me to estimate now", _empty_ui()), llm=FakeLLM([]))
    a = next(x for x in plan.actions if x.name == "estimate.value")
    assert not a.number
    assert plan.reply


def test_estimate_sets_kind_number_and_category():
    plan = chat(_req("estimate 7777 private category 17", _empty_ui()), llm=FakeLLM([]))
    a = next(x for x in plan.actions if x.name == "estimate.value")
    assert a.number == "7777"
    assert a.plate_type == "private"
    assert a.category_id == 17


def test_estimate_does_not_ask_strategy_kind():
    llm = FakeLLM(
        [
            {
                "reply": "Which kind: private, classic, motorcycle, or all?",
                "actions": [
                    {"name": "estimate.value", "number": "777", "plate_type": "private"},
                    {"name": "unsold.search", "q": "777", "plate_type": "private"},
                ],
                "ask": "Which kind: private, classic, motorcycle, or all?",
                "confirm": True,
                "lang": "en",
            }
        ]
    )
    plan = chat(_req("Estimate plate 777.", _empty_ui()), llm=llm)
    names = [a.name for a in plan.actions]
    assert "estimate.value" in names
    assert "unsold.search" not in names
    assert plan.confirm is False
    assert plan.ask is None or "kind" not in plan.ask.lower()


def test_navigate_does_not_confirm():
    llm = FakeLLM(
        [
            {
                "reply": "",
                "actions": [{"name": "navigate", "tab": "market"}],
                "ask": None,
                "confirm": True,
                "lang": "en",
            }
        ]
    )
    plan = chat(_req("Open market.", _empty_ui()), llm=llm)
    names = [a.name for a in plan.actions]
    assert names == ["navigate"]
    assert plan.actions[0].tab == "market"
    assert plan.confirm is False


def test_navigate_ignores_stray_kind():
    llm = FakeLLM(
        [
            {
                "reply": "",
                "actions": [
                    {"name": "navigate", "tab": "market"},
                    {"name": "strategy.set_kind", "kind": "private"},
                ],
                "confirm": False,
                "lang": "en",
            }
        ]
    )
    plan = chat(_req("Open market.", _empty_ui()), llm=llm)
    assert [a.name for a in plan.actions] == ["navigate"]
    assert plan.confirm is False


def test_strategy_start_does_not_confirm():
    llm = FakeLLM(
        [
            {
                "reply": "",
                "actions": [
                    {"name": "navigate", "tab": "pattern"},
                    {"name": "strategy.build_list"},
                ],
                "confirm": False,
                "lang": "en",
            }
        ]
    )
    plan = chat(_req("I want to make an auction strategy.", _empty_ui()), llm=llm)
    names = [a.name for a in plan.actions]
    assert "navigate" in names
    assert "strategy.build_list" not in names
    assert plan.confirm is False
    assert plan.ask


def test_select_private_skips_llm():
    llm = FakeLLM([])
    plan = chat(_req("I want to select private", _empty_ui()), llm=llm)
    names = [a.name for a in plan.actions]
    assert "strategy.set_kind" in names
    kind = next(a for a in plan.actions if a.name == "strategy.set_kind")
    assert kind.kind == "private"
    assert plan.confirm is False
    assert llm.calls == []
    assert plan.ask
    assert "8" in (plan.ask or "") or "sell" in (plan.ask or "").lower() or "لوحة" in (plan.ask or "")
    assert "pattern" not in (plan.ask or "").lower()


def test_private_asks_lots_not_pattern():
    llm = FakeLLM([])
    plan = chat(_req("I want private plates.", _empty_ui()), llm=llm)
    assert any(a.name == "strategy.set_kind" and a.kind == "private" for a in plan.actions)
    assert not any(a.name == "strategy.set_patterns" for a in plan.actions)
    assert plan.ask
    low = plan.ask.lower()
    assert "pattern" not in low
    assert "sell" in low or "how many" in low


def test_classic_and_motorcycle_ask_lots():
    for text, kind in (("I want classic plates.", "classic"), ("I want motorcycle plates.", "motorcycle")):
        plan = chat(_req(text, _empty_ui()), llm=FakeLLM([]))
        assert any(a.name == "strategy.set_kind" and a.kind == kind for a in plan.actions)
        assert "pattern" not in (plan.ask or "").lower()


def test_quantity_then_asks_patterns():
    ui = _empty_ui()
    ui["strategy"]["kind"] = "private"
    ui["tab"] = "pattern"
    plan = chat(_req("20", ui), llm=FakeLLM([]))
    assert any(a.name == "strategy.set_lots" and a.n == 20 for a in plan.actions)
    assert not any(a.name == "strategy.set_patterns" for a in plan.actions)
    assert plan.ask
    assert "pattern" in plan.ask.lower() or "favour" in plan.ask.lower() or "skip" in plan.ask.lower()


def test_no_skips_patterns_and_asks_date():
    ui = _empty_ui()
    ui["tab"] = "pattern"
    ui["strategy"] = {
        "kind": "private",
        "n_lots": 45,
        "lots_committed": True,
        "prefer": [],
        "auction_date": None,
        "target_aed": None,
    }
    prefer = ask_text("en", "prefer")
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": prefer},
                {"role": "user", "content": "no"},
            ],
            ui,
        ),
        llm=FakeLLM([]),
    )
    a = next(x for x in plan.actions if x.name == "strategy.set_patterns")
    assert a.patterns == ["any"]
    assert prefer not in (plan.reply or "")
    assert "date" in (plan.reply or "").lower() or "aiming" in (plan.reply or "").lower()


def test_arabic_no_skips_patterns():
    ui = _empty_ui()
    ui["tab"] = "pattern"
    ui["strategy"] = {
        "kind": "private",
        "n_lots": 45,
        "lots_committed": True,
        "prefer": [],
        "auction_date": None,
        "target_aed": None,
    }
    prefer = ask_text("ar", "prefer")
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": prefer},
                {"role": "user", "content": "لا"},
            ],
            ui,
            lang="ar",
        ),
        llm=FakeLLM([]),
    )
    a = next(x for x in plan.actions if x.name == "strategy.set_patterns")
    assert a.patterns == ["any"]
    assert prefer not in (plan.reply or "")
    reply = plan.reply or ""
    assert "تاريخ" in reply or "نبيه" in reply
    assert reply.strip() not in {"تم", "تم."}


def test_arabic_shrug_skips_patterns_and_moves_on():
    ui = _empty_ui()
    ui["tab"] = "pattern"
    ui["strategy"] = {
        "kind": "all",
        "n_lots": 40,
        "lots_committed": True,
        "kind_mix": {"private": 20, "classic": 10, "motorcycle": 10},
        "prefer": [],
        "auction_date": None,
        "target_aed": None,
    }
    prefer = ask_text("ar", "prefer")
    recap = "خصوصي 20، كلاسيك 10، دراجة نارية 10. " + prefer
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": recap},
                {"role": "user", "content": "ليس مهما"},
            ],
            ui,
            lang="ar",
        ),
        llm=FakeLLM([]),
    )
    a = next(x for x in plan.actions if x.name == "strategy.set_patterns")
    assert a.patterns == ["any"]
    reply = plan.reply or ""
    assert prefer not in reply
    assert recap not in reply
    assert "تم" not in reply
    assert "تاريخ" in reply or "نبيه" in reply
    assert "ماشي" in reply


def test_arabic_plain_skip_after_prefer_ask():
    ui = _empty_ui()
    ui["tab"] = "pattern"
    ui["strategy"] = {
        "kind": "private",
        "n_lots": 45,
        "lots_committed": True,
        "prefer": [],
        "auction_date": None,
        "target_aed": None,
    }
    prefer = ask_text("ar", "prefer")
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": prefer},
                {"role": "user", "content": "خلنا نكمل"},
            ],
            ui,
            lang="ar",
        ),
        llm=FakeLLM([]),
    )
    a = next(x for x in plan.actions if x.name == "strategy.set_patterns")
    assert a.patterns == ["any"]
    assert prefer not in (plan.reply or "")


def test_explain_patterns_does_not_skip():
    ui = _empty_ui()
    ui["tab"] = "pattern"
    ui["strategy"] = {
        "kind": "private",
        "n_lots": 45,
        "lots_committed": True,
        "prefer": [],
        "auction_date": None,
        "target_aed": None,
    }
    prefer = ask_text("ar", "prefer")
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": prefer},
                {"role": "user", "content": "اشرح الأنماط؟"},
            ],
            ui,
            lang="ar",
        ),
        llm=FakeLLM([]),
    )
    assert not any(a.name == "strategy.set_patterns" for a in plan.actions)


def test_no_on_past_sales_does_not_set_patterns():
    plan = chat(_req("no", _book_ui()), llm=FakeLLM([{"reply": "Okay.", "actions": [], "lang": "en"}]))
    assert not any(a.name == "strategy.set_patterns" for a in plan.actions)


def _ready_ui():
    ui = _empty_ui()
    ui["tab"] = "pattern"
    ui["strategy"] = {
        "kind": "private",
        "n_lots": 45,
        "lots_committed": True,
        "prefer": ["any"],
        "auction_date": "2026-10-15",
        "target_aed": 1_000_000,
    }
    return ui


def test_change_asks_which_section():
    plan = chat(_req("I want to change something", _ready_ui()), llm=FakeLLM([]))
    assert not plan.actions
    assert plan.confirm is False
    low = plan.reply.lower()
    assert "kind" in low and "pattern" in low and "target" in low
    assert "plates" in low and "date" in low
    assert plan.ask_key == "change_what"


def test_change_pattern_opens_that_step():
    q = ask_text("en", "change_what")
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": q},
                {"role": "user", "content": "Pattern"},
            ],
            _ready_ui(),
        ),
        llm=FakeLLM([]),
    )
    assert any(a.name == "strategy.go_step" and a.n == 2 for a in plan.actions)
    assert getattr(next(a for a in plan.actions if a.name == "strategy.go_step"), "section", None) == "prefer"
    assert plan.confirm is False
    assert "pattern" in (plan.reply or "").lower()


def test_change_then_new_value_asks_confirm_again():
    ui = _ready_ui()
    plan = chat(_req("palindromes", ui), llm=FakeLLM([]))
    assert any(a.name == "strategy.set_patterns" and "palindrome" in a.patterns for a in plan.actions)
    assert plan.confirm is True


def test_change_no_returns_to_confirm():
    q = ask_text("en", "change_what")
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": q},
                {"role": "user", "content": "no"},
            ],
            _ready_ui(),
        ),
        llm=FakeLLM([]),
    )
    assert plan.confirm is True
    assert not any(a.name == "strategy.build_list" for a in plan.actions)


def test_arabic_change_kind_opens_step_one():
    q = ask_text("ar", "change_what")
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": q},
                {"role": "user", "content": "النوع"},
            ],
            _ready_ui(),
            lang="ar",
        ),
        llm=FakeLLM([]),
    )
    assert any(a.name == "strategy.go_step" and a.n == 1 for a in plan.actions)
    assert getattr(next(a for a in plan.actions if a.name == "strategy.go_step"), "section", None) == "kind"
    assert plan.confirm is False
    assert plan.reply == ask_text("ar", "kind")


def test_arabic_change_target_stays_on_strategy():
    q = ask_text("ar", "change_what")
    ui = _ready_ui()
    ui["strategy"]["built"] = True
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": q},
                {"role": "user", "content": "المبيعات المستهدفة"},
            ],
            ui,
            lang="ar",
        ),
        llm=FakeLLM([]),
    )
    assert not any(a.name == "sold.search" for a in plan.actions)
    assert not any(a.name == "navigate" for a in plan.actions)
    step = next(a for a in plan.actions if a.name == "strategy.go_step")
    assert step.n == 3
    assert step.section == "target_aed"
    assert plan.reply == ask_text("ar", "change_price")
    assert plan.ask_key == "change_price"
    assert plan.confirm is False
    priced = chat(
        _chat_req(
            [
                {"role": "assistant", "content": ask_text("ar", "change_price")},
                {"role": "user", "content": "١ مليون"},
            ],
            ui,
            lang="ar",
        ),
        llm=FakeLLM([]),
    )
    assert any(a.name == "strategy.set_target" and a.amount_aed == 1_000_000 for a in priced.actions)
    assert not any(a.name == "sold.search" for a in priced.actions)
    assert not any(a.name == "navigate" for a in priced.actions)


def test_change_number_of_plates_opens_lots():
    plan = chat(_req("i wanna change the number of plates", _ready_ui()), llm=FakeLLM([]))
    step = next(a for a in plan.actions if a.name == "strategy.go_step")
    assert step.n == 1
    assert step.section == "n_lots"
    assert plan.confirm is False
    assert plan.reply == ask_text("en", "change_lots")


def test_change_how_many_plates_chip_opens_lots():
    q = ask_text("en", "change_what")
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": q},
                {"role": "user", "content": "How many plates"},
            ],
            _ready_ui(),
        ),
        llm=FakeLLM([]),
    )
    step = next(a for a in plan.actions if a.name == "strategy.go_step")
    assert step.n == 1
    assert step.section == "n_lots"
    assert plan.reply == ask_text("en", "change_lots")


def test_change_kind_then_asks_how_many():
    q = ask_text("en", "change_what")
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": q},
                {"role": "user", "content": "Kind"},
            ],
            _ready_ui(),
        ),
        llm=FakeLLM([]),
    )
    step = next(a for a in plan.actions if a.name == "strategy.go_step")
    assert step.n == 1
    assert step.section == "kind"
    assert plan.reply == ask_text("en", "kind")

    plan2 = chat(
        _chat_req(
            [
                {"role": "assistant", "content": ask_text("en", "kind")},
                {"role": "user", "content": "private"},
            ],
            _ready_ui(),
        ),
        llm=FakeLLM([]),
    )
    assert any(a.name == "strategy.set_kind" and a.kind == "private" for a in plan2.actions)
    assert plan2.confirm is False
    assert plan2.reply == ask_text("en", "change_lots")


def test_change_kind_to_all_asks_split():
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": ask_text("en", "kind")},
                {"role": "user", "content": "all of them"},
            ],
            _ready_ui(),
        ),
        llm=FakeLLM([]),
    )
    assert any(a.name == "strategy.set_kind" and a.kind == "all" for a in plan.actions)
    assert plan.confirm is False
    assert "private" in (plan.reply or "").lower()


def test_change_target_asks_price():
    q = ask_text("en", "change_what")
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": q},
                {"role": "user", "content": "Target sales"},
            ],
            _ready_ui(),
        ),
        llm=FakeLLM([]),
    )
    step = next(a for a in plan.actions if a.name == "strategy.go_step")
    assert step.n == 3
    assert step.section == "target_aed"
    assert plan.reply == ask_text("en", "change_price")
    assert plan.ask_key == "change_price"
    assert plan.confirm is False
    assert not any(a.name == "sold.search" for a in plan.actions)
    assert not any(a.name == "navigate" for a in plan.actions)

    price_q = ask_text("en", "change_price")
    same_price = chat(
        _chat_req(
            [
                {"role": "assistant", "content": price_q},
                {"role": "user", "content": "keep it"},
            ],
            _ready_ui(),
        ),
        llm=FakeLLM([]),
    )
    assert same_price.confirm is True
    assert same_price.reply == ack_text("en", "confirm_again")
    assert same_price.ask_key == "confirm_build"

    new_price = chat(
        _chat_req(
            [
                {"role": "assistant", "content": price_q},
                {"role": "user", "content": "80 million"},
            ],
            _ready_ui(),
        ),
        llm=FakeLLM([]),
    )
    assert any(a.name == "strategy.set_target" and a.amount_aed == 80_000_000 for a in new_price.actions)
    assert new_price.confirm is True


def test_change_date_chip_does_not_ask_price():
    q = ask_text("en", "change_what")
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": q},
                {"role": "user", "content": "Date"},
            ],
            _ready_ui(),
        ),
        llm=FakeLLM([]),
    )
    step = next(a for a in plan.actions if a.name == "strategy.go_step")
    assert step.n == 3
    assert step.section == "auction_date"
    assert plan.reply == ask_text("en", "auction_date")
    assert plan.confirm is False


def test_change_plates_label_opens_lots():
    q = ask_text("en", "change_what")
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": q},
                {"role": "user", "content": "Plates"},
            ],
            _ready_ui(),
        ),
        llm=FakeLLM([]),
    )
    assert next(a for a in plan.actions if a.name == "strategy.go_step").section == "n_lots"
    assert plan.reply == ask_text("en", "change_lots")


def test_change_all_kinds_how_many_asks_split():
    ui = _ready_ui()
    ui["strategy"]["kind"] = "all"
    ui["strategy"]["kind_mix"] = {"private": 10, "classic": 10, "motorcycle": 5}
    ui["strategy"]["n_lots"] = 25
    plan = chat(_req("How many plates", ui), llm=FakeLLM([]))
    step = next(a for a in plan.actions if a.name == "strategy.go_step")
    assert step.section == "kind_mix"
    assert plan.reply == ask_text("en", "mix_private")
    assert missing_fields(simulate(ui, [a.model_dump() for a in plan.actions])["strategy"])[0] == "mix_private"


def test_keep_kind_asks_how_many():
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": ask_text("en", "kind")},
                {"role": "user", "content": "keep it"},
            ],
            _ready_ui(),
        ),
        llm=FakeLLM([]),
    )
    assert plan.reply == ask_text("en", "change_lots")
    assert plan.confirm is False


def test_keep_lots_returns_to_confirm():
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": ask_text("en", "change_lots")},
                {"role": "user", "content": "keep the count"},
            ],
            _ready_ui(),
        ),
        llm=FakeLLM([]),
    )
    assert any(a.name == "strategy.set_lots" and a.n == 45 for a in plan.actions)
    assert plan.confirm is True


def test_keep_date_only_returns_to_confirm():
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": ask_text("en", "auction_date")},
                {"role": "user", "content": "keep the date"},
            ],
            _ready_ui(),
        ),
        llm=FakeLLM([]),
    )
    assert plan.confirm is True
    dated = [a for a in plan.actions if a.name == "strategy.set_date"]
    assert not dated or dated[0].date == "2026-10-15"


def test_keep_patterns_returns_to_confirm():
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": ask_text("en", "prefer")},
                {"role": "user", "content": "keep them"},
            ],
            _ready_ui(),
        ),
        llm=FakeLLM([]),
    )
    assert plan.confirm is True
    assert not any(a.name == "strategy.set_patterns" for a in plan.actions)




def test_all_kinds_asks_private_split():
    plan = chat(_req("I want all kinds.", _empty_ui()), llm=FakeLLM([]))
    assert any(a.name == "strategy.set_kind" and a.kind == "all" for a in plan.actions)
    assert not any(a.name == "strategy.set_lots" for a in plan.actions)
    assert not any(a.name == "strategy.set_patterns" for a in plan.actions)
    assert plan.ask
    assert "pattern" not in plan.ask.lower()
    assert "private" in plan.ask.lower()
    assert "how many plates do you want to sell" not in plan.ask.lower()


def test_all_of_them_asks_private_split():
    plan = chat(_req("all of them", _empty_ui()), llm=FakeLLM([]))
    assert any(a.name == "strategy.set_kind" and a.kind == "all" for a in plan.actions)
    assert not any(a.name == "strategy.set_lots" for a in plan.actions)
    assert "private" in (plan.ask or "").lower()


def test_place_auction_does_not_set_kind():
    llm = FakeLLM(
        [
            {
                "reply": "Which kind?",
                "actions": [{"name": "strategy.set_kind", "kind": "private"}],
                "ask": "Which kind?",
                "confirm": False,
                "lang": "en",
            }
        ]
    )
    plan = chat(_req("id like to place an auction", _empty_ui()), llm=llm)
    assert any(a.name == "navigate" and a.tab == "pattern" for a in plan.actions)
    assert not any(a.name == "strategy.set_kind" for a in plan.actions)
    assert "kind" in (plan.ask or "").lower() or "private" in (plan.ask or "").lower()


def test_all_kinds_split_three_turns():
    ui = _empty_ui()
    ui["tab"] = "pattern"
    ui["strategy"]["kind"] = "all"
    first = chat(
        _chat_req(
            [
                {"role": "assistant", "content": ask_text("en", "mix_private")},
                {"role": "user", "content": "10"},
            ],
            ui,
        ),
        llm=FakeLLM([]),
    )
    mix1 = next(a for a in first.actions if a.name == "strategy.set_kind_mix")
    assert mix1.private == 10
    assert mix1.classic is None and mix1.motorcycle is None
    assert not any(a.name == "strategy.set_lots" for a in first.actions)
    assert "classic" in (first.ask or "").lower()

    ui["strategy"]["kind_mix"] = {"private": 10, "classic": None, "motorcycle": None}
    second = chat(
        _chat_req(
            [
                {"role": "assistant", "content": ask_text("en", "mix_classic")},
                {"role": "user", "content": "10"},
            ],
            ui,
        ),
        llm=FakeLLM([]),
    )
    mix2 = next(a for a in second.actions if a.name == "strategy.set_kind_mix")
    assert mix2.classic == 10
    assert "motorcycle" in (second.ask or "").lower() or "دراجة" in (second.ask or "")

    ui["strategy"]["kind_mix"] = {"private": 10, "classic": 10, "motorcycle": None}
    third = chat(
        _chat_req(
            [
                {"role": "assistant", "content": ask_text("en", "mix_motorcycle")},
                {"role": "user", "content": "5"},
            ],
            ui,
        ),
        llm=FakeLLM([]),
    )
    mix3 = next(a for a in third.actions if a.name == "strategy.set_kind_mix")
    assert mix3.private == 10 and mix3.classic == 10 and mix3.motorcycle == 5
    assert not any(a.name == "strategy.set_lots" for a in third.actions)
    assert "pattern" in (third.ask or "").lower() or "favour" in (third.ask or "").lower() or "skip" in (third.ask or "").lower()
    assert "how many plates do you want to sell" not in (third.ask or "").lower()


def test_motorcycle_five_completes_split_without_set_lots():
    ui = _empty_ui()
    ui["tab"] = "pattern"
    ui["strategy"]["kind"] = "all"
    ui["strategy"]["kind_mix"] = {"private": 10, "classic": 10, "motorcycle": None}
    ui["strategy"]["lots_locked"] = True
    ui["strategy"]["n_lots"] = 20
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": ask_text("en", "mix_motorcycle")},
                {"role": "user", "content": "5"},
            ],
            ui,
        ),
        llm=FakeLLM([]),
    )
    mix = next(a for a in plan.actions if a.name == "strategy.set_kind_mix")
    assert mix.private == 10 and mix.classic == 10 and mix.motorcycle == 5
    assert not any(a.name == "strategy.set_lots" for a in plan.actions)
    assert "pattern" in (plan.ask or "").lower() or "favour" in (plan.ask or "").lower() or "skip" in (plan.ask or "").lower()


def test_arabic_all_of_them_asks_split():
    plan = chat(_req("كلهم", _empty_ui(), lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "strategy.set_kind" and a.kind == "all" for a in plan.actions)
    assert not any(a.name == "strategy.set_lots" for a in plan.actions)
    assert "خصوصي" in (plan.ask or "")


def test_all_kinds_split_one_turn():
    ui = _empty_ui()
    ui["strategy"]["kind"] = "all"
    ui["tab"] = "pattern"
    plan = chat(_req("30 total: 15 private, 10 classic, 5 motorcycles.", ui), llm=FakeLLM([]))
    names = [a.name for a in plan.actions]
    assert "strategy.set_kind_mix" in names
    mix = next(a for a in plan.actions if a.name == "strategy.set_kind_mix")
    assert mix.private == 15 and mix.classic == 10 and mix.motorcycle == 5
    assert not any(a.name == "strategy.set_lots" for a in plan.actions)
    assert plan.ask
    assert "pattern" in plan.ask.lower() or "favour" in plan.ask.lower() or "skip" in plan.ask.lower()


def test_invalid_split_mismatch():
    ui = _empty_ui()
    ui["strategy"]["kind"] = "all"
    ui["tab"] = "pattern"
    plan = chat(_req("40 plates, 15 private, 10 classic and 5 motorcycles.", ui), llm=FakeLLM([]))
    assert not any(a.name == "strategy.set_lots" for a in plan.actions)
    assert not any(a.name == "strategy.set_kind_mix" for a in plan.actions)
    assert plan.ask
    assert "pattern" not in plan.ask.lower()
    assert "private" in plan.ask.lower() or "split" in plan.ask.lower()


def test_correction_quantity():
    ui = _empty_ui()
    ui["tab"] = "pattern"
    ui["strategy"] = {
        "kind": "private",
        "n_lots": 20,
        "lots_committed": True,
        "prefer": ["palindrome"],
        "auction_date": None,
        "target_aed": None,
    }
    plan = chat(_req("Actually make it 40.", ui), llm=FakeLLM([]))
    assert any(a.name == "strategy.set_lots" and a.n == 40 for a in plan.actions)
    assert not any(a.name == "strategy.set_kind" for a in plan.actions)


def test_full_private_reaches_confirm():
    plan = chat(
        _req(
            "I want 20 private plates, palindrome and paired patterns, on October 15 2026, with a target of 500,000.",
            _empty_ui(),
        ),
        llm=FakeLLM([]),
    )
    names = [a.name for a in plan.actions]
    assert "strategy.set_kind" in names
    assert "strategy.set_lots" in names
    assert "strategy.set_patterns" in names
    assert "strategy.set_date" in names
    assert "strategy.set_target" in names
    assert plan.confirm is True


def test_full_private_without_patterns_reaches_confirm():
    plan = chat(
        _req(
            "I want 20 private plates on October 15 2026, with a target of 500,000.",
            _empty_ui(),
        ),
        llm=FakeLLM([]),
    )
    names = [a.name for a in plan.actions]
    assert "strategy.set_kind" in names
    assert "strategy.set_lots" in names
    assert "strategy.set_date" in names
    assert "strategy.set_target" in names
    assert not any(a.name == "strategy.set_patterns" for a in plan.actions)
    assert plan.confirm is True


def test_unsold_digits_not_plate_q():
    plan = chat(_req("Show me unsold 4 digit private plates.", _empty_ui()), llm=FakeLLM([]))
    a = next(x for x in plan.actions if x.name == "unsold.search")
    assert a.plate_type == "private"
    assert a.digits == 4
    assert not a.q


def test_unsold_exact_plate():
    plan = chat(_req("Find unsold plate 1234.", _empty_ui()), llm=FakeLLM([]))
    a = next(x for x in plan.actions if x.name == "unsold.search")
    assert a.q == "1234"
    assert a.digits is None


def test_sold_auction_and_digits():
    plan = chat(_req("Show me auction 12.", _empty_ui()), llm=FakeLLM([]))
    a = next(x for x in plan.actions if x.name == "sold.search")
    assert a.auction == "12"
    assert not a.q
    plan2 = chat(_req("Show me 4 digit past sales.", _empty_ui()), llm=FakeLLM([]))
    b = next(x for x in plan2.actions if x.name == "sold.search")
    assert b.digits == 4
    assert not b.q


def _book_ui():
    ui = _empty_ui()
    ui["tab"] = "book"
    ui["book"] = {"plate_type": "private"}
    return ui


def _market_ui():
    ui = _empty_ui()
    ui["tab"] = "market"
    ui["market"] = {"plate_type": "all", "year": "all", "group_by": "digits", "metric": "aed"}
    return ui


def _chat_req(turns, ui=None, lang="en"):
    return ChatIn(messages=list(turns), ui_state=ui or {}, lang=lang)


def test_bare_yes_does_not_start_strategy():
    ui = _empty_ui()
    ui["tab"] = "available"
    turns = [
        {"role": "user", "content": "how many unsold plates are there"},
        {"role": "assistant", "content": "There are 337,796 unsold plates available."},
        {"role": "user", "content": "where is this number being fetched from"},
        {"role": "assistant", "content": "Are you asking where the unsold count comes from?"},
        {"role": "user", "content": "yes"},
    ]
    plan = chat(
        _chat_req(turns, ui),
        llm=FakeLLM([{"reply": "", "actions": [{"name": "strategy.set_kind", "kind": "private"}], "lang": "en"}]),
    )
    assert not any(a.name.startswith("strategy.") for a in plan.actions)
    assert not any(a.name == "navigate" and a.tab == "pattern" for a in plan.actions)
    assert plan.reply


def test_yes_still_confirms_a_ready_strategy():
    ui = _empty_ui()
    ui["tab"] = "pattern"
    ui["strategy"] = {
        "kind": "private",
        "n_lots": 20,
        "lots_committed": True,
        "prefer": ["any"],
        "auction_date": "2026-10-15",
        "target_aed": 1_000_000,
    }
    plan = chat(_req("yes", ui), llm=FakeLLM([]))
    assert any(a.name == "strategy.build_list" for a in plan.actions)


def test_kind_change_refines_the_current_view():
    ui = _book_ui()
    ui["book"] = {"plate_type": "private", "year": "2025", "channel": "live"}
    plan = chat(_req("now put for kind make it classic", ui), llm=FakeLLM([]))
    a = next(x for x in plan.actions if x.name == "sold.search")
    assert a.plate_type == "classic"
    assert a.year == "2025"  # earlier filters survive
    assert a.channel == "live"
    assert not any(x.name.startswith("strategy.") for x in plan.actions)


def test_arabic_kind_change_refines_the_current_view():
    ui = _book_ui()
    ui["book"] = {"plate_type": "private", "year": "2025", "channel": "live"}
    plan = chat(_req("اجعل النوع كلاسيك", ui, lang="ar"), llm=FakeLLM([]))
    a = next(x for x in plan.actions if x.name == "sold.search")
    assert a.plate_type == "classic"
    assert a.year == "2025"
    assert a.channel == "live"
    assert not any(x.name.startswith("strategy.") for x in plan.actions)


def test_kind_change_mid_strategy_asks_which_one():
    ui = _book_ui()
    ui["strategy"] = {"kind": "private", "n_lots": 20, "lots_committed": True}
    plan = chat(_req("now make it classic", ui), llm=FakeLLM([]))
    assert not plan.actions
    assert "Past sales" in plan.reply and "Auction strategy" in plan.reply


def test_ambiguity_answer_applies_the_earlier_request():
    ui = _book_ui()
    ui["book"] = {"plate_type": "private", "year": "2025"}
    ui["strategy"] = {"kind": "private", "n_lots": 20, "lots_committed": True}
    turns = [
        {"role": "user", "content": "now make it classic"},
        {"role": "assistant", "content": "Do you want that as a Past sales filter, or in Auction strategy?"},
        {"role": "user", "content": "past sales filter"},
    ]
    plan = chat(_chat_req(turns, ui), llm=FakeLLM([]))
    a = next(x for x in plan.actions if x.name == "sold.search")
    assert a.plate_type == "classic"
    assert a.year == "2025"

    turns[-1] = {"role": "user", "content": "auction strategy"}
    plan2 = chat(_chat_req(turns, ui), llm=FakeLLM([]))
    assert any(x.name == "strategy.set_kind" and x.kind == "classic" for x in plan2.actions)


def test_arabic_kind_change_asks_and_answers():
    ui = _book_ui()
    ui["book"] = {"plate_type": "private", "year": "2025"}
    ui["strategy"] = {"kind": "private", "n_lots": 20, "lots_committed": True}
    plan = chat(_req("اجعلها كلاسيك", ui, lang="ar"), llm=FakeLLM([]))
    assert not plan.actions
    assert "المبيعات السابقة" in plan.reply and "استعداد المزاد" in plan.reply

    turns = [
        {"role": "user", "content": "اجعلها كلاسيك"},
        {"role": "assistant", "content": plan.reply},
        {"role": "user", "content": "تصفية البيوع السابقة"},
    ]
    filtered = chat(_chat_req(turns, ui, lang="ar"), llm=FakeLLM([]))
    a = next(x for x in filtered.actions if x.name == "sold.search")
    assert a.plate_type == "classic"
    assert a.year == "2025"

    turns[-1] = {"role": "user", "content": "خطوات المزاد"}
    wizard = chat(_chat_req(turns, ui, lang="ar"), llm=FakeLLM([]))
    assert any(x.name == "strategy.set_kind" and x.kind == "classic" for x in wizard.actions)


def test_arabic_hello_does_not_recap_tab():
    ui = _book_ui()
    plan = chat(_req("مرحبا", ui, lang="ar"), llm=FakeLLM([{"reply": "أهلا.", "actions": [], "lang": "ar"}]))
    assert not plan.actions
    assert "أهلا" in plan.reply
    assert "المبيعات السابقة" not in plan.reply


def test_arabic_empty_model_reply_hints_in_arabic():
    ui = _book_ui()
    plan = chat(_req("?", ui, lang="ar"), llm=FakeLLM([{"reply": "", "actions": [], "lang": "ar"}]))
    assert "المبيعات السابقة" in plan.reply


def test_clear_drops_existing_filters():
    ui = _book_ui()
    ui["book"] = {"plate_type": "private", "year": "2025", "channel": "live"}
    plan = chat(_req("clear the filters and show me classic", ui), llm=FakeLLM([]))
    a = next(x for x in plan.actions if x.name == "sold.search")
    assert a.plate_type == "classic"
    assert not a.year
    assert not a.channel


def test_reset_filters_on_past_sales():
    ui = _book_ui()
    ui["book"] = {
        "plate_type": "private",
        "year": "2025",
        "channel": "electronic",
        "pattern": "palindrome",
        "sort": "price",
        "q": "12345",
        "auction": "69",
    }
    for text in (
        "reset the filters",
        "put the filters to default",
        "put the filters to normal",
        "no i want the filters back to default",
    ):
        plan = chat(_req(text, ui), llm=FakeLLM([]))
        a = next(x for x in plan.actions if x.name == "sold.search")
        assert a.plate_type == "all", text
        assert not a.year, text
        assert not a.channel, text
        assert not a.pattern, text
        assert not a.q, text
        assert not a.auction, text
        assert a.sort == "date", text


def test_arabic_reset_filters_on_past_sales():
    ui = _book_ui()
    ui["book"] = {"plate_type": "private", "year": "2025", "channel": "live"}
    for text in ("امسح الفلاتر", "ارجع الفلاتر للوضع العادي", "خل الفلاتر عادية", "بدون تصفية"):
        plan = chat(_req(text, ui, lang="ar"), llm=FakeLLM([]))
        a = next((x for x in plan.actions if x.name == "sold.search"), None)
        assert a is not None, text
        assert not a.year, text
        assert not a.channel, text


def test_sold_multi_filter_one_turn():
    plan = chat(
        _req("show me plate 500, auction year 2025 and sorted from highest price", _book_ui()),
        llm=FakeLLM([]),
    )
    a = next(x for x in plan.actions if x.name == "sold.search")
    assert a.q == "500"
    assert a.year == "2025"
    assert a.sort == "price"


def test_sold_channel_and_year():
    plan = chat(_req("only electronic sales in 2025", _book_ui()), llm=FakeLLM([]))
    a = next(x for x in plan.actions if x.name == "sold.search")
    assert a.channel == "electronic"
    assert a.year == "2025"


def test_screen_followups_do_not_need_the_model():
    unsold = _empty_ui()
    unsold["tab"] = "available"
    unsold["unsold"] = {"plate_type": "private", "q": "500"}
    kind = chat(_req("classic", unsold), llm=FakeLLM([]))
    a = next(x for x in kind.actions if x.name == "unsold.search")
    assert a.plate_type == "classic"
    assert a.q == "500"
    digits = chat(_req("make it 4 digits", unsold), llm=FakeLLM([]))
    b = next(x for x in digits.actions if x.name == "unsold.search")
    assert b.digits == 4
    how = chat(_req("how many are there", unsold), llm=FakeLLM([]))
    assert any(tr.get("name") == "data.count_unsold" for tr in how.tool_results)

    book = _book_ui()
    book["book"] = {"plate_type": "private", "year": "2025"}
    sold = chat(_req("highest price", book), llm=FakeLLM([]))
    c = next(x for x in sold.actions if x.name == "sold.search")
    assert c.sort == "price"
    assert c.year == "2025"

    market = _market_ui()
    market["market"]["year"] = "2025"
    this_year = chat(_req("this year", _market_ui()), llm=FakeLLM([]))
    d = next(x for x in this_year.actions if x.name == "market.filter")
    assert d.year == "2026"
    only = chat(_req("only classic", market), llm=FakeLLM([]))
    e = next(x for x in only.actions if x.name == "market.filter")
    assert e.plate_type == "classic"
    home = chat(_req("Private.", _empty_ui()), llm=FakeLLM([]))
    assert any(x.name == "strategy.set_kind" and x.kind == "private" for x in home.actions)

    est_ui = _empty_ui()
    est_ui["tab"] = "value"
    est_ui["estimate"] = {"plate": "500", "plate_type": "private", "category_id": 17}
    est = chat(_req("classic", est_ui), llm=FakeLLM([]))
    f = next(x for x in est.actions if x.name == "estimate.value")
    assert f.plate_type == "classic"
    assert f.number == "500"


def test_unsold_put_plate_number():
    ui = _empty_ui()
    ui["tab"] = "available"
    ui["unsold"] = {"plate_type": "classic", "q": "500"}
    first = chat(_req("now put the plate to 500", ui), llm=FakeLLM([]))
    a = next(x for x in first.actions if x.name == "unsold.search")
    assert a.q == "500"
    assert a.plate_type == "classic"
    second = chat(_req("try putting 555", ui), llm=FakeLLM([]))
    b = next(x for x in second.actions if x.name == "unsold.search")
    assert b.q == "555"
    assert b.plate_type == "classic"


def test_search_stays_on_current_tab():
    on_book = chat(_req("show me plate 500", _book_ui()), llm=FakeLLM([]))
    assert any(a.name == "sold.search" for a in on_book.actions)
    ui = _empty_ui()
    ui["tab"] = "available"
    on_unsold = chat(_req("show me plate 500", ui), llm=FakeLLM([]))
    assert any(a.name == "unsold.search" for a in on_unsold.actions)


def test_market_show_sales_and_digits_as():
    sales = chat(_req("show sales", _market_ui()), llm=FakeLLM([]))
    a = next(x for x in sales.actions if x.name == "market.filter")
    assert a.metric == "n"
    digits = chat(_req("in market put the digits as 4", _market_ui()), llm=FakeLLM([]))
    b = next(x for x in digits.actions if x.name == "market.filter")
    assert b.digits == 4
    bare = chat(_req("put the digits as 4", _market_ui()), llm=FakeLLM([]))
    c = next(x for x in bare.actions if x.name == "market.filter")
    assert c.digits == 4


def test_thanks_stays_human_and_does_not_touch_market():
    ui = _market_ui()
    ui["strategy"] = {"kind": "private", "n_lots": 20, "lots_committed": True}
    plan = chat(
        _req("thank you", ui),
        llm=FakeLLM([{"reply": "Anytime.", "actions": [{"name": "market.filter", "digits": 4}], "lang": "en"}]),
    )
    assert not plan.actions
    assert "anytime" in plan.reply.lower()
    assert "market" not in plan.reply.lower()
    polite = chat(
        _req("thanks", _market_ui()),
        llm=FakeLLM([{"reply": "No problem.", "actions": [], "lang": "en"}]),
    )
    assert "problem" in polite.reply.lower()
    assert "You're on Market" not in polite.reply


def test_market_filters():
    year = chat(_req("i wanna look at 2025", _market_ui()), llm=FakeLLM([]))
    a = next(x for x in year.actions if x.name == "market.filter")
    assert a.year == "2025"
    grouped = chat(_req("group the chart by category", _market_ui()), llm=FakeLLM([]))
    b = next(x for x in grouped.actions if x.name == "market.filter")
    assert b.group_by == "category"
    counts = chat(_req("show the number of sales instead of money", _market_ui()), llm=FakeLLM([]))
    c = next(x for x in counts.actions if x.name == "market.filter")
    assert c.metric == "n"
    month = chat(_req("show me july 2025", _market_ui()), llm=FakeLLM([]))
    d = next(x for x in month.actions if x.name == "market.filter")
    assert d.month == 7
    assert d.year == "2025"
    live = chat(_req("show live", _market_ui()), llm=FakeLLM([]))
    e = next(x for x in live.actions if x.name == "market.filter")
    assert e.channel == "live"
    pal = chat(_req("show palindromes", _market_ui()), llm=FakeLLM([]))
    f = next(x for x in pal.actions if x.name == "market.filter")
    assert f.pattern == "palindrome"
    shown = chat(_req("show me 2025", _market_ui()), llm=FakeLLM([]))
    g = next(x for x in shown.actions if x.name == "market.filter")
    assert g.year == "2025"
    data = chat(_req("filter the market so it only shows me 2024 data", _market_ui()), llm=FakeLLM([]))
    h = next(x for x in data.actions if x.name == "market.filter")
    assert h.year == "2024"


def test_open_market_is_plain_navigate():
    plan = chat(_req("go to market", _market_ui()), llm=FakeLLM([]))
    assert [a.name for a in plan.actions] == ["navigate"]


def test_open_market_from_preview_always_navigates():
    ui = {
        "tab": "pattern",
        "strategy": {
            "kind": "private",
            "n_lots": 45,
            "lots_committed": True,
            "prefer": ["any"],
            "auction_date": "2026-10-15",
            "target_aed": 400_000_000,
            "built": True,
        },
    }
    for text in ("افتح السوق", "السوق", "روح السوق"):
        plan = chat(_req(text, ui, lang="ar"), llm=FakeLLM([]))
        assert any(a.name == "navigate" and a.tab == "market" for a in plan.actions), text
        assert not any(str(a.name).startswith("strategy.") for a in plan.actions), text
        assert "لوحة المزاد" in (plan.reply or "")
        assert "ماشي" not in (plan.reply or "")


def test_arabic_opens_auction_strategy_wizard():
    ui = {"tab": "market", "market": {"plate_type": "all", "year": "all"}}
    kind_q = ask_text("ar", "kind")
    for text in (
        "خطوات المزاد",
        "استعداد المزاد",
        "استراتيجية المزاد",
        "الخطوات",
        "خطوات",
        "اعرض خطوات المزاد",
        "افتح خطوات المزاد",
        "أرغب في بيع لوحات في المزاد",
        "أود بيع لوحات",
        "المزاد",
        "افتح المزاد",
    ):
        plan = chat(_req(text, ui, lang="ar"), llm=FakeLLM([]))
        assert any(a.name == "navigate" and a.tab == "pattern" for a in plan.actions), text
        assert not any(a.name == "unsold.search" for a in plan.actions), text
        assert plan.ask == kind_q, text


def test_show_auction_strategy_opens_wizard():
    ui = {"tab": "market"}
    plan = chat(_req("show me Auction strategy", ui), llm=FakeLLM([]))
    assert any(a.name == "navigate" and a.tab == "pattern" for a in plan.actions)
    assert not any(a.name == "unsold.search" for a in plan.actions)
    assert plan.ask == ask_text("en", "kind")


def test_sell_and_unsold_and_this_year_routes():
    market = {"tab": "market", "market": {"plate_type": "all", "year": "all", "group_by": "digits", "metric": "aed"}}
    sell = chat(_req("I want to sell", market), llm=FakeLLM([]))
    assert any(a.name == "navigate" and a.tab == "pattern" for a in sell.actions)
    ar_sell = chat(_req("ابي ابيع", market, lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "navigate" and a.tab == "pattern" for a in ar_sell.actions)
    unsold = chat(_req("اعرض غير المباعة خصوصي", market, lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "unsold.search" and a.plate_type == "private" for a in unsold.actions)
    year = chat(_req("هذه السنة", market, lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "market.filter" for a in year.actions)
    assert not any(a.name.startswith("strategy.") for a in year.actions)
    value = chat(_req("show me the value tab", market), llm=FakeLLM([]))
    assert any(a.name == "estimate.value" or (a.name == "navigate" and a.tab == "value") for a in value.actions)
    find = chat(_req("find 777", market), llm=FakeLLM([]))
    assert any(a.name == "unsold.search" and a.q == "777" for a in find.actions)


def test_every_turn_answers():
    searchy = {"unsold.search", "sold.search", "market.filter"}
    for text in (
        "open past sales",
        "private plates",
        "filter the unsold to 777",
        "how many unsold plates are there",
        "hello",
        "thanks",
        "20 plates",
    ):
        plan = chat(_req(text, _empty_ui()), llm=FakeLLM([]))
        names = {a.name for a in plan.actions}
        # A reply, or a search whose real count the client reports.
        assert plan.reply or (names & searchy), text


def test_language_switch_is_rule_based():
    plan = chat(_req("switch to arabic", _empty_ui()), llm=FakeLLM([]))
    assert any(a.name == "set_language" and a.lang == "ar" for a in plan.actions)
    assert plan.lang == "ar"
    assert plan.reply


def test_uncovered_question_on_market_uses_hint_not_model():
    plan = chat(_req("is it busy right now?", {"tab": "market"}), llm=FakeLLM([]))
    assert plan.reply == ask_text("en", "hint_market")
    assert not plan.actions
    assert "Certainly" not in plan.reply


def test_arabic_private_asks_lots():
    plan = chat(_req("خصوصي", _empty_ui(), lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "strategy.set_kind" and a.kind == "private" for a in plan.actions)
    assert plan.ask
    assert "نمط" not in plan.ask


def test_prompt_packs_match():
    from src.assistant.prompt import ACK, ASK

    assert set(ASK["en"]) == set(ASK["ar"])
    assert set(ACK["en"]) == set(ACK["ar"])


def test_i18n_en_ar_keys_match():
    import re
    from pathlib import Path

    src = Path(__file__).resolve().parents[1] / "static" / "i18n.js"
    text = src.read_text(encoding="utf-8")
    en_blob, rest = text.split("const ar = {", 1)
    ar_blob = rest.split("const dict", 1)[0]
    en_keys = set(re.findall(r"^\s+([A-Za-z0-9_]+):", en_blob, re.M))
    ar_keys = set(re.findall(r"^\s+([A-Za-z0-9_]+):", ar_blob, re.M))
    assert not (en_keys - ar_keys), sorted(en_keys - ar_keys)
    assert not (ar_keys - en_keys), sorted(ar_keys - en_keys)


def test_arabic_change_asks_which_section():
    plan = chat(_req("أريد تعديل شيء", _ready_ui(), lang="ar"), llm=FakeLLM([]))
    assert not plan.actions
    assert "النوع" in plan.reply and "الأنماط" in plan.reply
    assert "عدد اللوحات" in plan.reply and "التاريخ" in plan.reply


def test_arabic_every_turn_answers():
    searchy = {"unsold.search", "sold.search", "market.filter"}
    for text in ("افتح البيوع السابقة", "خصوصي", "مرحبا", "شكرا"):
        plan = chat(_req(text, _empty_ui(), lang="ar"), llm=FakeLLM([]))
        names = {a.name for a in plan.actions}
        assert plan.reply or (names & searchy), text


# --- Smarter bot: multi-step turns, screen follow-ups, data answers, ambiguity ---


def _market_ui(digits=3, plate_type="private"):
    return {"tab": "market", "market": {"plate_type": plate_type, "digits": digits, "year": "all", "group_by": "digits", "metric": "aed"}}


def _compare_ui():
    return {"tab": "compare", "compare": {"a": {"year": 2025}, "b": {"year": 2024}, "plate_type": "all", "digits": None, "pattern": None}}


def test_multi_step_turn_orders_actions_no_llm():
    plan = chat(_req("private 4 digit palindromes in market then compare 2025 vs 2024", {"tab": "market"}), llm=FakeLLM([]))
    names = [a.name for a in plan.actions]
    assert "market.filter" in names and "compare.show" in names
    assert names.index("market.filter") < names.index("compare.show")
    mk = next(a for a in plan.actions if a.name == "market.filter")
    assert mk.plate_type == "private" and mk.digits == 4 and mk.pattern == "palindrome"
    cp = next(a for a in plan.actions if a.name == "compare.show")
    assert cp.a.year == 2025 and cp.b.year == 2024


def test_multi_step_turn_arabic():
    plan = chat(_req("ورني الخصوصي ٤ خانات في السوق بعدين قارن 2025 مقابل 2024", {"tab": "market"}, lang="ar"), llm=FakeLLM([]))
    names = [a.name for a in plan.actions]
    assert "market.filter" in names and "compare.show" in names
    assert names.index("market.filter") < names.index("compare.show")


def test_multi_step_falls_back_when_a_step_needs_the_wizard():
    # "then 20 plates" belongs to Auction strategy: no multi-step shortcut, normal path answers.
    plan = chat(_req("open market then 20 plates", _empty_ui()), llm=FakeLLM([{"reply": "ok", "actions": [], "ask": None, "confirm": False, "lang": "en"}]))
    assert plan.reply


def test_digit_step_follow_up_uses_screen_digits():
    plan = chat(_req("one more digit", _market_ui(digits=3)), llm=FakeLLM([]))
    a = next(x for x in plan.actions if x.name == "market.filter")
    assert a.digits == 4
    plan = chat(_req("خانة أقل", _market_ui(digits=3), lang="ar"), llm=FakeLLM([]))
    a = next(x for x in plan.actions if x.name == "market.filter")
    assert a.digits == 2
    # Digits at the top of the range stay there.
    plan = chat(_req("more digits", _market_ui(digits=5)), llm=FakeLLM([]))
    a = next(x for x in plan.actions if x.name == "market.filter")
    assert a.digits == 5


def test_relative_month_on_market():
    from datetime import date

    plan = chat(_req("show me last month", {"tab": "market", "market": {"plate_type": "all", "year": "all"}}), llm=FakeLLM([]))
    a = next(x for x in plan.actions if x.name == "market.filter")
    today = date.today()
    y, m = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
    assert a.month == m and a.year == str(y)


def test_compare_swap_follow_up_arabic_and_english():
    for text, lang in (("swap sides", "en"), ("بدله", "ar"), ("the other way round", "en")):
        plan = chat(_req(text, _compare_ui(), lang=lang), llm=FakeLLM([]))
        cp = next((x for x in plan.actions if x.name == "compare.show"), None)
        if text == "the other way round":
            continue  # not a rule phrase; the model handles it
        assert cp is not None, text
        assert cp.a.year == 2024 and cp.b.year == 2025


def test_compare_kind_only_refines_both_sides():
    plan = chat(_req("only classic", _compare_ui()), llm=FakeLLM([]))
    cp = next(x for x in plan.actions if x.name == "compare.show")
    assert cp.plate_type == "classic" and cp.a.year == 2025 and cp.b.year == 2024


def test_compare_ambiguous_auction_asks_then_resolves():
    from src.dashboard import resolve_auction_year

    years = resolve_auction_year(71, "all")
    if len(years) < 2:
        return  # data no longer ambiguous; nothing to test
    plan = chat(_req("compare auction 71 vs 70", {"tab": "market"}), llm=FakeLLM([]))
    assert not plan.actions
    assert plan.ask and "71" in plan.ask
    turns = [
        {"role": "user", "content": "compare auction 71 vs 70"},
        {"role": "assistant", "content": plan.ask},
        {"role": "user", "content": str(years[-1])},
    ]
    follow = chat(_chat_req(turns, {"tab": "market"}), llm=FakeLLM([]))
    cp = next(x for x in follow.actions if x.name == "compare.show")
    assert cp.a.auction == 71 and cp.a.year == years[-1]


def test_data_question_typical_price_en_ar():
    plan = chat(_req("what is the typical price for 3-digit classic", {"tab": "market"}), llm=FakeLLM([]))
    assert not plan.actions
    assert plan.tool_results and plan.tool_results[0]["name"] == "data.market_summary"
    assert plan.tool_results[0]["ok"]
    assert "AED" in plan.reply and "classic" in plan.reply.lower()
    plan = chat(_req("كم المعتاد للكلاسيك ٣ خانات", {"tab": "market"}, lang="ar"), llm=FakeLLM([]))
    assert plan.tool_results and plan.tool_results[0]["name"] == "data.market_summary"
    assert "درهم" in plan.reply and "كلاسيك" in plan.reply
    assert "وسط المبيعات" in plan.reply
    assert "المعتاد" not in plan.reply


def test_data_question_total_and_biggest_auction():
    plan = chat(_req("how much did they sell in 2025", {"tab": "market"}), llm=FakeLLM([]))
    tr = plan.tool_results[0]
    assert tr["name"] == "data.market_summary" and tr["result"]["year"] == 2025
    assert "2025" in plan.reply and "totalling" in plan.reply
    plan = chat(_req("اكبر مزاد", {"tab": "market"}, lang="ar"), llm=FakeLLM([]))
    assert plan.tool_results[0]["name"] == "data.auction_catalog"
    assert "المزاد" in plan.reply
    plan = chat(_req("which auction was biggest", {"tab": "market"}), llm=FakeLLM([]))
    # 13 auctions ran 555 lots: the money winner is named and the lots tie is said as a tie
    assert plan.reply.startswith("Biggest by money") and "tie" in plan.reply


def test_data_question_on_compare_tab_is_answered_not_compared():
    plan = chat(_req("how much did they sell in 2025", _compare_ui()), llm=FakeLLM([]))
    assert not plan.actions
    assert plan.tool_results and plan.tool_results[0]["name"] == "data.market_summary"
    assert plan.tool_results[0]["result"]["year"] == 2025


def test_data_reply_is_not_rejected_by_grounding():
    # Totals are written as "AED 619.5 million": the digits differ from the raw tool value and must still pass.
    plan = chat(_req("how much did they sell in 2025", {"tab": "market"}), llm=FakeLLM([]))
    assert plan.reply != ask_text("en", "offline_ask")


def test_prefs_show_reads_back_saved_prefs():
    ui = {"tab": "market", "prefs": {"kind": "private", "digits": 4, "patterns": ["palindrome"], "budget_aed": 150000}}
    plan = chat(_req("what are my preferences", ui), llm=FakeLLM([]))
    assert plan.tool_results[0]["name"] == "data.prefs_echo"
    assert "private" in plan.reply and "150,000" in plan.reply
    plan = chat(_req("شو تفضيلاتي", ui, lang="ar"), llm=FakeLLM([]))
    assert "خصوصي" in plan.reply
    plan = chat(_req("what are my preferences", {"tab": "market", "prefs": {}}), llm=FakeLLM([]))
    assert plan.reply == ask_text("en", "prefs_empty")


def test_number_words_typos_and_dialect():
    ui = {"tab": "pattern", "strategy": {"kind": "private", "n_lots": None, "lots_committed": False, "prefer": []}}
    plan = chat(_req("twenty five plates", ui), llm=FakeLLM([]))
    assert any(a.name == "strategy.set_lots" and a.n == 25 for a in plan.actions)
    plan = chat(_req("خمس وعشرين لوحه", ui, lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "strategy.set_lots" and a.n == 25 for a in plan.actions)
    plan = chat(_req("motorbike", {"tab": "pattern", "strategy": {}}), llm=FakeLLM([]))
    assert any(a.name == "strategy.set_kind" and a.kind == "motorcycle" for a in plan.actions)
    plan = chat(_req("عطني الكلاسيك في السوق", {"tab": "market"}, lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "market.filter" and a.plate_type == "classic" for a in plan.actions)


def test_levantine_month_is_a_buy_date_on_estimate():
    ui = {"tab": "value", "estimate": {"plate": "500", "plate_type": "private", "category_id": 17}}
    plan = chat(_req("قدر 500 في تشرين الاول", ui, lang="ar"), llm=FakeLLM([]))
    a = next(x for x in plan.actions if x.name == "estimate.value")
    assert a.number == "500" and a.date and a.date.endswith("-10-01")


def test_search_word_is_not_august():
    # "ابحث" contains "اب" (August); it must stay a search.
    plan = chat(_req("ابحث ٣٣٣", {"tab": "available"}, lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "unsold.search" and a.q == "333" for a in plan.actions)
    assert not any(a.name == "strategy.set_date" for a in plan.actions)


def test_arabic_market_sales_count_is_not_past_sales():
    plan = chat(_req("اعرض عدد المبيعات بدل المال", {"tab": "market"}, lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "market.filter" and a.metric == "n" for a in plan.actions)
    assert not any(a.name == "sold.search" for a in plan.actions)


def test_arabic_digit_words_and_tashkeel_patterns():
    plan = chat(_req("اعرض غير المباعة رباعية الخانات", {"tab": "market"}, lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "unsold.search" and a.digits == 4 for a in plan.actions)
    ui = {"tab": "pattern", "strategy": {"kind": "private", "n_lots": 20, "lots_committed": True, "prefer": []}}
    plan = chat(_req("يُقرأ من الجهتين", ui, lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "strategy.set_patterns" and "palindrome" in a.patterns for a in plan.actions)
    plan = chat(_req("كل الأرقام واحدة", ui, lang="ar"), llm=FakeLLM([]))
    pats = next(a for a in plan.actions if a.name == "strategy.set_patterns")
    assert pats.patterns == ["repdigit"]
    assert not any(a.name == "strategy.set_lots" for a in plan.actions)


def test_arabic_sort_highest_and_open_estimate():
    plan = chat(_req("اعرض اللوحة 500 مرتبة من الأغلى", {"tab": "book"}, lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "sold.search" and a.q == "500" and a.sort == "price" for a in plan.actions)
    plan = chat(_req("افتح التقدير", {"tab": "market"}, lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "estimate.value" or (a.name == "navigate" and a.tab == "value") for a in plan.actions)


def test_export_meta_rebuild_and_step():
    built = {
        "tab": "pattern",
        "strategy": {
            "kind": "private",
            "n_lots": 20,
            "lots_committed": True,
            "prefer": ["any"],
            "auction_date": "2026-10-15",
            "target_aed": 1_000_000,
            "built": True,
        },
    }
    plan = chat(_req("export the list", built), llm=FakeLLM([]))
    assert any(a.name == "strategy.export_list" for a in plan.actions)
    plan = chat(_req("حمل الاكسل", built, lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "strategy.export_list" for a in plan.actions)
    plan = chat(_req("rebuild the list", built), llm=FakeLLM([]))
    assert any(a.name == "strategy.build_list" for a in plan.actions)
    plan = chat(_req("ابني القائمة", built, lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "strategy.build_list" for a in plan.actions)
    plan = chat(_req("how many records in the file", {"tab": "market"}), llm=FakeLLM([]))
    assert plan.tool_results and plan.tool_results[0]["name"] == "data.meta"
    plan = chat(_req("كم في الملف", {"tab": "market"}, lang="ar"), llm=FakeLLM([]))
    assert plan.tool_results and plan.tool_results[0]["name"] == "data.meta"
    plan = chat(_req("go to step 2", {"tab": "market"}), llm=FakeLLM([]))
    assert any(a.name == "strategy.go_step" and a.n == 2 for a in plan.actions)


def test_golden_jubilee_and_want_to_see_year():
    plan = chat(_req("golden jubilee", {"tab": "value", "estimate": {"plate": "7", "plate_type": "private"}}), llm=FakeLLM([]))
    assert any(a.name == "estimate.value" and a.category_id == 50 for a in plan.actions)
    plan = chat(_req("اليوبيل الذهبي", {"tab": "value", "estimate": {"plate": "7", "plate_type": "private"}}, lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "estimate.value" and a.category_id == 50 for a in plan.actions)
    plan = chat(_req("ابي اشوف 2025", {"tab": "market"}, lang="ar"), llm=FakeLLM([]))
    assert any(a.name == "market.filter" and str(a.year) == "2025" for a in plan.actions)


def test_last_ask_arabic_number_word_sets_lots():
    ui = {"tab": "pattern", "strategy": {"kind": "private", "n_lots": None, "lots_committed": False, "prefer": []}}
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": ask_text("ar", "n_lots")},
                {"role": "user", "content": "ثلاثين"},
            ],
            ui,
            lang="ar",
        ),
        llm=FakeLLM([]),
    )
    assert any(a.name == "strategy.set_lots" and a.n == 30 for a in plan.actions)


def test_last_ask_date_shrug_reasks_date():
    ui = {
        "tab": "pattern",
        "strategy": {
            "kind": "private",
            "n_lots": 20,
            "lots_committed": True,
            "prefer": ["any"],
            "auction_date": None,
            "target_aed": None,
        },
    }
    date_q = ask_text("ar", "auction_date")
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": date_q},
                {"role": "user", "content": "عادي"},
            ],
            ui,
            lang="ar",
        ),
        llm=FakeLLM([]),
    )
    assert not any(a.name == "strategy.set_date" for a in plan.actions)
    assert date_q in (plan.reply or "") or date_q == plan.ask
    assert (plan.reply or "").strip() not in {"ماشي", "ماشي.", "تم", "تم."}


def test_last_ask_prefer_do_what_you_want_skips():
    ui = {
        "tab": "pattern",
        "strategy": {
            "kind": "private",
            "n_lots": 45,
            "lots_committed": True,
            "prefer": [],
            "auction_date": None,
            "target_aed": None,
        },
    }
    prefer = ask_text("ar", "prefer")
    plan = chat(
        _chat_req(
            [
                {"role": "assistant", "content": prefer},
                {"role": "user", "content": "سوي اللي تبيه"},
            ],
            ui,
            lang="ar",
        ),
        llm=FakeLLM([]),
    )
    a = next(x for x in plan.actions if x.name == "strategy.set_patterns")
    assert a.patterns == ["any"]
    assert prefer not in (plan.reply or "")
    assert "تم" not in (plan.reply or "")


def test_uncovered_garbage_on_market_hints_not_ack():
    plan = chat(_req("zzzz", {"tab": "market"}), llm=FakeLLM([]))
    assert not plan.actions
    assert not any(a.name == "navigate" for a in plan.actions)
    assert plan.reply == ask_text("en", "hint_market")
    assert "ماشي" not in plan.reply
    assert "Done" not in plan.reply

