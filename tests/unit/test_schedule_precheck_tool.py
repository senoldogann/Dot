"""The model's check for a schedule (item 2657): what `schedule_create` and `schedule_watch` take, and what they
refuse. A check is held to the API's rules: the plain file name of an executable in Dot's checks folder
(`check_name` and `ready_check`, through plans.py, which also keeps it to a repeating schedule and away from watched
sources).
"""

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from dotagent.core.errors import ToolInputError
from dotagent.scheduler.plans import UNSET_OPTIONS
from dotagent.tools.schedule import CreateArgs, WatchArgs, edited_plan, watch_edit

GOAL: str = "Tell me when the price falls below 90."
ID: str = "sch_1a2b3c4d5e"


def test_create_takes_the_file_name_of_a_check() -> None:
    args: CreateArgs = CreateArgs.model_validate(
        {"name": "Price", "goal": GOAL, "cron": "0 9 * * *", "precheck": "price-drop.sh"}
    )
    assert args.precheck == "price-drop.sh"
    assert args.watch == []


def test_create_refuses_a_check_on_a_one_time_schedule() -> None:
    with pytest.raises(ValidationError, match="repeating schedule"):
        CreateArgs.model_validate({"name": "Once", "goal": GOAL, "at": "2099-01-01T09:00", "precheck": "price-drop.sh"})


def test_create_refuses_a_check_beside_watched_sources() -> None:
    with pytest.raises(ValidationError, match="not both"):
        CreateArgs.model_validate(
            {"name": "Both", "goal": GOAL, "cron": "0 9 * * *", "watch": ["mail"], "precheck": "price-drop.sh"}
        )


def test_create_refuses_a_check_for_a_command_schedule() -> None:
    with pytest.raises(ValidationError, match="runs no check"):
        CreateArgs.model_validate(
            {"name": "Digest", "command": "./digest.sh", "cron": "0 9 * * *", "precheck": "price-drop.sh"}
        )


@pytest.mark.parametrize("name", ["../price.sh", "/tmp/price.sh", ".hidden", "with space.sh", "a" * 81])
def test_a_check_is_a_plain_file_name_in_the_checks_folder(name: str) -> None:
    with pytest.raises(ValidationError, match="file name"):
        CreateArgs.model_validate({"name": "Price", "goal": GOAL, "cron": "0 9 * * *", "precheck": name})


def test_watch_takes_a_check_and_leaves_watched_sources_alone() -> None:
    args: WatchArgs = WatchArgs.model_validate({"schedule_id": ID, "precheck": "price-drop.sh"})
    assert args.precheck == "price-drop.sh"
    assert args.watch is None
    assert "watch" not in args.model_fields_set
    cleared: WatchArgs = WatchArgs.model_validate({"schedule_id": ID, "precheck": None})
    assert "precheck" in cleared.model_fields_set and cleared.precheck is None
    sources: WatchArgs = WatchArgs.model_validate({"schedule_id": ID, "watch": ["mail"]})
    assert sources.watch == ["mail"]
    assert "precheck" not in sources.model_fields_set


def test_watch_refuses_a_call_that_names_neither_or_both() -> None:
    with pytest.raises(ValidationError, match="give watch or precheck"):
        WatchArgs.model_validate({"schedule_id": ID})
    with pytest.raises(ValidationError, match="not both"):
        WatchArgs.model_validate({"schedule_id": ID, "watch": ["mail"], "precheck": "price-drop.sh"})
    with pytest.raises(ValidationError, match="file name"):
        WatchArgs.model_validate({"schedule_id": ID, "precheck": "../price.sh"})


def _record(**changes: object) -> SimpleNamespace:
    """The repeating schedule ``record`` as the store keeps it, with what ``changes`` replaces."""
    fields: dict[str, object] = {
        "id": ID,
        "name": "Price",
        "goal": GOAL,
        "cron": "0 9 * * *",
        "at": None,
        "mode": "task",
        "options": UNSET_OPTIONS.model_copy(update={"watch": (), "precheck": None}),
    }
    fields.update(changes)
    return SimpleNamespace(**fields)


def test_a_watch_call_sets_what_it_names_and_keeps_the_rest() -> None:
    plain: SimpleNamespace = _record()
    sources: WatchArgs = WatchArgs.model_validate({"schedule_id": ID, "watch": ["mail"]})
    assert watch_edit(sources, plain) == (("mail",), None)
    checked: SimpleNamespace = _record(options=UNSET_OPTIONS.model_copy(update={"precheck": "old.sh"}))
    cleared: WatchArgs = WatchArgs.model_validate({"schedule_id": ID, "precheck": None})
    assert watch_edit(cleared, checked) == ((), None)
    emptied: WatchArgs = WatchArgs.model_validate({"schedule_id": ID, "watch": []})
    assert watch_edit(emptied, checked) == ((), "old.sh")


def test_changing_the_check_keeps_the_schedule_beside_it() -> None:
    record: SimpleNamespace = _record()
    plan = edited_plan(record, record.options.watch, "price-drop.sh")
    assert (plan.name, plan.goal, plan.cron, plan.mode) == ("Price", GOAL, "0 9 * * *", "task")
    assert (plan.options.precheck, plan.options.watch) == ("price-drop.sh", ())


def test_a_one_time_schedule_takes_no_check() -> None:
    once: SimpleNamespace = _record(cron=None, at="2099-01-01T09:00")
    with pytest.raises(ToolInputError, match="repeating schedule"):
        edited_plan(once, (), "price-drop.sh")
    with pytest.raises(ToolInputError, match="repeating schedule"):
        edited_plan(once, ("mail",), None)
