"""The Gemini adapter (FR-BE-15): plain REST calls to generateContent with httpx, no Google SDK.

The request goes out as the loop's messages and TOOLS translated to Gemini's format, and the reply
comes back as an LLMReply. The API key travels only in a header and never reaches a log or an error.
"""

import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from app.agent.provider import LLMReply, LLMUnavailable, ToolCall

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

logger = logging.getLogger(__name__)


class ModelFailed(LLMUnavailable):
    """This model timed out, was rate limited (429) or failed on its side (5xx): another model may still answer."""


@dataclass(frozen=True)
class GeminiToolCall(ToolCall):
    """Gemini 3 models attach a thought signature to a function call and expect it back in the history."""

    signature: str | None = None


class GeminiProvider:
    def __init__(
        self,
        api_key: str,
        model: str,
        fallback_model: str,
        temperature: float,
        timeout: float,
        transport: httpx.BaseTransport | None = None,
        primary_cooldown: float = 60,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.model = model
        self.fallback_model = fallback_model
        self.primary_cooldown = primary_cooldown
        self.clock = clock
        self.skip_primary_until = 0.0
        self.temperature = temperature
        self.client = httpx.Client(
            base_url=BASE_URL, headers={"x-goog-api-key": api_key}, timeout=timeout, transport=transport
        )

    def generate(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        body = {
            "contents": [content for m in messages if m["role"] != "system" and (content := to_content(m))],
            "tools": [{"functionDeclarations": [to_declaration(tool) for tool in tools]}],
            # ANY: the model must call a tool, which is what the loop asks for.
            "toolConfig": {"functionCallingConfig": {"mode": "ANY"}},
            "generationConfig": {"temperature": self.temperature},
        }
        system = next((m["content"] for m in messages if m["role"] == "system"), None)
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        if self.clock() >= self.skip_primary_until:
            try:
                return to_reply(self.post(self.model, body))
            except ModelFailed as failure:
                if not self.fallback_model:
                    raise
                # A hung or overloaded model is not retried: the fallback answers instead (NFR-BE-12).
                # Calls then skip it for a while, so a hung primary does not cost a full timeout per step.
                self.skip_primary_until = self.clock() + self.primary_cooldown
                logger.warning(
                    "%s failed (%s), using %s for the next %g s",
                    self.model, failure, self.fallback_model, self.primary_cooldown,
                )
        return to_reply(self.post(self.fallback_model, body))

    def post(self, model: str, body: dict) -> dict:
        try:
            response = self.client.post(f"/models/{model}:generateContent", json=body)
        except httpx.TransportError as error:
            # Only the exception type is reported: its text could carry request details.
            raise ModelFailed(f"Gemini request failed ({type(error).__name__})") from None
        status = response.status_code
        if status < 400:
            return response.json()
        # The response body is not reported: an upstream error may echo request details.
        if status == 429 or status >= 500:
            raise ModelFailed(f"Gemini returned HTTP {status}")
        raise LLMUnavailable(f"Gemini returned HTTP {status}")


def to_declaration(tool: dict) -> dict:
    declaration = {"name": tool["name"], "description": tool["description"]}
    if tool["parameters"]:  # Gemini rejects a tool with an empty parameter list
        declaration["parameters"] = {
            "type": "object",
            "properties": tool["parameters"],
            "required": tool["required"],
        }
    return declaration


def to_content(message: dict) -> dict | None:
    """One loop message as a Gemini `contents` entry; None for an assistant reply with nothing in it."""
    role = message["role"]
    if role == "user":
        return {"role": "user", "parts": [{"text": message["content"]}]}
    if role == "tool":
        part = {"functionResponse": {"name": message["name"], "response": {"result": message["content"]}}}
        return {"role": "user", "parts": [part]}
    parts = []
    if message["content"]:
        parts.append({"text": message["content"]})
    call = message["tool_call"]
    if call is not None:
        part = {"functionCall": {"name": call.name, "args": call.args}}
        if getattr(call, "signature", None):
            part["thoughtSignature"] = call.signature
        parts.append(part)
    return {"role": "model", "parts": parts} if parts else None


def to_reply(data: dict) -> LLMReply:
    candidates = data.get("candidates") or []  # absent when the prompt was blocked
    parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
    texts = [p["text"] for p in parts if "text" in p and not p.get("thought")]
    call = next((p for p in parts if "functionCall" in p), None)
    usage = data.get("usageMetadata", {})
    return LLMReply(
        text="".join(texts) or None,
        tool_call=None if call is None else to_tool_call(call),
        input_tokens=usage.get("promptTokenCount", 0),
        # Thinking tokens are billed as output.
        output_tokens=usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0),
    )


def to_tool_call(part: dict) -> GeminiToolCall:
    call = part["functionCall"]
    return GeminiToolCall(
        id=call.get("id") or f"call-{uuid.uuid4().hex[:8]}",
        name=call["name"],
        args=call.get("args") or {},
        signature=part.get("thoughtSignature"),
    )
