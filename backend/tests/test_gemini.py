import json
import logging
from pathlib import Path

import httpx
import pytest

from app.agent.provider import LLMUnavailable, ToolCall
from app.agent.providers.gemini import GeminiProvider, GeminiToolCall, to_declaration
from app.agent.tools import TOOLS

FIXTURES = Path(__file__).parent / "fixtures" / "gemini"
FAKE_KEY = "fake-key-do-not-leak"
MESSAGES = [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "Which tables exist?"}]


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


class Upstream:
    """A fake Gemini: answers each request with the next scripted (status, json body), or raises the scripted
    exception, and records the requests."""

    def __init__(self, *script: tuple[int, dict] | Exception):
        self.script = list(script)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        step = self.script[len(self.requests) - 1]
        if isinstance(step, Exception):
            raise step
        status, body = step
        return httpx.Response(status, json=body)

    @property
    def body(self) -> dict:
        return json.loads(self.requests[-1].content)

    @property
    def models(self) -> list[str]:
        return [r.url.path.removesuffix(":generateContent").rsplit("/", 1)[1] for r in self.requests]


class Clock:
    """A clock the test moves by hand."""

    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def make_provider(
    upstream: Upstream,
    timeout: float = 8,
    fallback_model: str = "fallback-model",
    cooldown: float = 60,
    clock: Clock | None = None,
) -> GeminiProvider:
    return GeminiProvider(
        api_key=FAKE_KEY,
        model="test-model",
        fallback_model=fallback_model,
        temperature=0,
        timeout=timeout,
        transport=httpx.MockTransport(upstream),
        primary_cooldown=cooldown,
        clock=clock or Clock(),
    )


def test_request_has_temperature_zero_and_the_tool_declarations():
    upstream = Upstream((200, fixture("text.json")))
    make_provider(upstream).generate(MESSAGES, TOOLS)

    assert upstream.requests[0].url.path.endswith("/models/test-model:generateContent")
    body = upstream.body
    assert body["generationConfig"]["temperature"] == 0
    declarations = body["tools"][0]["functionDeclarations"]
    assert [d["name"] for d in declarations] == [t["name"] for t in TOOLS]
    by_name = {d["name"]: d for d in declarations}
    assert "parameters" not in by_name["list_tables"]  # Gemini rejects an empty parameter list
    assert by_name["run_sql"]["parameters"] == {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
    }
    assert by_name["final_answer"]["parameters"]["properties"]["status"]["enum"] == ["answered", "no_answer", "off_topic"]
    assert body["toolConfig"]["functionCallingConfig"]["mode"] == "ANY"


def test_messages_are_translated_for_gemini():
    upstream = Upstream((200, fixture("text.json")))
    call = GeminiToolCall(id="call-1", name="run_sql", args={"query": "SELECT 1"}, signature="sig-1")
    messages = [
        *MESSAGES,
        {"role": "assistant", "content": None, "tool_call": call},
        {"role": "tool", "tool_call_id": "call-1", "name": "run_sql", "content": '{"rows": [[1]]}'},
        {"role": "assistant", "content": None, "tool_call": None},  # a reply with nothing in it
        {"role": "user", "content": "Reply with a tool call only."},
    ]
    make_provider(upstream).generate(messages, TOOLS)

    body = upstream.body
    assert body["systemInstruction"] == {"parts": [{"text": "Be brief."}]}
    assert body["contents"] == [
        {"role": "user", "parts": [{"text": "Which tables exist?"}]},
        {
            "role": "model",
            "parts": [{"functionCall": {"name": "run_sql", "args": {"query": "SELECT 1"}}, "thoughtSignature": "sig-1"}],
        },
        {
            "role": "user",
            "parts": [{"functionResponse": {"name": "run_sql", "response": {"result": '{"rows": [[1]]}'}}}],
        },
        {"role": "user", "parts": [{"text": "Reply with a tool call only."}]},
    ]


def test_a_plain_tool_call_is_sent_without_a_signature():
    upstream = Upstream((200, fixture("text.json")))
    call = ToolCall(id="call-1", name="list_tables", args={})
    make_provider(upstream).generate([*MESSAGES, {"role": "assistant", "content": None, "tool_call": call}], TOOLS)

    assert upstream.body["contents"][1]["parts"] == [{"functionCall": {"name": "list_tables", "args": {}}}]


def test_text_reply_parses():
    reply = make_provider(Upstream((200, fixture("text.json")))).generate(MESSAGES, TOOLS)

    assert reply.text == "Hello, how are you today?"
    assert reply.tool_call is None


def test_function_call_reply_parses_with_its_signature():
    recorded = fixture("function_call.json")["candidates"][0]["content"]["parts"][0]
    reply = make_provider(Upstream((200, fixture("function_call.json")))).generate(MESSAGES, TOOLS)

    assert reply.text is None
    assert isinstance(reply.tool_call, GeminiToolCall)
    assert (reply.tool_call.id, reply.tool_call.name, reply.tool_call.args) == (
        recorded["functionCall"]["id"],
        "list_tables",
        {},
    )
    assert reply.tool_call.signature == recorded["thoughtSignature"]


