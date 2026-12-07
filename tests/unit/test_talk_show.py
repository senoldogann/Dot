"""The socket message that names the photo the owner showed (item 2844), and where the session's reader sends it: to the
bridge and the voice's fixed line, never to Cadence's control reader; every other message goes to Cadence as before."""

import asyncio
import json

import pytest

from dotagent.voice.talk_bridge import SHOW_TYPE, shown_attachment
from dotagent.voice.talk_session import _Clock, _read

ID: str = "att_mxdr1w9q_3059bb"


@pytest.mark.parametrize(
    ("text", "named"),
    [
        pytest.param(json.dumps({"type": SHOW_TYPE, "attachment": ID}), ID, id="the message of the phone"),
        pytest.param(json.dumps({"type": "hello", "attachment": ID}), None, id="another type"),
        pytest.param(json.dumps({"type": SHOW_TYPE}), None, id="no attachment"),
        pytest.param(json.dumps({"type": SHOW_TYPE, "attachment": "../../etc/passwd"}), None, id="a path, no id"),
        pytest.param(json.dumps({"type": SHOW_TYPE, "attachment": 7}), None, id="a number"),
        pytest.param(json.dumps([SHOW_TYPE, ID]), None, id="a list"),
        pytest.param('{"type": "show", "attachment": ', None, id="cut short"),
        pytest.param(json.dumps({"type": "played", "note": "show"}), None, id="a word of another message"),
    ],
)
def test_only_a_show_message_with_an_attachment_id_names_a_photo(text: str, named: str | None) -> None:
    assert shown_attachment(text) == named


class _Socket:
    """A socket that gives its messages in order, then says the page left."""

    def __init__(self, texts: list[str]) -> None:
        self._messages: list[dict[str, object]] = [{"type": "websocket.receive", "text": text} for text in texts]
        self._messages.append({"type": "websocket.disconnect"})

    async def receive(self) -> dict[str, object]:
        return self._messages.pop(0)


class _Conversation:
    def __init__(self) -> None:
        self.said: list[str] = []

    async def start(self) -> None: ...

    async def feed_mic(self, pcm: bytes) -> None: ...

    async def say(self, text: str) -> int:
        self.said.append(text)
        return 0

    async def aclose(self) -> None: ...


class _Bridge:
    def __init__(self) -> None:
        self.shown: list[str] = []

    async def show(self, attachment_id: str) -> str:
        self.shown.append(attachment_id)
        return "the fixed line"


async def test_a_show_message_goes_to_the_bridge_and_the_voice_is_told_and_cadence_reads_the_rest() -> None:
    loop: asyncio.AbstractEventLoop = asyncio.get_running_loop()
    read: list[str] = []

    async def read_control(conversation: object, text: str) -> None:
        read.append(text)

    conversation: _Conversation = _Conversation()
    bridge: _Bridge = _Bridge()
    hello: str = json.dumps({"type": "hello"})
    bad: str = json.dumps({"type": SHOW_TYPE, "attachment": "nope"})
    end: str = await _read(
        _Socket([hello, json.dumps({"type": SHOW_TYPE, "attachment": ID}), bad]),  # type: ignore[arg-type]
        conversation,
        read_control,
        bridge,  # type: ignore[arg-type]
        _Clock(loop.time()),
        loop,
        "thr_1",
    )
    assert end == "closed"
    assert bridge.shown == [ID] and conversation.said == ["the fixed line"]
    # The hello and the show message with no id are Cadence's to read, as every other message is.
    assert read == [hello, bad]
