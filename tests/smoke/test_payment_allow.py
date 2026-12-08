"""The owner lets Dot make one payment click (item 2965): the gate on a real store and bus. The hand-off card of a lone
click of a payment offers the choice; the owner's yes needs their proof (Face ID or a passkey), lets exactly that step
through once, and the next payment is handed off again; no other step, source or answer allows one."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

import pytest
import pytest_asyncio
from payment_proofs import OwnersFace

from dotagent.agent.approvals import ApprovalBroker
from dotagent.agent.attachments import UserInput
from dotagent.agent.authorization import Authorization
from dotagent.agent.gate import RunGate, SiteLocks
from dotagent.agent.owner_words import typed
from dotagent.agent.parking import kept_digest
from dotagent.agent.review import ReviewRequest, ReviewVerdict
from dotagent.config import PaceConfig, SpendCap
from dotagent.core.errors import PaymentNotProven, RunConflict
from dotagent.events import EventBus
from dotagent.policy.types import ActionInfo, Amount
from dotagent.store.db import Store
from dotagent.store.models import ApprovalRecord, RunRecord, ThreadRecord

pytestmark = pytest.mark.asyncio

WAIT_S: float = 10.0
NO_PACE: PaceConfig = PaceConfig(
    public_per_hour=0, public_per_day=0, social_per_hour=0, social_per_day=0, public_spacing_s=0.0
)
BUY: ActionInfo = ActionInfo(
    tool="browser_act",
    kind="browser_click",
    risk="high",
    summary="click e9 'Buy credits' (amount 19.90 EUR)",
    target="https://billing.example.com/credits",
    flags=("financial",),
    amount=Amount(value=19.9, currency="EUR"),
    lone_click=True,
)


@dataclass(frozen=True)
class Room:
    store: Store
    gate: RunGate
    broker: ApprovalBroker
    face: OwnersFace


async def _nobody(request: ReviewRequest) -> ReviewVerdict:
    raise AssertionError(f"the review model must not be asked: {request.action.summary}")


@pytest_asyncio.fixture
async def room(tmp_path: Path) -> AsyncIterator[Room]:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        bus: EventBus = EventBus(store)
        thread: ThreadRecord = await store.create_thread("Buy credits", "ui")
        run: RunRecord = await store.create_run(
            thread.id, "Buy credits", "task", "ollama:none", None, "ui", "medium", "standard", None, "yolo", False,
            None, None,
        )  # fmt: skip
        broker: ApprovalBroker = ApprovalBroker(store, bus, WAIT_S)
        face: OwnersFace = OwnersFace(tmp_path)
        face.wire(broker)
        gate: RunGate = RunGate(
            store, bus, broker, run.id, "task", "aggressive", NO_PACE, {}, "yolo", _nobody,
            (typed("Buy credits"),), SiteLocks(), taint_check=False, owners_chat=True,
        )  # fmt: skip
        yield Room(store, gate, broker, face)
    finally:
        await store.close()


async def _pending(store: Store, after: int = 0) -> ApprovalRecord:
    async with asyncio.timeout(WAIT_S):
        while True:
            waiting: list[ApprovalRecord] = await store.list_approvals("pending", 10)
            if len(waiting) > after:
                return waiting[0]
            await asyncio.sleep(0.02)


async def _allow(room: Room, step: ActionInfo = BUY) -> Authorization:
    asked: asyncio.Task[Authorization] = asyncio.create_task(room.gate.authorize_recorded(step))
    card: ApprovalRecord = await _pending(room.store)
    assert card.severity == "handoff" and card.args["allowable"] is True
    assert card.args["pays"] == {"host": "billing.example.com", "button": step.summary, "amount": "19.90 EUR"}
    await room.broker.resolve(card.id, True, "ui", "", room.face.proof(card.id), True)
    async with asyncio.timeout(WAIT_S):
        return await asked


async def test_the_owners_proven_yes_lets_the_one_click_through_and_the_next_payment_asks_again(room: Room) -> None:
    done: Authorization = await _allow(room)
    assert done.allowance is not None and done.allowance.url == BUY.target and done.allowance.amount == BUY.amount
    assert done.decision.answered_by == "user"
    second: asyncio.Task[Authorization] = asyncio.create_task(room.gate.authorize_recorded(BUY))
    card: ApprovalRecord = await _pending(room.store)
    assert card.severity == "handoff"
    await room.broker.resolve(card.id, False, "ui", "", None)
    with pytest.raises(Exception):  # noqa: B017
        await second


async def test_the_allowance_belongs_to_the_run_that_was_asked(room: Room) -> None:
    done: Authorization = await _allow(room)
    assert done.allowance is not None and done.allowance.run_id == room.gate._run_id
    assert done.allowance.digest == kept_digest(BUY)
    # The broker holds it for the one click, which takes it once.
    assert room.broker.take_allowance(done.allowance.id) == done.allowance
    assert room.broker.take_allowance(done.allowance.id) is None


async def test_a_yes_without_the_owners_proof_allows_nothing_and_the_card_stays_open(room: Room) -> None:
    asked: asyncio.Task[Authorization] = asyncio.create_task(room.gate.authorize_recorded(BUY))
    card: ApprovalRecord = await _pending(room.store)
    with pytest.raises(PaymentNotProven):
        await room.broker.resolve(card.id, True, "ui", "", None, True)
    other: ApprovalRecord = card.model_copy(update={"id": "someone-elses-card"})
    with pytest.raises(PaymentNotProven):
        await room.broker.resolve(card.id, True, "ui", "", room.face.proof(other.id), True)
    assert (await room.store.get_approval(card.id)).status == "pending"
    await room.broker.resolve(card.id, False, "ui", "", None)
    with pytest.raises(Exception):  # noqa: B017
        await asked


async def test_a_note_or_a_step_that_is_not_a_lone_click_cannot_be_allowed(room: Room) -> None:
    batch: ActionInfo = BUY.model_copy(update={"lone_click": False})
    asked: asyncio.Task[Authorization] = asyncio.create_task(room.gate.authorize_recorded(batch))
    card: ApprovalRecord = await _pending(room.store)
    assert "allowable" not in card.args
    with pytest.raises(RunConflict):
        await room.broker.resolve(card.id, True, "ui", "", room.face.proof(card.id), True)
    await room.broker.resolve(card.id, False, "ui", "", None)
    with pytest.raises(Exception):  # noqa: B017
        await asked
    # The owner wrote since, so the step they refused is asked again.
    room.gate.add_instruction("try again")
    noted: asyncio.Task[Authorization] = asyncio.create_task(room.gate.authorize_recorded(BUY))
    card = await _pending(room.store)
    with pytest.raises(RunConflict):
        await room.broker.resolve(card.id, True, "ui", "and send mail", room.face.proof(card.id), True)
    await room.broker.resolve(card.id, False, "ui", "", None)
    with pytest.raises(Exception):  # noqa: B017
        await noted


def _message(text: str, **changes: object) -> UserInput:
    fields: dict[str, object] = {
        "text": text, "files": (), "question_id": None, "vouches": True, "said": text, "source": "ui",
    }  # fmt: skip
    return UserInput(**{**fields, **changes})  # type: ignore[arg-type]


async def _hand_off_then_refuse(room: Room) -> None:
    asked: asyncio.Task[Authorization] = asyncio.create_task(room.gate.authorize_recorded(BUY))
    card: ApprovalRecord = await _pending(room.store)
    await room.broker.resolve(card.id, False, "ui", "", None)
    with pytest.raises(Exception):  # noqa: B017
        await asked


@pytest.mark.parametrize(
    "changes",
    [
        {"source": "telegram"},
        {"source": "voice"},
        {"source": "cli"},
        {"of_dot": True, "vouches": False},
        {"of_peer": True},
        {"taints": True},
        {"question_id": "some-card"},
        {"answers_question": True},
    ],
)
async def test_a_yes_that_does_not_come_from_the_owners_own_message_changes_nothing(
    room: Room, changes: dict[str, object]
) -> None:
    await _hand_off_then_refuse(room)
    room.gate.take(_message("Allow the payment", **changes))
    retry: asyncio.Task[Authorization] = asyncio.create_task(room.gate.authorize_recorded(BUY))
    card: ApprovalRecord = await _pending(room.store)
    assert card.severity == "handoff"
    await room.broker.resolve(card.id, False, "ui", "", None)
    with pytest.raises(Exception):  # noqa: B017
        await retry


async def test_the_owners_typed_yes_makes_the_retry_the_question_whose_yes_needs_their_proof_once(room: Room) -> None:
    await _hand_off_then_refuse(room)
    room.gate.take(_message("Allow the payment"))
    retry: asyncio.Task[Authorization] = asyncio.create_task(room.gate.authorize_recorded(BUY))
    card: ApprovalRecord = await _pending(room.store)
    # A question, not a hand-off: its yes is a payment's yes, which a word or a click alone never gives.
    assert card.severity != "handoff"
    with pytest.raises(PaymentNotProven):
        await room.broker.resolve(card.id, True, "ui", "", None)
    await room.broker.resolve(card.id, True, "ui", "", room.face.proof(card.id))
    async with asyncio.timeout(WAIT_S):
        allowed: Authorization = await retry
    # The proven yes is bound as the card's choice is (the pre-push review of item 2965): the click-time check of the
    # run, the step, the page, the amount and the two minutes runs on it, and the broker gives it out once.
    assert allowed.allowance is not None
    assert (allowed.allowance.run_id, allowed.allowance.digest) == (room.gate._run_id, kept_digest(BUY))
    assert (allowed.allowance.url, allowed.allowance.amount) == (BUY.target, BUY.amount)
    assert room.broker.take_allowance(allowed.allowance.id) == allowed.allowance
    # Once: the next try of the same step is handed off again.
    again: asyncio.Task[Authorization] = asyncio.create_task(room.gate.authorize_recorded(BUY))
    card = await _pending(room.store)
    assert card.severity == "handoff"
    await room.broker.resolve(card.id, False, "ui", "", None)
    with pytest.raises(Exception):  # noqa: B017
        await again


async def test_a_yes_within_pre_approved_caps_is_bound_too_and_a_step_dot_cannot_check_stays_handed_off(
    room: Room,
) -> None:
    """Every yes that lets a payment through binds it (item 2965): the caps' question as the card's choice. A payment
    within the caps that is no lone click of a named button is handed off: Dot cannot check it at the click."""
    capped: RunGate = RunGate(
        room.store, room.gate._bus, room.broker, room.gate._run_id, "task", "aggressive", NO_PACE,
        {"billing.example.com": SpendCap(per_purchase=50.0, per_day=100.0)}, "ask", _nobody,
        (typed("Buy credits"),), SiteLocks(), taint_check=False, owners_chat=True,
    )  # fmt: skip
    asked: asyncio.Task[Authorization] = asyncio.create_task(capped.authorize_recorded(BUY))
    card: ApprovalRecord = await _pending(room.store)
    assert card.severity != "handoff" and "within its pre-approved caps" in card.summary
    await room.broker.resolve(card.id, True, "ui", "", room.face.proof(card.id))
    async with asyncio.timeout(WAIT_S):
        done: Authorization = await asked
    assert done.allowance is not None and done.allowance.digest == kept_digest(BUY)
    batch: asyncio.Task[Authorization] = asyncio.create_task(
        capped.authorize_recorded(BUY.model_copy(update={"lone_click": False}))
    )
    card = await _pending(room.store)
    assert card.severity == "handoff"
    await room.broker.resolve(card.id, False, "ui", "", None)
    with pytest.raises(Exception):  # noqa: B017
        await batch
