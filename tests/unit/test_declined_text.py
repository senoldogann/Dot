"""The reply a refusal move reads (item 2201): the text of a reply that calls no tool, or the answer of a finish that
is all it calls; a reply that acts is work."""

from dotagent.agent.loop import declined_text
from dotagent.llm.types import ModelReply, ToolCall, Usage
from dotagent.tools.meta import FINISH_TOOL


def _reply(text: str, calls: tuple[ToolCall, ...]) -> ModelReply:
    return ModelReply(
        model="m",
        text=text,
        thinking="",
        tool_calls=calls,
        usage=Usage(input_tokens=1, output_tokens=1, cached_tokens=0),
        finish="stop",
        raw_finish="stop",
        raw=(),
    )


def test_the_words_that_may_decline_are_the_text_or_the_answer_of_a_finish_alone() -> None:
    assert declined_text(_reply("I can't help with that.", ())) == "I can't help with that."
    finish: ToolCall = ToolCall(id="c1", name=FINISH_TOOL, arguments={"answer": "I cannot do this.", "success": False})
    assert declined_text(_reply("", (finish,))) == "I cannot do this."
    acting: ToolCall = ToolCall(id="c2", name="shell", arguments={"command": "ls"})
    assert declined_text(_reply("", (acting, finish))) is None
