"""Small, fixed drafts for a new chat. No account address, role text or model output becomes a draft."""

import re
from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from typing import Literal

from dotagent.agent.bounds import bounded_tools
from dotagent.store.models import DOT_AGENT_ID, AgentRecord
from dotagent.tools.images import GENERATE_IMAGE_TOOL
from dotagent.tools.mail_calendar import CALENDAR_EVENTS_TOOL, MAIL_READ_TOOL, MAIL_SEARCH_TOOL

type ChatStarter = Literal["mail", "calendar", "downloads", "cartoon", "week", "draft", "ideas", "explain"]

GENERAL_STARTERS: tuple[ChatStarter, ...] = ("week", "draft", "ideas", "explain")
# A role can put one of the eligible cards first, never add access or supply the card's words. The words are whole words
# of the role, each form listed (item 3024): "smart" holds no "art" and "profile" no "file", as a substring match read.
_SPECIAL: tuple[tuple[ChatStarter, frozenset[str], bool, frozenset[str]], ...] = (
    (
        "mail",
        frozenset({MAIL_SEARCH_TOOL, MAIL_READ_TOOL}),
        True,
        frozenset({"mail", "inbox", "email", "emails", "posta", "postalar"}),
    ),
    (
        "calendar",
        frozenset({CALENDAR_EVENTS_TOOL}),
        True,
        frozenset({"calendar", "calendars", "plan", "plans", "planner", "planning", "schedule", "schedules", "takvim"}),
    ),
    (
        "downloads",
        frozenset({"list_dir"}),
        False,
        frozenset({"clean", "file", "files", "tidy", "dosya", "dosyalar", "temiz", "temizlik", "düzen"}),
    ),
    (
        "cartoon",
        frozenset({GENERATE_IMAGE_TOOL}),
        False,
        frozenset(
            {"art", "artist", "design", "designer", "draw", "drawing", "illustrator", "illustration", "illustrate"}
            | {"çiz", "çizim", "çizer", "tasarım", "tasarımcı"}
        ),
    ),
)
_WORDS: re.Pattern[str] = re.compile(r"[^\W\d_]+")


def chat_starters(
    tools: AbstractSet[str], signed_in: bool, agent: AgentRecord | None = None
) -> tuple[ChatStarter, ...]:
    """Four always-editable conversation drafts, plus at most two things this bot is set up to do."""
    bound: frozenset[str] | None = bounded_tools(agent)
    allowed: AbstractSet[str] = tools if bound is None else tools & bound
    words: frozenset[str] = frozenset(_WORDS.findall("" if agent is None else agent.role.casefold()))
    relevant = sorted(_SPECIAL, key=lambda card: words.isdisjoint(card[3]))
    cards: list[ChatStarter] = [
        starter for starter, needs, account, _ in relevant if needs <= allowed and (signed_in or not account)
    ]
    return (*cards[:2], *GENERAL_STARTERS)


def starter_decks(
    tools: AbstractSet[str], signed_in: bool, agents: Sequence[AgentRecord]
) -> dict[str, tuple[ChatStarter, ...]]:
    return {
        DOT_AGENT_ID: chat_starters(tools, signed_in),
        **{bot.id: chat_starters(tools, signed_in, bot) for bot in agents},
    }
