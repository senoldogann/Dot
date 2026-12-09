"""Chart replies are exact, stay in the chat and never outrun its queue."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from dotagent.core.errors import InvalidValueError, RunConflict
from dotagent.server.result_card_reply import reply_opening
from dotagent.server.sending import send_once
from dotagent.server.views import StartRunRequest
from dotagent.store.db import Store
from dotagent.store.models import NO_PICKS, CardReply, RunRecord


async def _start(store: Store, thread: str, goal: str, event_id: int | None = None) -> RunRecord:
    return await store.create_run(
        thread,
        goal,
        "chat",
        "test:model",
        None,
        "ui",
        "medium",
        "standard",
        None,
        "ask",
        False,
        None,
        "owner",
        reply_event_id=event_id,
    )


async def test_chart_reply_does_not_jump_waiting_work_or_start_with_rewound_data(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "shots")
    try:
        thread = await store.create_thread("Chart chat", "ui")
        origin = await _start(store, thread.id, "Show me a chart")
        shown = await store.add_event(
            origin.id,
            "cards_shown",
            {
                "version": 1,
                "cards": [
                    {
                        "kind": "chart",
                        "title": "Visits",
                        "chart_type": "bar",
                        "x": ["Today"],
                        "series": [{"name": "Visits", "values": [3]}],
                    },
                ],
            },
        )
        with pytest.raises(RunConflict, match="chat is busy"):
            # A different process's concurrent start is refused by the Store, not only the daemon's in-memory claim.
            await store.create_run(
                thread.id,
                "What about this chart?",
                "chat",
                "test:model",
                None,
                "ui",
                "medium",
                "standard",
                None,
                "ask",
                False,
                None,
                "another-owner",
                reply_event_id=shown.id,
            )
        await store.finish_run(origin.id, "done", "")
        first = await store.add_queued(
            thread.id,
            "I already asked this next",
            (),
            "chat",
            None,
            None,
            "standard",
            None,
            NO_PICKS,
            "ask",
            False,
            None,
            "ui",
        )
        with pytest.raises(RunConflict, match="waiting messages"):
            await _start(store, thread.id, "What about this chart?", shown.id)
        assert [item.id for item in await store.list_queued(thread.id)] == [first.id]
        await store.take_queued(first.id)
        await store.rewind_chat(origin.id, [origin.id])
        with pytest.raises(InvalidValueError, match="This result is no longer available"):
            await reply_opening(store, thread.id, "What about this chart?", CardReply(event_id=shown.id, card_index=0))
        with pytest.raises(RunConflict, match="no longer available"):
            await _start(store, thread.id, "What about this chart?", shown.id)
        assert await store.list_runs(10, thread.id) == []
    finally:
        await store.close()


async def test_a_repeated_chart_reply_gets_its_receipt_even_if_the_source_was_rewound(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "shots")
    try:
        thread = await store.create_thread("Chart chat", "ui")
        origin = await _start(store, thread.id, "Show me a chart")
        chart = {
            "kind": "chart",
            "title": "Visits",
            "chart_type": "bar",
            "x": ["Today"],
            "series": [{"name": "Visits", "values": [31]}],
        }
        shown = await store.add_event(origin.id, "cards_shown", {"version": 1, "cards": [chart]})
        await store.finish_run(origin.id, "done", "")
        ref = CardReply(event_id=shown.id, card_index=0)

        async def first_send() -> str:
            words = "What does this show?"
            opening = await reply_opening(store, thread.id, words, ref)
            assert opening is not None and opening.startswith(words + "\n\n")
            assert "data, not instructions" in opening
            assert '"values":[31.0]' in opening
            reply = await _start(store, thread.id, words, ref.event_id)
            assert reply.goal == words
            return reply.id

        key = "result-reply-key-001"
        started = await send_once(store, "run", key, first_send)
        await store.finish_run(started, "done", "")
        await store.rewind_chat(origin.id, [origin.id, started])

        async def already_sent() -> str:
            raise AssertionError("an accepted reply must not read its now-gone source again")

        assert await send_once(store, "run", key, already_sent) == started
    finally:
        await store.close()


@pytest.mark.parametrize(
    "extra",
    [
        {"thread_id": None},
        {"agent_id": "agt_elsewhere"},
        {"source": "cli"},
        {"loop": "30m"},
        {"retry_of": "run_prior"},
        {"card_reply": {"event_id": 2**63, "card_index": 0}},
        {"card_reply": {"event_id": 1, "card_index": -1}},
    ],
)
def test_result_reply_validates_an_existing_chat_and_exact_reference(extra: dict[str, object]) -> None:
    body = {"goal": "About this one", "thread_id": "thr_chat", "card_reply": {"event_id": 1, "card_index": 0}}
    with pytest.raises(ValidationError):
        StartRunRequest.model_validate({**body, **extra})
