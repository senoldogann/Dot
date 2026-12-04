"""What the owner's own record showed models trip on (item 879): an edit sent with another tool's names for its
texts, a wait or a count past its bound, and an app's server that failed answered as Dot's own fault."""

import pytest
from pydantic import ValidationError

from dotagent.core.errors import McpError, PluginError, SkillError
from dotagent.server.app import status_for
from dotagent.tools.browser import FindArgs, ScrollArgs, WaitTextArgs
from dotagent.tools.files import EditFileArgs, SearchFilesArgs, WriteFileArgs
from dotagent.tools.mail_calendar import MailReadArgs
from dotagent.tools.memory import SearchArgs
from dotagent.tools.schema import tool_parameters_schema
from dotagent.tools.terminal import ReadArgs


@pytest.mark.parametrize(("old", "new"), [("old", "new"), ("old_text", "new_text"), ("old_string", "new_string")])
def test_an_edit_reads_the_names_other_edit_tools_give_its_texts(old: str, new: str) -> None:
    args: EditFileArgs = EditFileArgs.model_validate({"path": "a.txt", old: "before", new: "after"})
    assert (args.old, args.new) == ("before", "after")


def test_an_edit_that_names_one_text_twice_is_refused_and_the_model_is_shown_old_and_new() -> None:
    with pytest.raises(ValidationError):
        EditFileArgs.model_validate({"path": "a.txt", "old": "x", "new": "y", "new_text": "z"})
    assert set(tool_parameters_schema(EditFileArgs)["properties"]) == {"path", "old", "new", "replace_all"}  # type: ignore[arg-type]


def test_a_write_reads_its_content_by_the_name_file_text_too() -> None:
    """Item 1902: Claude models sent ``file_text``, the name Anthropic's text editor tool gives a new file's content,
    five times in two days, each call refused."""
    args: WriteFileArgs = WriteFileArgs.model_validate({"path": "a.txt", "file_text": "hello"})
    assert args.content == "hello"
    assert WriteFileArgs.model_validate({"path": "a.txt", "content": "x"}).content == "x"
    with pytest.raises(ValidationError):
        WriteFileArgs.model_validate({"path": "a.txt", "content": "x", "file_text": "y"})
    assert set(tool_parameters_schema(WriteFileArgs)["properties"]) == {"path", "content"}  # type: ignore[arg-type]


def test_a_search_of_files_reads_its_pattern_by_the_name_query_too() -> None:
    """Item 1176: a run on the Claude plan sent ``query`` for ``pattern`` four times, each call refused."""
    args: SearchFilesArgs = SearchFilesArgs.model_validate({"query": "HiQ|Bondata", "path": "job-applications.md"})
    assert args.pattern == "HiQ|Bondata"
    assert SearchFilesArgs.model_validate({"pattern": "x"}).pattern == "x"
    with pytest.raises(ValidationError):
        SearchFilesArgs.model_validate({"pattern": "x", "query": "y"})
    assert set(tool_parameters_schema(SearchFilesArgs)["properties"]) == {"pattern", "path", "glob", "ignore_case"}  # type: ignore[arg-type]


def test_a_find_on_the_page_reads_its_text_by_the_name_query_too() -> None:
    """Item 2600: runs on the Claude plan sent ``query`` for ``text`` to browser_find five times, each call refused."""
    assert FindArgs.model_validate({"query": "password input field"}).text == "password input field"
    assert FindArgs.model_validate({"text": "Add to cart", "limit": 5}).text == "Add to cart"
    with pytest.raises(ValidationError):
        FindArgs.model_validate({"text": "x", "query": "y"})
    assert set(tool_parameters_schema(FindArgs)["properties"]) == {"text", "limit"}  # type: ignore[arg-type]


def test_a_scroll_with_no_direction_goes_down_and_reads_its_distance_by_the_name_amount_too() -> None:
    """Item 2601: runs on the Claude plan sent browser_scroll ``{}``, ``{"ref": ...}`` and ``{"amount": "500"}``,
    each call refused and sent again as a scroll down."""
    assert ScrollArgs.model_validate({}).direction == "down"
    assert ScrollArgs.model_validate({"ref": "f1e126"}).direction == "down"
    assert ScrollArgs.model_validate({"direction": "down", "amount": "500"}).pixels == 500
    assert ScrollArgs.model_validate({"direction": "up", "pixels": 300}).pixels == 300
    with pytest.raises(ValidationError):
        ScrollArgs.model_validate({"pixels": 1, "amount": 2})
    assert set(tool_parameters_schema(ScrollArgs)["properties"]) == {"direction", "pixels", "ref"}  # type: ignore[arg-type]


def test_a_mail_read_reads_its_message_id_by_the_name_id_too() -> None:
    """Item 2602: runs sent ``id`` for ``message_id`` to mail_read four times, each call refused and sent again."""
    assert MailReadArgs.model_validate({"account": "a@b.c", "id": "1a233c80"}).message_id == "1a233c80"
    assert MailReadArgs.model_validate({"account": "a@b.c", "message_id": "1a233c80"}).message_id == "1a233c80"
    with pytest.raises(ValidationError):
        MailReadArgs.model_validate({"account": "a@b.c", "id": "x", "message_id": "y"})
    assert set(tool_parameters_schema(MailReadArgs)["properties"]) == {"account", "message_id"}  # type: ignore[arg-type]


def test_a_wait_or_a_count_past_its_bound_is_read_as_the_bound() -> None:
    assert ReadArgs.model_validate({"session": "t1", "wait_s": 120}).wait_s == 60
    assert SearchArgs.model_validate({"query": "thesis", "limit": 50}).limit == 20
    assert WaitTextArgs.model_validate({"text": "Done", "timeout_s": 90}).timeout_s == 60
    assert WaitTextArgs.model_validate({"text": "Done"}).timeout_s is None
    # Below its floor it is still refused: the cap is for a call made too long, not for one that makes no sense.
    with pytest.raises(ValidationError):
        ReadArgs.model_validate({"session": "t1", "wait_s": -1})


@pytest.mark.parametrize("error", [McpError("the server ended", {}), SkillError("no skill", {}), PluginError("no", {})])
def test_an_apps_server_or_a_file_that_failed_is_the_owners_to_read_not_a_fault_of_dots(error: Exception) -> None:
    assert status_for(error) == 422  # type: ignore[arg-type]
