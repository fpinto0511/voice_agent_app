"""The seam between the agent loop and any LLM (FR-BE-15). Adapters (Gemini, Groq) implement it.

Messages are plain dicts, the same for every provider; each adapter translates them:
  {"role": "system" | "user", "content": str}
  {"role": "assistant", "content": str | None, "tool_call": ToolCall | None}
  {"role": "tool", "tool_call_id": str, "name": str, "content": str}
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass(frozen=True)
class LLMReply:
    """Either text or one tool call, plus what the call cost in tokens."""

    text: str | None = None
    tool_call: ToolCall | None = None
    input_tokens: int = 0
    output_tokens: int = 0


class LLMUnavailable(Exception):
    """The provider failed after its retry. The API turns this into `llm_unavailable` (502)."""


class LLMProvider(Protocol):
    def generate(self, messages: list[dict], tools: list[dict]) -> LLMReply: ...
