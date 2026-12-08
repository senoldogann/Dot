"""What a helper's late report carries for the pages (item 2899): the note the lead's model reads has Dot's words to the
model around the report (a system note, the run's id, a fence with a nonce), which no page shows the owner. The pages
draw the report from these fields instead of reading the note's words."""

from dotagent.core.types import FrozenModel


class ReportedBack(FrozenModel):
    """The report of a helper that ended after the run that started it went on without it, as its ``steer`` event
    carries it: the helper's own words (``report``: never fenced, so a page draws them as it draws any answer; the
    event's ``tainted`` mark says whether third parties could author them) and who wrote them. A helper that is a bot's
    reply to a message (``message_agent``) names the bot (``agent_name`` and ``agent_id``, whose face a page wears); any
    other helper names none. ``group`` says that the report is a member's reply in a group chat (item 2900): a page
    draws it as that member's own message there, and as a folded line anywhere else."""

    report: str
    agent_id: str | None
    agent_name: str | None
    group: bool = False


# What a page says when the helper ended with no words of its own.
NO_REPORT_WORDS: str = "(it reported nothing)"


def report_words(result: str) -> str:
    """The words of a helper's end as a page shows them: its result trimmed, else :data:`NO_REPORT_WORDS`."""
    return result.strip() or NO_REPORT_WORDS
