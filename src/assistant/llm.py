"""LLM adapter. Ollama by default; FakeLLM for tests."""

from __future__ import annotations

import json
import os
from typing import Any, Protocol

import httpx

DEFAULT_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen3:14b"
FALLBACK_MODELS = ("qwen3:8b", "qwen3-vl:8b")


class LLM(Protocol):
    def plan(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> dict[str, Any]: ...

    def health(self) -> dict[str, Any]: ...


class FakeLLM:
    def __init__(self, responses: list[dict[str, Any]] | None = None):
        self.responses = list(responses or [])
        self.calls: list[list[dict[str, str]]] = []

    def plan(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(messages)
        if not self.responses:
            raise RuntimeError("FakeLLM has no responses left")
        return dict(self.responses.pop(0))

    def health(self) -> dict[str, Any]:
        return {"ok": True, "model": "fake", "models": ["fake"]}


class OllamaError(RuntimeError):
    pass


class OllamaClient:
    def __init__(self, base_url: str | None = None, model: str | None = None, timeout: float = 120.0):
        self.base_url = (base_url or os.environ.get("OLLAMA_URL") or DEFAULT_URL).rstrip("/")
        self.model = model or os.environ.get("ASSISTANT_MODEL") or DEFAULT_MODEL
        self.timeout = timeout
        self._resolved: str | None = None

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
        return {"ok": True, "model": model, "models": names}

    def plan(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> dict[str, Any]:
        model = self._resolved
        if not model:
            try:
                model = self.resolve_model()
            except OllamaError:
                raise
            self._resolved = model
        body = {
            "model": model,
            "messages": messages,
            "stream": False,
            "think": False,
            "keep_alive": "30m",
            "format": schema,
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
