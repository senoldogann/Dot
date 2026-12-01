"""Command schedules (item 2323): a schedule whose firings run a command line on its cron, with no model, through the
run's own ``shell`` tool (``dotagent.agent.command_run``), so that daily automation stays in Dot, where it is shown,
recorded and stopped, rather than in launchd or cron. Pure functions."""

from dotagent.store.models import ScheduleCommand

# How much of a command's output its run keeps as its answer, after the line of its exit code: the end, where a script
# says how it went. The run's step keeps more of it.
ANSWER_TAIL_CHARS: int = 2000


def command_goal(command: ScheduleCommand) -> str:
    """The goal a command schedule keeps and its runs show (item 2323): what each firing runs and where. The owner's
    words for the run's review, and what a client that knows nothing of commands shows."""
    where: str = "" if command.cwd is None else f" in {command.cwd}"
    return f"Run the command{where}, killed after {command.timeout_s} s: {command.command}"


def command_answer(text: str, limit: int) -> str:
    """The answer of a command firing's run from its shell step's ``text`` (``[exit 0 in 1.2s]`` and the output): the
    first line whole, then at most ``limit`` characters of the end of the output, marked when cut."""
    header, _, body = text.partition("\n")
    output: str = body.strip()
    if not output:
        return header
    if len(output) <= limit:
        return f"{header}\n{output}"
    return f"{header}\n[… {len(output) - limit} characters before]\n{output[-limit:]}"
