"""Local AI copilot: typed actions over the existing NumberPlate UI."""

from .llm import FakeLLM, OllamaClient, OllamaError
from .registry import public_tools
from .schema import ChatIn, PlanOut
from .service import chat, set_llm

__all__ = [
    "ChatIn",
    "FakeLLM",
    "OllamaClient",
    "OllamaError",
    "PlanOut",
    "chat",
    "public_tools",
    "set_llm",
]
