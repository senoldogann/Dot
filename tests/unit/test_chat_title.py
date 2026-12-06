"""A new chat takes a title for the first run the owner starts in the app, typed or spoken (items 2261 and 2675):
``titles_chat`` names both of the app's sources (``APP_MESSAGE_SOURCES``) as it names the first line the chat still
bears. The fast model's title and the event it writes are covered by ``tests/smoke/test_chat_title.py``."""

from dotagent.agent.chat_title import thread_title, titles_chat
from dotagent.server import CLI_SOURCE, UI_SOURCE, VOICE_SOURCE

GOAL: str = "Merhaba, bu akşam hava nasıl?"


def test_the_title_check_admits_a_spoken_first_message_as_a_typed_one() -> None:
    title: str = thread_title(GOAL)
    assert titles_chat(UI_SOURCE, None, title, title)
    assert titles_chat(VOICE_SOURCE, None, title, title)


def test_a_follow_up_of_either_source_a_command_and_a_name_the_owner_typed_take_no_title() -> None:
    title: str = thread_title(GOAL)
    assert not titles_chat(UI_SOURCE, "run_parent", title, title)
    assert not titles_chat(VOICE_SOURCE, "run_parent", title, title)
    assert not titles_chat(CLI_SOURCE, None, title, title)
    assert not titles_chat(VOICE_SOURCE, None, "Gizlilik", title)