def test_usage_metadata_parses_and_thinking_tokens_count_as_output():
    usage = fixture("function_call.json")["usageMetadata"]
    reply = make_provider(Upstream((200, fixture("function_call.json")))).generate(MESSAGES, TOOLS)

    assert reply.input_tokens == usage["promptTokenCount"]
    assert usage["thoughtsTokenCount"] > 0
    assert reply.output_tokens == usage["candidatesTokenCount"] + usage["thoughtsTokenCount"]


def test_a_call_without_an_id_gets_one():
    body = {"candidates": [{"content": {"parts": [{"functionCall": {"name": "list_tables", "args": {}}}]}}]}
    reply = make_provider(Upstream((200, body))).generate(MESSAGES, TOOLS)

    assert reply.tool_call.id
    assert reply.tool_call.signature is None


def test_a_reply_with_no_candidates_is_empty_not_an_error():
    reply = make_provider(Upstream((200, {"promptFeedback": {"blockReason": "SAFETY"}}))).generate(MESSAGES, TOOLS)

    assert reply.text is None and reply.tool_call is None


@pytest.mark.parametrize("failure", [429, 500, 503])
def test_a_failing_primary_hands_the_same_request_to_the_fallback_model(failure):
    upstream = Upstream((failure, {"error": {}}), (200, fixture("text.json")))
    reply = make_provider(upstream).generate(MESSAGES, TOOLS)

    assert reply.text == "Hello, how are you today?"
    assert upstream.models == ["test-model", "fallback-model"]
    assert upstream.requests[0].content == upstream.requests[1].content


def test_a_primary_timeout_goes_to_the_fallback_model():
    upstream = Upstream(httpx.ReadTimeout("hung"), (200, fixture("text.json")))
    reply = make_provider(upstream).generate(MESSAGES, TOOLS)

    assert reply.text == "Hello, how are you today?"
    assert upstream.models == ["test-model", "fallback-model"]


def test_using_the_fallback_is_logged_without_the_key(caplog):
    upstream = Upstream((429, {"error": {"message": FAKE_KEY}}), (200, fixture("text.json")))
    with caplog.at_level(logging.WARNING):
        make_provider(upstream).generate(MESSAGES, TOOLS)

    assert "test-model" in caplog.text and "fallback-model" in caplog.text and "429" in caplog.text
    assert FAKE_KEY not in caplog.text


@pytest.mark.parametrize("failure", [429, 500])
def test_primary_and_fallback_failing_raise_llm_unavailable(failure):
    upstream = Upstream((failure, {"error": {}}), (failure, {"error": {}}))
    with pytest.raises(LLMUnavailable):
        make_provider(upstream).generate(MESSAGES, TOOLS)

    assert upstream.models == ["test-model", "fallback-model"]


def test_a_client_error_does_not_use_the_fallback():
    upstream = Upstream((400, {"error": {"message": "bad request"}}))
    with pytest.raises(LLMUnavailable):
        make_provider(upstream).generate(MESSAGES, TOOLS)

    assert upstream.models == ["test-model"]


def test_a_failing_fallback_is_not_retried_either():
    upstream = Upstream((429, {"error": {}}), (400, {"error": {}}))
    with pytest.raises(LLMUnavailable):
        make_provider(upstream).generate(MESSAGES, TOOLS)

    assert upstream.models == ["test-model", "fallback-model"]


def test_without_a_fallback_model_a_failing_primary_raises_at_once():
    upstream = Upstream((429, {"error": {}}))
    with pytest.raises(LLMUnavailable):
        make_provider(upstream, fallback_model="").generate(MESSAGES, TOOLS)

    assert upstream.models == ["test-model"]


OK = (200, fixture("text.json"))
DOWN = (429, {"error": {}})


def test_a_failed_primary_is_skipped_for_the_cooldown():
    upstream = Upstream(DOWN, OK, OK)
    provider = make_provider(upstream)
    provider.generate(MESSAGES, TOOLS)
    provider.generate(MESSAGES, TOOLS)

    assert upstream.models == ["test-model", "fallback-model", "fallback-model"]


def test_the_primary_is_tried_again_when_the_cooldown_ends():
    clock = Clock()
    upstream = Upstream(DOWN, OK, OK, OK)
    provider = make_provider(upstream, cooldown=60, clock=clock)
    provider.generate(MESSAGES, TOOLS)
    clock.now = 59.9
    provider.generate(MESSAGES, TOOLS)
    clock.now = 60
    provider.generate(MESSAGES, TOOLS)

    assert upstream.models == ["test-model", "fallback-model", "fallback-model", "test-model"]


