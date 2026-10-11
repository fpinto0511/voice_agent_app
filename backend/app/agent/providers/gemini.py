"""The Gemini adapter (FR-BE-15): plain REST calls to generateContent with httpx, no Google SDK.

The request goes out as the loop's messages and TOOLS translated to Gemini's format, and the reply
comes back as an LLMReply. The API key travels only in a header and never reaches a log or an error.
"""

import logging
import time
import uuid
from dataclasses import dataclass

import httpx

from app.agent.provider import LLMReply, LLMUnavailable, ToolCall

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
RETRY_WAIT_SECONDS = 1.0  # one retry on 429/5xx (NFR-BE-12)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GeminiToolCall(ToolCall):
    """Gemini 3 models attach a thought signature to a function call and expect it back in the history."""

    signature: str | None = None


class GeminiProvider:
    def __init__(
        self,
        api_key: str,
        model: str,
        temperature: float,
        timeout: float,
        transport: httpx.BaseTransport | None = None,
    ):
        self.model = model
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
        return to_reply(self.post(body))

    def post(self, body: dict) -> dict:
        path = f"/models/{self.model}:generateContent"
        for attempt in (1, 2):
            try:
                response = self.client.post(path, json=body)
            except httpx.TransportError as error:
                # Only the exception type is reported: its text could carry request details.
                raise LLMUnavailable(f"Gemini request failed ({type(error).__name__})") from None
            status = response.status_code
            if status < 400:
                return response.json()
            retryable = status == 429 or status >= 500
            if not retryable or attempt == 2:
                # The response body is not reported: an upstream error may echo request details.
                raise LLMUnavailable(f"Gemini returned HTTP {status}")
            logger.warning("Gemini returned HTTP %s, retrying once", status)
            time.sleep(RETRY_WAIT_SECONDS)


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
