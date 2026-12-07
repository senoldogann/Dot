"""Activity includes the cards left for the owner and drops questions on answer."""

from pathlib import Path

import pytest
from phone_stand_ins import MAC, own_home_of, served

from dotagent.core.types import JsonObject

pytestmark = pytest.mark.asyncio


@pytest.fixture
def own_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return own_home_of(tmp_path, monkeypatch)


async def test_activity_waiting_lists_left_cards_and_drops_answered_questions(
    own_home: Path,
) -> None:
    async with served(own_home) as (client, _, runtime):
        store = runtime.store
        thread = await store.create_thread("Plan the launch", "chat")
        run = await store.create_run(
            thread.id, "Plan", "task", "m:m", None, "chat", "medium", "standard", None, "ask", False, None, None
        )
        options: list[JsonObject] = [
            {"label": "Friday", "description": "Ship it", "recommended": True},
            {"label": "Monday", "description": None, "recommended": False},
        ]
        question = await store.create_left_approval(
            run.id, "ask_user", "Which day?", "question", {"question": "Which day?", "options": options}
        )
        handoff = await store.create_kept_approval(
            run.id, "browser_act", "Pay the invoice — only you", "handoff", {}, "digest", 9e9, thread.id, None
        )
        secret = await store.create_left_approval(
            run.id, "ask_secret", "Stripe key", "secret", {"name": "STRIPE", "label": "Stripe key", "why": "to bill"}
        )
        # A step kept for the owner whose time is over has lapsed: it is not listed.
        lapsed = await store.create_kept_approval(
            run.id, "browser_act", "Old", "handoff", {}, "old", 1.0, thread.id, None
        )

        # The Activity lists the same asks as it did: a question left, a step kept for the owner, and the lapsed one.
        activity: dict[str, list[dict[str, object]]] = (await client.get("/activity", headers=MAC)).json()
        waiting: dict[object, object] = {row["id"]: row["kind"] for row in activity["waiting"]}
        assert waiting == {
            question.id: "question",
            handoff.id: "approval",
            secret.id: "question",
            lapsed.id: "approval",
        }

        # An answer takes the question out of Activity too.
        await store.decide_approval(question.id, "approved", "ui", "Friday")
        after: dict[str, list[dict[str, object]]] = (await client.get("/activity", headers=MAC)).json()
        assert {row["id"] for row in after["waiting"]} == {handoff.id, secret.id, lapsed.id}
