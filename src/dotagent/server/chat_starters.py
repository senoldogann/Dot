"""Small, fixed drafts for a new chat. No account address, role text or model output becomes a draft."""

from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from typing import Literal

from dotagent.agent.bounds import bounded_tools
from dotagent.store.models import DOT_AGENT_ID, AgentRecord
from dotagent.tools.images import GENERATE_IMAGE_TOOL
from dotagent.tools.mail_calendar import CALENDAR_EVENTS_TOOL, MAIL_READ_TOOL, MAIL_SEARCH_TOOL

type ChatStarter = Literal["mail", "calendar", "downloads", "cartoon", "week", "draft", "ideas", "explain"]

GENERAL_STARTERS: tuple[ChatStarter, ...] = ("week", "draft", "ideas", "explain")
# A role can put one of the eligible cards first, never add access or supply the card's words.
_SPECIAL: tuple[tuple[ChatStarter, frozenset[str], bool, tuple[str, ...]], ...] = (
    ("mail", frozenset({MAIL_SEARCH_TOOL, MAIL_READ_TOOL}), True, ("mail", "inbox", "email", "posta")),
    ("calendar", frozenset({CALENDAR_EVENTS_TOOL}), True, ("calendar", "plan", "schedule", "takvim")),
    ("downloads", frozenset({"list_dir"}), False, ("clean", "file", "tidy", "dosya", "temiz", "düzen")),
    ("cartoon", frozenset({GENERATE_IMAGE_TOOL}), False, ("art", "design", "draw", "illustrat", "çiz", "tasarım")),
)


def chat_starters(
    tools: AbstractSet[str], signed_in: bool, agent: AgentRecord | None = None
) -> tuple[ChatStarter, ...]:
    """Four always-editable conversation drafts, plus at most two things this bot is set up to do."""
    bound: frozenset[str] | None = bounded_tools(agent)
    allowed: AbstractSet[str] = tools if bound is None else tools & bound
    role: str = "" if agent is None else agent.role.casefold()
    relevant = sorted(_SPECIAL, key=lambda card: not any(word in role for word in card[3]))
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
