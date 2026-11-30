"""Which stored tool results are failed calls (item 1722): a ``tool_result`` event whose ``ok`` is false and that is not
``steered``, a call Dot's own rule turned another way (:class:`dotagent.core.errors.ToolSteer`), nor ``refused``, a call
the policy or a tool said no to (:class:`dotagent.tools.base.ToolResult`). ``ok`` says whether the call did its job,
which neither of those did; the counts of failures leave both out."""

from dotagent.core.types import JsonObject


def failed_result_sql(data: str) -> str:
    """The SQL condition that the event JSON in the column ``data`` is a failed call."""
    return (
        f"(json_extract({data}, '$.ok') = 0 AND COALESCE(json_extract({data}, '$.steered'), 0) = 0"
        f" AND COALESCE(json_extract({data}, '$.refused'), 0) = 0)"
    )


def failed_result(data: JsonObject) -> bool:
    """Whether the data of a ``tool_result`` event is a failed call, as :func:`failed_result_sql` reads it."""
    return data.get("ok") is False and data.get("steered") is not True and data.get("refused") is not True
