import os

import pytest

from app.agent.providers.factory import get_provider
from app.agent.tools import TOOLS
from app.settings import get_settings

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not os.environ.get("GEMINI_API_KEY"), reason="GEMINI_API_KEY is not set"),
]


def test_gemini_answers_with_a_tool_call():
    """Run: uv run --env-file ../.env pytest tests/test_gemini_live.py --run-live"""
    messages = [
        {"role": "system", "content": "You answer questions about football data. Use the tools."},
        {"role": "user", "content": "Which tables are available?"},
    ]
    reply = get_provider(get_settings()).generate(messages, TOOLS)

    assert reply.tool_call is not None
    assert reply.tool_call.name in {tool["name"] for tool in TOOLS}
    assert reply.input_tokens > 0
