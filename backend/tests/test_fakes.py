import pytest

from tests.fakes import FakeLLM, text_reply, tool_reply


def test_fake_llm_returns_scripted_replies_in_order_and_counts_calls():
    first, second = text_reply("one"), tool_reply("list_tables")
    llm = FakeLLM([first, second])
    assert llm.generate([{"role": "user", "content": "a"}], []) is first
    assert llm.generate([], []) is second
    assert llm.calls == 2
    assert llm.received[0] == [{"role": "user", "content": "a"}]


def test_fake_llm_fails_loudly_when_the_script_runs_out():
    llm = FakeLLM([text_reply("only one")])
    llm.generate([], [])
    with pytest.raises(AssertionError):
        llm.generate([], [])
