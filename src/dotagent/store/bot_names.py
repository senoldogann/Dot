"""A bot's name (item 2717): one of a kind, and never the lead's. ``find_agent`` finds a bot by its name and returns the
oldest of two that share one, so a message to "Scout" would never reach the newer Scout; a bot named "Dot" would answer
for the lead in a group chat. The Agents page, an import, a rename and the ``create_agent`` tool all ask
:func:`name_refusal`."""

import html
from collections.abc import Iterable

from dotagent.store.models import DOT_AGENT


def name_key(name: str) -> str:
    """A name as bots are told apart by it: read without regard to case, to the spaces around it nor to a page's escapes
    ("&amp;" is "&", item 901)."""
    return html.unescape(name).strip().casefold()


def name_refusal(name: str, others: Iterable[str]) -> str | None:
    """Why a bot may not take ``name`` beside the bots named ``others``, in words that say what to do; ``None`` when it
    may."""
    wanted: str = name_key(name)
    if wanted == name_key(DOT_AGENT.name):
        return "Dot is the lead's name; choose another for the agent"
    if any(name_key(other) == wanted for other in others):
        return "an agent has that name already; message it, or choose another name"
    return None