def test_a_cooldown_of_zero_never_skips_the_primary():
    upstream = Upstream(DOWN, OK, OK, OK)
    provider = make_provider(upstream, cooldown=0)
    provider.generate(MESSAGES, TOOLS)
    provider.generate(MESSAGES, TOOLS)

    assert upstream.models == ["test-model", "fallback-model", "test-model"]


@pytest.mark.parametrize("failure", [httpx.ReadTimeout("hung"), (500, {"error": {}})])
def test_a_timeout_and_a_server_error_start_the_cooldown_too(failure):
    upstream = Upstream(failure, OK, OK)
    provider = make_provider(upstream)
    provider.generate(MESSAGES, TOOLS)
    provider.generate(MESSAGES, TOOLS)

    assert upstream.models == ["test-model", "fallback-model", "fallback-model"]


def test_a_client_error_does_not_start_a_cooldown():
    upstream = Upstream((400, {"error": {}}), OK)
    provider = make_provider(upstream)
    with pytest.raises(LLMUnavailable):
        provider.generate(MESSAGES, TOOLS)
    provider.generate(MESSAGES, TOOLS)

    assert upstream.models == ["test-model", "test-model"]


def test_without_a_fallback_model_there_is_no_cooldown():
    upstream = Upstream(DOWN, OK)
    provider = make_provider(upstream, fallback_model="")
    with pytest.raises(LLMUnavailable):
        provider.generate(MESSAGES, TOOLS)
    provider.generate(MESSAGES, TOOLS)

    assert upstream.models == ["test-model", "test-model"]


def test_a_failing_fallback_during_the_cooldown_raises_llm_unavailable():
    upstream = Upstream(DOWN, OK, (500, {"error": {}}))
    provider = make_provider(upstream)
    provider.generate(MESSAGES, TOOLS)
    with pytest.raises(LLMUnavailable):
        provider.generate(MESSAGES, TOOLS)

    assert upstream.models == ["test-model", "fallback-model", "fallback-model"]


def test_the_cooldown_is_logged_once_when_it_starts_and_not_for_skipped_calls(caplog):
    upstream = Upstream((429, {"error": {"message": FAKE_KEY}}), OK, OK, OK)
    provider = make_provider(upstream)
    with caplog.at_level(logging.DEBUG):
        for _ in range(3):
            provider.generate(MESSAGES, TOOLS)

    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "60" in warnings[0].getMessage()
    assert FAKE_KEY not in caplog.text


def test_a_network_failure_raises_llm_unavailable():
    def refuse(request):
        raise httpx.ConnectError("no route")

    provider = GeminiProvider(FAKE_KEY, "m", "fallback", 0, 8, transport=httpx.MockTransport(refuse))
    with pytest.raises(LLMUnavailable):
        provider.generate(MESSAGES, TOOLS)


@pytest.mark.parametrize("timeout", [8, 7.5])
def test_the_client_timeout_is_the_configured_value(timeout):
    provider = make_provider(Upstream(), timeout=timeout)

    assert provider.client.timeout == httpx.Timeout(timeout)


def test_the_key_is_a_header_and_never_in_the_url():
    upstream = Upstream((200, fixture("text.json")))
    make_provider(upstream).generate(MESSAGES, TOOLS)

    request = upstream.requests[0]
    assert request.headers["x-goog-api-key"] == FAKE_KEY
    assert FAKE_KEY not in str(request.url)


@pytest.mark.parametrize("failure", [429, 400])
def test_the_key_is_in_no_exception_message_and_no_log_record(failure, caplog):
    echo = {"error": {"message": f"bad key {FAKE_KEY}"}}  # even if the upstream echoes the key
    upstream = Upstream((failure, echo), (failure, echo))
    with caplog.at_level(logging.DEBUG), pytest.raises(LLMUnavailable) as raised:
        make_provider(upstream).generate(MESSAGES, TOOLS)

    assert FAKE_KEY not in str(raised.value)
    assert FAKE_KEY not in caplog.text


def object_schemas(node):
    """Every dict in a declaration that says it is an object."""
    if isinstance(node, dict):
        yield from [node] if node.get("type") == "object" else []
        for value in node.values():
            yield from object_schemas(value)
    elif isinstance(node, list):
        for value in node:
            yield from object_schemas(value)


def test_no_declared_object_is_empty_because_gemini_rejects_those():
    for tool in TOOLS:
        for schema in object_schemas(to_declaration(tool)):
            assert schema.get("properties"), tool["name"]


def test_the_final_answer_declaration_keeps_the_nested_chart_spec_properties():
    declaration = to_declaration(next(tool for tool in TOOLS if tool["name"] == "final_answer"))
    chart_spec = declaration["parameters"]["properties"]["chart_spec"]
    assert set(chart_spec["properties"]["type"]["enum"]) == {"bar", "line", "value", "table"}
    assert chart_spec["properties"]["y"]["items"] == {"type": "string"}
    assert chart_spec["required"] == ["type"]
