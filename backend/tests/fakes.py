from app.agent.provider import LLMReply, ToolCall


def tool_reply(name: str, /, input_tokens: int = 0, output_tokens: int = 0, **args) -> LLMReply:
    return LLMReply(
        tool_call=ToolCall(id=f"call-{name}", name=name, args=args),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )


def text_reply(text: str) -> LLMReply:
    return LLMReply(text=text)


class FakeLLM:
    """Returns the scripted replies in order. `received` keeps the messages of each call."""

    def __init__(self, script: list[LLMReply]):
        self.script = list(script)
        self.received: list[list[dict]] = []

    @property
    def calls(self) -> int:
        return len(self.received)

    def generate(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        self.received.append(list(messages))  # copy: the loop keeps appending to its list
        if len(self.received) > len(self.script):
            raise AssertionError("FakeLLM script ran out: the loop called the LLM more often than scripted")
        return self.script[len(self.received) - 1]
