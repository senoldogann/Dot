"""The daemon's phone: the link to WebDriverAgent and its state (item 1196), its screen, the steps of a batch, the
handover to a run and the frames of the live view (item 2334).

The desk is the one place where the phone is touched. The keeper (:mod:`dotagent.phone.keeper`) asks it to look and to
relaunch the runner; ``phone_status`` asks it for a fresh look; the screen tools ask it for the screen and to run steps,
each only for a run that holds the phone (:mod:`dotagent.phone.handover`). What holds in every mode
(:mod:`dotagent.phone.safety`) is checked here, before anything is read or sent: a secrets app or Dot's own is never
read, and a step that would act in one, in Shortcuts or in Settings is never sent. Each step that acts on the screen
is judged again against the screen as it is right before it runs (``review``), and a step whose element is not the one
the model saw ends the batch: the screen moved on.
"""

import asyncio
from collections.abc import Awaitable, Callable

from dotagent.config import PhoneConfig
from dotagent.core.errors import (
    ApprovalNoted,
    ApprovalParked,
    ApprovalRejected,
    HandedOff,
    PhoneError,
    PhoneLockedError,
    PhoneNotHanded,
    PhoneRuleRefused,
    PolicyDenied,
    ToolInputError,
)
from dotagent.core.logs import get_logger
from dotagent.core.noted import noted_in_batch_text
from dotagent.events import EventBus
from dotagent.phone.devicectl import DeviceControl
from dotagent.phone.handover import PhoneHandover, taken_back
from dotagent.phone.keeper import next_state
from dotagent.phone.safety import app_role, refusal_for_screen, refusal_for_step, screen_role
from dotagent.phone.snapshot import (
    element_for_ref,
    middle_refusal,
    parse_ref,
    parse_source,
    point_target,
    same_element,
    screen_digest,
)
from dotagent.phone.types import (
    ActOutcome,
    PhoneElement,
    PhoneLease,
    PhoneProbe,
    PhoneScreen,
    PhoneState,
    PhoneStep,
    StepReport,
    StepReview,
    TakeRule,
)
from dotagent.phone.wda import WdaClient

log = get_logger(__name__)

type Review = Callable[[StepReview], Awaitable[None]]
type Sleep = Callable[[float], Awaitable[None]]

_ACTING: frozenset[str] = frozenset({"tap", "type", "swipe"})
_TOUCHED: str = (
    "the owner took the iPhone back (it {why} since Dot's last step); ask for it again only if the task still needs it"
)
_LOCKED_AFTER_ALLOW: str = "the iPhone is locked: unlock it, then Dot can go on"


def describe_step(step: PhoneStep) -> str:
    """A step in a few words, for a card and a report; typed text is counted, never shown."""
    if step.action == "tap":
        return f"tap {step.ref}" if step.ref is not None else f"tap at {step.x},{step.y}"
    if step.action == "type":
        where: str = f" into {step.ref}" if step.ref is not None else ""
        return f"type {len(step.text or '')} characters{where}"
    if step.action == "swipe":
        return f"swipe {step.direction}"
    if step.action == "open_app":
        return f"open {step.bundle}"
    return "press home"


def _not_sent(index: int, summary: str, refusal: str) -> StepReport:
    return StepReport(index=index, summary=summary, sent="not_sent", ok=False, error=None, refusal=refusal)


_RELAUNCH_WAIT_S: float = 40.0
_RELAUNCH_POLL_S: float = 0.5
# After a launch that did not bring the server up, the runner is not launched again for this long: a phone out of the
# Mac's reach fails every try (the owner's own watchdog waited 540 s after one).
_RELAUNCH_BACKOFF_S: float = 300.0


