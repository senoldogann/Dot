"""The new chat's fixed drafts follow the daemon's actual tools, signed-in accounts and bot bounds."""

from dotagent.server.chat_starters import GENERAL_STARTERS, chat_starters, starter_decks
from dotagent.store.models import AgentRecord


def _bot(role: str, *tools: str) -> AgentRecord:
    return AgentRecord(
        id="starter-bot",
        name="A bot",
        role=role,
        instructions="Private role instructions.",
        tools=tools,
        effort=None,
        approvals=None,
        created_at=0,
        updated_at=0,
        made_by=None,
        look=None,
        paused_at=None,
    )


def test_starters_offer_mail_and_calendar_only_with_an_account_and_the_right_tools() -> None:
    tools = {"mail_search", "mail_read", "calendar_events", "list_dir", "generate_image"}
    assert chat_starters(tools, False) == ("downloads", "cartoon", *GENERAL_STARTERS)
    assert chat_starters(tools, True) == ("mail", "calendar", *GENERAL_STARTERS)
    assert chat_starters({"mail_search"}, True) == GENERAL_STARTERS
    assert chat_starters(set(), False) == GENERAL_STARTERS


def test_a_bot_prioritises_its_role_without_claiming_tools_it_cannot_use() -> None:
    tools = {"mail_search", "mail_read", "calendar_events", "list_dir", "generate_image"}
    artist = _bot("Çizim ve tasarım", "generate_image", "list_dir")
    assert starter_decks(tools, True, [artist]) == {
        "dot": ("mail", "calendar", *GENERAL_STARTERS),
        artist.id: ("cartoon", "downloads", *GENERAL_STARTERS),
    }
    assert chat_starters(tools, True, _bot("Art director", "calendar_events")) == ("calendar", *GENERAL_STARTERS)
    assert chat_starters(tools - {"generate_image"}, True, artist) == ("downloads", *GENERAL_STARTERS)


def test_a_role_matches_whole_words_not_the_letters_inside_them() -> None:
    """Item 3024: "smart" holds "art" and "profile" holds "file", and neither puts a card first."""
    tools = {"mail_search", "mail_read", "calendar_events", "list_dir", "generate_image"}
    plain = ("mail", "calendar", *GENERAL_STARTERS)
    assert chat_starters(tools, True, _bot("A smart helper", *tools)) == plain
    assert chat_starters(tools, True, _bot("Keeps a profile up to date", *tools)) == plain
    # The same words, whole, still do.
    assert chat_starters(tools, True, _bot("Smart art, drawn.", *tools)) == ("cartoon", "mail", *GENERAL_STARTERS)
    assert chat_starters(tools, True, _bot("Tidy the FILES", *tools)) == ("downloads", "mail", *GENERAL_STARTERS)
