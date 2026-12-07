"""A new chat takes a title for the first run the owner starts in the app, typed or spoken (items 2261 and 2675):
``titles_chat`` names both of the app's sources (``APP_MESSAGE_SOURCES``) as it names the first line the chat still
bears. The fast model's title and the event it writes are covered by ``tests/smoke/test_chat_title.py``."""

import pytest

from dotagent.agent.chat_title import _SYSTEM, chat_title, thread_title, titles_chat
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


@pytest.mark.parametrize(
    ("reply", "title"),
    [
        ('**Chat title:** "Reading protected files."', "Reading protected files"),
        ('Salt Chat Title: "History of salt essay', "History of salt essay"),
        ("Ginizzle titled: Protected file read request", "Protected file read request"),
        ("Sohbet başlığı: Gelecek haftanın planı", "Gelecek haftanın planı"),
        ("Flights: what to pack", "Flights: what to pack"),
        ("Project title: First steps", "Project title: First steps"),
        ("Proje başlık: İlk adımlar", "Proje başlık: İlk adımlar"),
        ("Chat title:", None),
    ],
)
def test_a_generated_title_keeps_its_subject_but_not_a_preamble(reply: str, title: str | None) -> None:
    assert chat_title(reply, "stop", ()) == title


def test_the_title_prompt_uses_the_request_language_without_examples_to_copy() -> None:
    assert "same language" in _SYSTEM
    assert "Weekly hours report" not in _SYSTEM
    assert "Diş hekimi randevuları" not in _SYSTEM
    assert "do not add a label" in _SYSTEM