class PhoneDesk:
    """The phone as the daemon holds it: ``wda`` reaches WebDriverAgent, ``devices`` the Mac's view of the phone,
    ``clock`` is a monotonic clock in seconds."""

    def __init__(
        self,
        config: PhoneConfig,
        wda: WdaClient,
        devices: DeviceControl,
        clock: Callable[[], float],
        handover: PhoneHandover,
        own_hosts: tuple[str, ...],
        sleep: Sleep,
    ) -> None:
        self._config: PhoneConfig = config
        self._wda: WdaClient = wda
        self._devices: DeviceControl = devices
        self._clock: Callable[[], float] = clock
        self._handover: PhoneHandover = handover
        # The hosts Dot is reached at (``[server] reach``): a page on one of them is Dot's web UI.
        self._own_hosts: tuple[str, ...] = own_hosts
        self._sleep: Sleep = sleep
        self._state: PhoneState | None = None
        # The screen each run last read, whose refs its steps name.
        self._seen: dict[str, PhoneScreen] = {}
        # The runs that were not handed the phone: they are not asked for again (one question per run).
        self._refused: dict[str, str] = {}
        self._lock: asyncio.Lock = asyncio.Lock()
        # How many batches have begun: a frame taken while one ran tells no touch (item 2366).
        self._batches: int = 0
        # When the last launch of the runner failed, by ``clock``; ``None`` after one that worked.
        self._failed_launch_at: float | None = None

    @property
    def config(self) -> PhoneConfig:
        return self._config

    def set_take(self, take: TakeRule) -> None:
        """The owner changed ``[phone] take``: the next hold follows it."""
        self._config = self._config.model_copy(update={"take": take})

    @property
    def handover(self) -> PhoneHandover:
        return self._handover

    def seen(self, run_id: str) -> PhoneScreen | None:
        """The screen ``run_id`` last read, whose refs its steps name."""
        return self._seen.get(run_id)

    @property
    def state(self) -> PhoneState | None:
        """The state as the last look left it; ``None`` before the first."""
        return self._state

    def now(self) -> float:
        return self._clock()

    async def aclose(self) -> None:
        await self._wda.aclose()

    async def check(self) -> PhoneState:
        """Look at the phone and keep what was found as its state; a change of kind is logged, so that how often the
        phone goes out of reach after a lock can be read from the log (item 1197)."""
        probe: PhoneProbe = await self._wda.probe()
        before: PhoneState | None = self._state
        self._state = next_state(before, probe, self._clock())
        if before is None or before.kind != self._state.kind:
            log.info(
                "phone_state_changed",
                kind=self._state.kind,
                was=None if before is None else before.kind,
                notified=self._state.notified,
            )
        return self._state

    def mark_notified(self) -> None:
        if self._state is not None:
            self._state = self._state.model_copy(update={"notified": True})

    async def relaunch(self) -> bool:
        """Start the runner app again when the Mac lists the phone as available; ``True`` once WebDriverAgent answers,
        looked for until :data:`_RELAUNCH_WAIT_S` have passed by the desk's clock (a look at a silent address takes its
        whole timeout, and counts). With no ``udid`` configured nothing is started, and within
        :data:`_RELAUNCH_BACKOFF_S` of a launch that failed none is tried: a listing or a launch that raised, or a
        server that stayed silent, starts that wait."""
        udid: str = self._config.udid
        if not udid:
            return False
        failed_at: float | None = self._failed_launch_at
        if failed_at is not None and self._clock() - failed_at < _RELAUNCH_BACKOFF_S:
            return False
        try:
            available: bool = await self._devices.is_available(udid)
        except PhoneError:
            self._failed_launch_at = self._clock()
            raise
        if not available:
            return False
        log.info("phone_runner_relaunch", udid=udid, bundle=self._config.runner_bundle)
        try:
            await self._devices.launch(udid, self._config.runner_bundle)
        except PhoneError:
            self._failed_launch_at = self._clock()
            raise
        started: float = self._clock()
        while self._clock() - started < _RELAUNCH_WAIT_S:
            if (await self._wda.probe()).url is not None:
                self._failed_launch_at = None
                return True
            await asyncio.sleep(_RELAUNCH_POLL_S)
        log.warning("phone_runner_relaunch_unanswered", udid=udid, waited_s=round(self._clock() - started, 1))
        self._failed_launch_at = self._clock()
        return False

    # The handover.

    async def take(self, run_id: str, thread_id: str, tainted: bool) -> PhoneLease:
        """Make sure ``run_id`` holds the phone, by ``[phone] take``: a hold it has is checked for the owner's touch
        (another app in front than the one Dot left, or the phone locked), which ends it; a run without one is handed
        the phone when it is idle on its charger (``idle_*``) or when the owner allows it (``ask``,
        ``idle_then_ask``). Raises :class:`PhoneNotHanded` when it does not hold it, and at once for a run that was
        refused it before. A hold whose time is up, this run's or another's, is ended first (item 2494)."""
        await self._handover.expire()
        held: PhoneLease | None = self._handover.holder(run_id)
        if held is not None:
            await self._check_touch(run_id, held)
            return held
        refused: str | None = self._refused.get(run_id)
        if refused is not None:
            raise PhoneNotHanded(f"{refused} (asked once in this task)", {"run": run_id})
        try:
            return await self._hand_over(run_id, thread_id, tainted)
        except PhoneNotHanded as error:
            if not self._handover.busy_for(run_id):
                self._refused[run_id] = error.message
            raise

    async def _hand_over(self, run_id: str, thread_id: str, tainted: bool) -> PhoneLease:
        rule = self._config.take
        minutes: int = self._config.lease_minutes
        if rule != "ask" and await self.idle():
            return self._handover.give_idle(run_id, minutes)
        if rule == "idle_only":
            raise PhoneNotHanded(self._handover.unpleaded(), {"run": run_id})
        lease: PhoneLease = await self._handover.ask(run_id, thread_id, tainted, minutes, self._config.take_wait_s)
        if await self._wda.locked():
            # Allow came after Face ID, so the phone is unlocked and may stand on its lock screen.
            await self._wda.unlock()
            if await self._wda.locked():
                await self._handover.end(run_id, "locked")
                raise PhoneLockedError(_LOCKED_AFTER_ALLOW, {"run": run_id})
        return lease

    async def idle(self) -> bool:
        """Whether the phone is free by the owner's setting: on its charger, unlocked, and with a screen that stayed
        the same for ``[phone] idle_s`` (two reads, compared here and never shown to a run)."""
        if self._handover.lease is not None or not await self._wda.on_power() or await self._wda.locked():
            return False
        first = screen_digest(await self._read_live())
        await self._sleep(self._config.idle_s)
        if not await self._wda.on_power() or await self._wda.locked():
            return False
        return screen_digest(await self._read_live()) == first

    async def _check_touch(self, run_id: str, lease: PhoneLease) -> None:
        """End the hold when the owner took the phone back since Dot's last call (:func:`taken_back`), or when it left
        its charger under ``idle_*``."""
        locked: bool = await self._wda.locked()
        front: str | None = None if locked else (await self._wda.active_app())[0]
        why = taken_back(lease, front, locked)
        if why is None and lease.given == "idle" and not await self._wda.on_power():
            why = "unplugged"
        if why is not None:
            await self._handover.end(run_id, why)
            self.forget(run_id)
            words: dict[str, str] = {
                "locked": "was locked",
                "touched": "showed another app",
                "unplugged": "left its charger",
            }
            raise PhoneNotHanded(_TOUCHED.format(why=words[why]), {"run": run_id, "why": why})

    def forget(self, run_id: str) -> None:
        """Drop what the desk keeps of ``run_id`` (its screen), once its hold ended."""
        self._seen.pop(run_id, None)

    async def end_run(self, run_id: str) -> None:
        """``run_id`` ended: its hold ends and what the desk kept of it goes."""
        await self._handover.end(run_id, "done")
        self.forget(run_id)
        self._refused.pop(run_id, None)

    def _holding(self, run_id: str) -> None:
        if self._handover.holder(run_id) is None:
            raise PhoneNotHanded(
                "this task does not hold the iPhone (its time ran out, or it was given back)", {"run": run_id}
            )

    # The screen.

    async def _read_live(self) -> PhoneScreen:
        bundle, _ = await self._wda.active_app()
        return parse_source(await self._wda.source(), bundle)

    async def read_screen(self, run_id: str) -> PhoneScreen:
        """The screen as it is now, for a run that holds the phone; it becomes the one the run's next steps' refs name.
        Raises :class:`PhoneRuleRefused` for a screen that is never read."""
        self._holding(run_id)
        bundle, name = await self._wda.active_app()
        # A secrets app or Dot's own is known by the app in front, before a word of its screen is read.
        early: PhoneScreen = PhoneScreen(
            app_name=name, app_bundle=bundle, width=0, height=0, keyboard=None, elements=(), titles=()
        )
        refusal: str | None = refusal_for_screen(early, self._own_hosts)
        if refusal is not None:
            raise PhoneRuleRefused(refusal, {"app": bundle or ""})
        screen: PhoneScreen = parse_source(await self._wda.source(), bundle)
        refusal = refusal_for_screen(screen, self._own_hosts)
        if refusal is not None:
            raise PhoneRuleRefused(refusal, {"app": screen.app_bundle or screen.app_name})
        self._seen[run_id] = screen
        self._handover.left(run_id, screen.app_bundle)
        return screen

    async def screenshot(self, run_id: str) -> tuple[bytes, PhoneScreen]:
        """A picture of the screen and the screen it shows, for a run that holds the phone: the screen is read before
        the picture and the app in front looked at after it, and a picture of a screen never read, or one taken while
        the app changed, is not given."""
        screen: PhoneScreen = await self.read_screen(run_id)
        picture: bytes = await self._wda.screenshot()
        after: str | None = (await self._wda.active_app())[0]
        if after != screen.app_bundle:
            raise PhoneError(
                "the app in front changed while the picture was taken; take it again", {"app": after or ""}
            )
        return picture, screen

    async def frame(self, run_id: str) -> tuple[bytes, str] | None:
        """One frame of the live view for ``run_id`` and the bundle id of the app it shows, or ``None`` when none may
        go: the run does not hold the phone, the app before or after the picture is not the one Dot left (which ends
        the hold: the owner took the phone), or what the screen shows is never read or never driven (item 2346): a
        secrets app or pane, Dot Next, Dot's web UI in a browser, Notification Center listing Dot Next's notices. The
        screen is read before the picture, so that the picture is of what was judged.

        A batch moves the app in front itself and notes the app it left only once it is over: a frame whose app was
        read while a batch ran, or began or ended, tells no touch (item 2366), and the next one does."""
        if self._handover.holder(run_id) is None:
            return None
        batches: int = self._batches
        quiet: bool = not self._lock.locked()
        before, name = await self._wda.active_app()
        lease: PhoneLease | None = self._handover.holder(run_id)
        if lease is None:
            return None
        between_batches: bool = quiet and not self._lock.locked() and batches == self._batches
        if between_batches and lease.left_app is not None and before != lease.left_app:
            await self._handover.end(run_id, "touched")
            self.forget(run_id)
            return None
        if app_role(before, name) in ("secrets", "dot"):
            return None
        shown: PhoneScreen = parse_source(await self._wda.source(), before)
        if screen_role(shown, self._own_hosts) in ("secrets", "dot"):
            return None
        picture: bytes = await self._wda.screenshot()
        after, _ = await self._wda.active_app()
        return (picture, before or "") if after == before else None

    # The steps.

    def _expected(self, run_id: str, ref: str) -> tuple[PhoneScreen, PhoneElement]:
        """The screen ``run_id`` last read and the element ``ref`` names on it."""
        seen: PhoneScreen | None = self._seen.get(run_id)
        if seen is None:
            raise ToolInputError("take a phone_snapshot first: its refs are what steps name", {"ref": ref})
        return seen, element_for_ref(seen, parse_ref(ref))

    async def _review(
        self, run_id: str, index: int, step: PhoneStep, review: Review
    ) -> tuple[PhoneScreen | None, PhoneElement | None]:
        """Read the live screen for the step, refuse it when a rule of every mode says so, else find what it lands on
        and hand it to ``review``. ``home`` reads nothing."""
        if step.action == "home":
            return None, None
        if step.action == "open_app":
            refused: str | None = refusal_for_step(step, None, None, self._own_hosts)
            if refused is not None:
                raise PhoneRuleRefused(refused, {"bundle": step.bundle or ""})
            return None, None
        live: PhoneScreen = await self._read_live()
        target: PhoneElement | None
        if step.ref is not None:
            seen, expected = self._expected(run_id, step.ref)
            target = element_for_ref(live, parse_ref(step.ref))
            if not same_element(seen, expected, live, target):
                raise PhoneError(
                    "the screen changed since the snapshot: the element the ref named is not there; take a new "
                    "phone_snapshot",
                    {"ref": step.ref},
                )
            # A tap or a typing step taps the element's middle: what is judged is where it lands (item 2368).
            off: str | None = middle_refusal(live, target) if step.action in ("tap", "type") else None
            if off is not None:
                raise PhoneError(off, {"ref": step.ref})
        elif step.action == "tap" and step.x is not None and step.y is not None:
            target = point_target(live, step.x, step.y)
        else:
            target = next((element for element in live.elements if element.focused), None)
        refusal: str | None = refusal_for_step(step, live, target, self._own_hosts)
        if refusal is not None:
            raise PhoneRuleRefused(refusal, {"app": live.app_bundle or live.app_name})
        await review(
            StepReview(
                index=index,
                step=step,
                target=target,
                role=screen_role(live, self._own_hosts),
                secure_field_shown=any(element.secure for element in live.elements),
            )
        )
        return live, target

    async def _perform(self, step: PhoneStep, live: PhoneScreen | None, target: PhoneElement | None) -> None:
        settle_s: float = self._config.settle_ms / 1000
        if step.action == "home":
            await self._wda.press_home()
        elif step.action == "open_app" and step.bundle is not None:
            await self._wda.activate(step.bundle)
        elif live is not None and step.action == "swipe" and step.direction is not None:
            await self._wda.swipe(step.direction, live.width, live.height)
        elif step.action == "tap":
            x, y = target.center if step.ref is not None and target is not None else (step.x or 0, step.y or 0)
            await self._wda.tap(x, y)
        elif step.action == "type" and step.text is not None:
            if target is not None and step.ref is not None:
                await self._wda.tap(*target.center)
                await self._sleep(settle_s)
            await self._wda.type_text(step.text)
        await self._sleep(settle_s)

    async def act(self, run_id: str, steps: list[PhoneStep], review: Review) -> ActOutcome:
        """Run ``steps`` for ``run_id`` in order, each checked for the run's hold, the rules of every mode and
        ``review`` against the live screen right before it runs. The batch stops at the first step that is not let
        through (a refusal, a yes with a note, a step kept for the owner, the owner doing it themselves, a hold that
        ended), whose element is gone, or that fails; each step says whether it reached the phone, so a run never
        sends again a step that went out. The screen after the batch is read and kept whatever stopped it, unless it
        is one never read."""
        reports: list[StepReport] = []
        async with self._lock:
            self._batches += 1
            for index, step in enumerate(steps, start=1):
                report: StepReport = await self._one_step(run_id, index, step, review)
                reports.append(report)
                if not report.ok:
                    break
            screen: PhoneScreen | None = None
            screen_error: str | None = None
            try:
                screen = await self.read_screen(run_id)
            except PhoneError as error:
                screen_error = str(error)
        return ActOutcome(steps=len(steps), reports=tuple(reports), screen=screen, screen_error=screen_error)

    async def _one_step(self, run_id: str, index: int, step: PhoneStep, review: Review) -> StepReport:
        """One step of a batch, checked and done, as its report: the hold, the rules and the gate's refusals and an
        element gone from the live screen stop it before it is sent; an error of the phone while it is sent leaves it
        maybe sent."""
        summary: str = describe_step(step)
        try:
            self._holding(run_id)
            live, target = await self._review(run_id, index, step, review)
        except (PhoneNotHanded, PhoneRuleRefused) as refused:
            return _not_sent(index, summary, f"Not allowed: {refused.message}. Do not retry this step.")
        except ApprovalNoted as noted:
            return _not_sent(index, summary, f"Not done yet: {noted_in_batch_text(noted.note)}.")
        except ApprovalParked as parked:
            return _not_sent(index, summary, parked.message)
        except (PolicyDenied, ApprovalRejected) as refused:
            return _not_sent(
                index,
                summary,
                f"Not allowed: {refused.message}. Do not retry this step or look for a way around it.",
            )
        except HandedOff as handed:
            return _not_sent(
                index,
                summary,
                f"the owner did this step themselves ({handed.message}); look at the screen before going on",
            )
        except (PhoneError, ToolInputError) as gone:
            log.warning("phone_step_not_sent", step=index, action=step.action, error=str(gone))
            return StepReport(index=index, summary=summary, sent="not_sent", ok=False, error=str(gone), refusal=None)
        if step.action in _ACTING and live is None:
            raise PhoneError("a step that acts on the screen was not reviewed", {"step": index})
        try:
            await self._perform(step, live, target)
        except PhoneError as error:
            log.warning("phone_step_failed", step=index, action=step.action, error=str(error))
            return StepReport(index=index, summary=summary, sent="maybe_sent", ok=False, error=str(error), refusal=None)
        return StepReport(index=index, summary=summary, sent="sent", ok=True, error=None, refusal=None)


# How often the give-back loop looks whether the daemon stops while no run ends.
_END_WAIT_S: float = 1.0


async def give_back_when_runs_end(desk: PhoneDesk, bus: EventBus, stopping: asyncio.Event) -> None:
    """Give the phone back as soon as the run that holds it ends, however it ends (item 2334), and forget what the
    desk kept of every run that ends; until the daemon stops."""
    async with bus.subscribe_kinds(frozenset({"run_finished"})) as subscription:
        while not stopping.is_set():
            try:
                event = await asyncio.wait_for(subscription.queue.get(), _END_WAIT_S)
            except TimeoutError:
                continue
            await desk.end_run(event.run_id)
