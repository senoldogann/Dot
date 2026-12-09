"""Replies resolve an exact card from the visible history of their own chat."""

from pathlib import Path

from dotagent.server.result_card_reply import chart_for_reply
from dotagent.store.db import Store
from dotagent.store.models import CardReply


async def test_chart_reply_uses_the_original_index_and_its_own_chat(tmp_path: Path) -> None:
    store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "screenshots")
    try:
        thread = await store.create_thread("Chart", "ui")
        other = await store.create_thread("Other", "ui")
        run = await store.create_run(
            thread.id, "Draw", "chat", "ollama:m", None, "ui", "medium", "standard", None, "ask", False, None, None
        )
        chart = {
            "kind": "chart",
            "title": "Same title",
            "chart_type": "bar",
            "x": ["Today"],
            "series": [{"name": "Count", "values": [2]}],
        }
        later = {**chart, "series": [{"name": "Count", "values": [9]}]}
        cards = {"version": 1, "cards": [chart, {"kind": "unknown"}, later]}
        event = await store.add_event(run.id, "cards_shown", cards)
        unrelated = await store.add_event(run.id, "status", cards)
        unsupported = await store.add_event(run.id, "cards_shown", {**cards, "version": True})

        ref = CardReply(event_id=event.id, card_index=2)
        chosen = await chart_for_reply(store, thread.id, ref)
        assert chosen is not None
        assert chosen.series[0].values == (9,)
        assert await chart_for_reply(store, other.id, ref) is None
        for event_id, index in [(event.id, 1), (event.id, 3), (unrelated.id, 0), (unsupported.id, 0)]:
            assert await chart_for_reply(store, thread.id, CardReply(event_id=event_id, card_index=index)) is None

        await store.finish_run(run.id, "done", "Done.")
        await store.rewind_chat(run.id, [run.id])
        assert await chart_for_reply(store, thread.id, ref) is None
    finally:
        await store.close()
