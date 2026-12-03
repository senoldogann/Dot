"""A page's confirm dialog is accepted only when the reviewed step authorizes its side effect."""

from types import SimpleNamespace
from typing import cast

import pytest
from playwright.async_api import Dialog

from dotagent.browser.pages import Tab, _on_dialog


class _Dialog:
    type: str = "confirm"

    def __init__(self, message: str) -> None:
        self.message = message
        self.accepted = False
        self.dismissed = False

    async def accept(self) -> None:
        self.accepted = True

    async def dismiss(self) -> None:
        self.dismissed = True


async def _resolve(
    message: str,
    reviewed_flags: frozenset[str] | None,
    confirm_step_flags: frozenset[str] | None,
) -> _Dialog:
    tab: Tab = cast(
        Tab,
        SimpleNamespace(
            events=0,
            accept_confirms=True,
            reviewed_flags=reviewed_flags,
            confirm_step_flags=confirm_step_flags,
            notes=[],
        ),
    )
    dialog: _Dialog = _Dialog(message)
    await _on_dialog(tab, cast(Dialog, dialog))
    return dialog


@pytest.mark.parametrize(
    "message",
    [
        "Are you sure you want to send this message?",
        "Are you sure you want to post this?",
        "Are you sure you want to delete this?",
    ],
)
async def test_a_generic_confirm_setting_cannot_authorize_a_side_effect(message: str) -> None:
    dialog: _Dialog = await _resolve(message, frozenset(), frozenset())

    assert dialog.dismissed and not dialog.accepted


async def test_a_harmless_confirm_is_still_accepted() -> None:
    dialog: _Dialog = await _resolve("Proceed?", frozenset(), frozenset())

    assert dialog.accepted and not dialog.dismissed


async def test_another_steps_authorization_cannot_authorize_this_confirm() -> None:
    dialog: _Dialog = await _resolve("Are you sure you want to delete this?", frozenset({"destructive"}), frozenset())

    assert dialog.dismissed and not dialog.accepted


@pytest.mark.parametrize(
    ("message", "flags"),
    [
        ("Are you sure you want to send this message?", frozenset({"external_send", "message_send"})),
        ("Are you sure you want to post this?", frozenset({"public_post"})),
        ("Are you sure you want to delete this?", frozenset({"destructive"})),
    ],
)
async def test_a_confirm_matches_the_reviewed_step_that_triggers_it(message: str, flags: frozenset[str]) -> None:
    dialog: _Dialog = await _resolve(message, flags, flags)
    assert dialog.accepted and not dialog.dismissed


async def test_yolo_and_free_keep_the_existing_confirm_behavior() -> None:
    dialog: _Dialog = await _resolve("Are you sure you want to delete this?", None, None)

    assert dialog.accepted and not dialog.dismissed
