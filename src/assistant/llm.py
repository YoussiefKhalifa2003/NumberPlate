"""LLM adapter. Rules-only by default; Ollama when ASSISTANT_LLM=ollama; FakeLLM for tests."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Protocol

import httpx

DEFAULT_URL = "http://127.0.0.1:11434"
# plate-ai is qwen3:8b with the desk's QLoRA adapter (training/). Without it, the base model still works.
DEFAULT_MODEL = "plate-ai"
FALLBACK_MODELS = ("qwen3:8b", "qwen3:14b")

# ASSISTANT_LLM=rules (default) never talks to a model. ASSISTANT_LLM=ollama uses the local GPU.
RULES_MODE = "rules"
OLLAMA_MODE = "ollama"


def assistant_mode() -> str:
    raw = (os.environ.get("ASSISTANT_LLM") or RULES_MODE).strip().lower()
    return OLLAMA_MODE if raw in (OLLAMA_MODE, "qwen", "model") else RULES_MODE


class LLM(Protocol):
    def plan(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> dict[str, Any]: ...

    def health(self) -> dict[str, Any]: ...


_THANKS = re.compile(r"(thank|thx|\bty\b|cheers|شكر|مشكور|تسلم|يعطيك العافي|ما قصرت)")

_SMALLTALK_REPLY = {
    "en": {"thanks": "You're welcome.", "hello": "Hello. Tell me what to do on this screen."},
    "ar": {"thanks": "العفو.", "hello": "أهلاً. قل لي ماذا تريد في هذه الصفحة."},
}


class RulesLLM:
    """No model. The rule extractors already produce every action; this only greets back."""

    handles_uncovered = False
    prompt_style = "full"

    def plan(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> dict[str, Any]:
        last_user = next((m.get("content") or "" for m in reversed(messages) if m.get("role") == "user"), "")
        system = next((m.get("content") or "" for m in messages if m.get("role") == "system"), "")
        if "Reply language: Arabic" in system:
            lang = "ar"
        elif "Reply language: English" in system:
            lang = "en"
        else:
            lang = "ar" if re.search(r"[\u0600-\u06ff]", str(last_user)) else "en"
        kind = "thanks" if _THANKS.search(str(last_user).lower()) else "hello"
        return {
            "reply": _SMALLTALK_REPLY[lang][kind],
            "actions": [],
            "ask": None,
            "confirm": False,
            "lang": lang,
        }

    def health(self) -> dict[str, Any]:
        return {"ok": True, "model": "rules", "models": ["rules"], "mode": RULES_MODE}


def default_llm() -> "LLM":
    """What /api/assistant uses: rules unless ASSISTANT_LLM=ollama."""
    if assistant_mode() == OLLAMA_MODE:
        return OllamaClient()
    return RulesLLM()


class FakeLLM:
    def __init__(self, responses: list[dict[str, Any]] | None = None, *, handles_uncovered: bool = False):
        self.responses = list(responses or [])
        self.calls: list[list[dict[str, str]]] = []
        self.handles_uncovered = handles_uncovered
        self.prompt_style = "full"

    def plan(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(messages)
        if not self.responses:
            raise RuntimeError("FakeLLM has no responses left")
        return dict(self.responses.pop(0))

    def health(self) -> dict[str, Any]:
        return {"ok": True, "model": "fake", "models": ["fake"]}


class OllamaError(RuntimeError):
    pass


def _env_num(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name) or default)
    except ValueError:
        return default


class OllamaClient:
    # The rules answer most turns in milliseconds; the model takes the ones they could not read.
    handles_uncovered = True

    def __init__(self, base_url: str | None = None, model: str | None = None, timeout: float | None = None):
        self.base_url = (base_url or os.environ.get("OLLAMA_URL") or DEFAULT_URL).rstrip("/")
        self.model = model or os.environ.get("ASSISTANT_MODEL") or DEFAULT_MODEL
        self.timeout = timeout if timeout is not None else _env_num("ASSISTANT_TIMEOUT", 25.0)
        self.num_predict = int(_env_num("ASSISTANT_NUM_PREDICT", 400))
        self._resolved: str | None = None

    @property
    def prompt_style(self) -> str:
        """The fine-tuned model was trained on the compact prompt; a base model reads the long one."""
        forced = (os.environ.get("ASSISTANT_PROMPT") or "").strip().lower()
        if forced in ("compact", "full"):
            return forced
        if not self._resolved:
            try:
                self._resolved = self.resolve_model()
            except OllamaError:
                return "full"
        return "compact" if str(self._resolved).startswith("plate-ai") else "full"

    def _client(self) -> httpx.Client:
        return httpx.Client(base_url=self.base_url, timeout=self.timeout)

    def listed_models(self) -> list[str]:
        try:
            with self._client() as c:
                r = c.get("/api/tags")
                r.raise_for_status()
        except httpx.HTTPError as exc:
            raise OllamaError("assistant_offline") from exc
        data = r.json() if r.content else {}
        names = []
        for m in data.get("models") or []:
            name = str(m.get("name") or "")
            if name:
                names.append(name)
        return names

    def resolve_model(self, names: list[str] | None = None) -> str:
        names = names if names is not None else self.listed_models()
        wanted = [self.model, DEFAULT_MODEL, *FALLBACK_MODELS]
        for w in wanted:
            for n in names:
                if n == w or n.startswith(w + ":") or n.startswith(w):
                    return n
        for n in names:
            if n.startswith("qwen3"):
                return n
        if names:
            return names[0]
        return self.model

    def health(self) -> dict[str, Any]:
        try:
            names = self.listed_models()
        except OllamaError:
            return {"ok": False, "detail": "assistant_offline", "model": self.model, "models": []}
        model = self.resolve_model(names)
        return {"ok": True, "model": model, "models": names, "tuned": str(model).startswith("plate-ai")}

    def warm(self) -> None:
        """Load the model into GPU memory so the first real question does not wait for it."""
        try:
            model = self._resolved or self.resolve_model()
            self._resolved = model
            with self._client() as c:
                c.post("/api/generate", json={"model": model, "prompt": "", "keep_alive": "30m"})
        except Exception:
            return

    def plan(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> dict[str, Any]:
        model = self._resolved
        if not model:
            try:
                model = self.resolve_model()
            except OllamaError:
                raise
            self._resolved = model
        # The tuned model learned the exact shape, so plain JSON mode is enough. A full schema grammar
        # over the 28-way action union corrupts its action names (measured: 38% -> ~80% right with
        # "json"). The server validates every action and the topic itself. A base model still needs
        # the schema to know the argument shapes.
        tuned = str(model).startswith("plate-ai")
        body = {
            "model": model,
            "messages": messages,
            "stream": False,
            "think": False,
            "keep_alive": "30m",
            "format": "json" if tuned else schema,
            # Without a cap a small model can loop inside the JSON until the timeout.
            "options": {"num_predict": self.num_predict, "temperature": 0.1, "num_ctx": 8192},
        }
        try:
            with self._client() as c:
                r = c.post("/api/chat", json=body)
                r.raise_for_status()
        except httpx.HTTPError as exc:
            self._resolved = None
            raise OllamaError("assistant_offline") from exc
        payload = r.json() if r.content else {}
        content = (payload.get("message") or {}).get("content") or ""
        if isinstance(content, dict):
            return content
        try:
            return json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError("model returned non-JSON") from exc
