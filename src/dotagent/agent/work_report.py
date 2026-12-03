"""What a work order's note to its lead carries for the pages (item 2451): the lead's model reads the note's words, the
pages draw the order, its agent, how it ended and the agent's own words from these fields."""

from dotagent.core.types import FrozenModel

# The ``source`` of a ``steer`` event that tells the lead a work order came back (item 2451): the pages draw it from its
# fields, as one folded line, not from the note's words to the model.
WORK_REPORT_SOURCE: str = "work_report"


class WorkReport(FrozenModel):
    """What a work order's note to its lead says (item 2451), for a page to draw it without reading the note's words to
    the model: the order (``order_id``, ``order_title``), the ``agent`` that worked on it, how its attempt ended
    (``ended_as``: the run's status, ``handed_back`` when the run handed its part back, or ``stuck`` when the follow-up
    sent the order to review: its run never started, is lost or is past its due time), and the ``report``, the agent's
    own words (or, when ``stuck``, why), never fenced: the event's ``tainted`` says whether third parties could author
    them. ``attempt_run_id`` is the attempt's run whose end the note tells, for a page to draw that end once: the report
    stands in the place of the bot's "Message from" row of that run (item 2588); ``None`` when ``stuck``, as the
    follow-up told no run's end and the run's own answer, if it comes, is its own row."""

    order_id: str
    order_title: str
    agent: str
    ended_as: str
    report: str
    attempt_run_id: str | None
