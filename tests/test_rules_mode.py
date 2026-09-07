"""Plate AI must work with no model: rules mode is the default and needs no Ollama."""

import pytest
from fastapi.testclient import TestClient

from src.assistant.llm import OllamaClient, RulesLLM, assistant_mode, default_llm
from src.assistant.schema import ChatIn
from src.assistant.service import chat


def test_rules_mode_is_default(monkeypatch):
    monkeypatch.delenv("ASSISTANT_LLM", raising=False)
    assert assistant_mode() == "rules"
    assert isinstance(default_llm(), RulesLLM)
    assert default_llm().health()["ok"] is True


def test_ollama_mode_is_opt_in(monkeypatch):
    monkeypatch.setenv("ASSISTANT_LLM", "ollama")
    assert assistant_mode() == "ollama"
    assert isinstance(default_llm(), OllamaClient)


@pytest.mark.parametrize(
    "lang,text,expect",
    [
        ("en", "hello", "Hello"),
        ("en", "thanks a lot", "welcome"),
        ("ar", "مرحبا", "أهلاً"),
        ("ar", "شكرا", "العفو"),
    ],
)
def test_rules_llm_greets_without_a_model(lang, text, expect):
    plan = chat(
        ChatIn(messages=[{"role": "user", "content": text}], ui_state={"tab": "market"}, lang=lang),
        llm=RulesLLM(),
    )
    assert expect in plan.reply
    assert plan.actions == []
    assert plan.ask is None


def test_rules_llm_still_drives_the_page():
    ui = {"tab": "market", "market": {"plate_type": "all", "year": "all"}}
    plan = chat(ChatIn(messages=[{"role": "user", "content": "Show me 2025"}], ui_state=ui, lang="en"), llm=RulesLLM())
    a = next(x for x in plan.actions if x.name == "market.filter")
    assert a.year == "2025"


def test_health_and_chat_endpoints_without_ollama(monkeypatch):
    monkeypatch.delenv("ASSISTANT_LLM", raising=False)
    import app as web
    from src.assistant import service

    service.set_llm(None)  # forget any cached client so default_llm() is re-evaluated
    client = TestClient(web.app)
    health = client.get("/api/assistant/health")
    assert health.status_code == 200
    assert health.json()["mode"] == "rules"
    r = client.post(
        "/api/assistant/chat",
        json={"messages": [{"role": "user", "content": "reset the filters"}], "ui_state": {"tab": "market"}, "lang": "en"},
    )
    assert r.status_code == 200
    assert any(a["name"] == "market.filter" for a in r.json()["actions"])
    service.set_llm(None)
