"""The app's first run gives its chat a title while its first-message title still stands."""

from dotagent.agent.chat_title import titles_chat
from dotagent.server import UI_SOURCE, VOICE_SOURCE


def test_a_typed_or_spoken_first_message_titles_a_new_chat() -> None:
    assert titles_chat(UI_SOURCE, None, "First message", "First message")
    assert titles_chat(VOICE_SOURCE, None, "First message", "First message")
    assert not titles_chat("schedule", None, "First message", "First message")
    assert not titles_chat(VOICE_SOURCE, "parent_run", "First message", "First message")
    assert not titles_chat(VOICE_SOURCE, None, "Chosen title", "First message")
