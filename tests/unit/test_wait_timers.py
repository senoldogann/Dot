"""A bare timer is no condition for wait_until (item 2754): a bot waited on ``sleep 90; echo ok`` although told not to
set timers. A command that only sleeps, or sleeps and then always succeeds, is refused; one that checks anything, a
sleep in a polling loop too, is waited on."""

import pytest

from dotagent.tools.waits import bare_timer


@pytest.mark.parametrize(
    "command",
    [
        "sleep 90",
        "sleep 90; echo ok",
        "sleep 5 && true",
        "sleep 5 || :",
        "sleep 1\nprintf done",
        "(sleep 3; echo done)",
        "{ sleep 3; exit 0; }",
        "timeout 60 sleep 90",
        "timeout -s KILL 30 true; sleep 2",
        "timeout 60",
    ],
)
def test_a_command_that_only_waits_is_a_bare_timer(command: str) -> None:
    assert bare_timer(command)


@pytest.mark.parametrize(
    "command",
    [
        "sleep 30; test -f out.zip",
        "sleep 60 && grep -q done build.log",
        "until test -f out.zip; do sleep 2; done",
        "while pgrep -f build; do sleep 5; done",
        "timeout 30 test -f out.zip",
        "pgrep -f build",
        "echo ok",
        'sleep 3; echo "a;b" | grep -q a',
        'sleep "5',
    ],
)
def test_a_command_that_checks_anything_is_no_bare_timer(command: str) -> None:
    assert not bare_timer(command)
