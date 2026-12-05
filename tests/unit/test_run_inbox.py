import asyncio

import pytest

from dotagent.agent.attachments import RunInbox, UserInput


def test_closing_notes_rejects_late_dot_notes_but_keeps_owner_input() -> None:
    inbox: RunInbox = RunInbox()
    inbox.close_notes()
    with pytest.raises(asyncio.QueueShutDown):
        inbox.put_nowait(UserInput(text="report", files=(), question_id=None, vouches=False, said="", of_dot=True))

    owner_input: UserInput = UserInput(text="continue", files=(), question_id=None, vouches=False, said="")
    inbox.put_nowait(owner_input)
    assert inbox.first() == owner_input
