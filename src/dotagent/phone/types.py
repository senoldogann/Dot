"""Typed values of the phone subsystem: what a look at the phone found and the state of the link to it (item 1196),
what its screen holds, a step on it and what a batch of steps did, and the handover of the phone to a run (item
2334)."""

from typing import Literal, Self

from pydantic import model_validator

from dotagent.core.types import FrozenModel

# ``unclear``: an address answers, but not whether the phone is locked (a refusal, or an answer of another shape).
type PhoneStateKind = Literal["up", "locked", "unclear", "unreachable"]
# What kind of app is in front, which decides what a tap or a line break in it means (:mod:`dotagent.phone.safety`).
type PhoneAppRole = Literal[
    "messaging", "calling", "money", "editor", "system_settings", "automation", "secrets", "dot", "other"
]
type PhoneAction = Literal["tap", "type", "swipe", "home", "open_app"]
type SwipeDirection = Literal["up", "down", "left", "right"]
type StepSent = Literal["sent", "not_sent", "maybe_sent"]

REF_PREFIX: str = "p"
# The kind every key of the on-screen keyboard is given, a letter or a button such as Return.
KEY_KIND: str = "Key"


class PhoneProbe(FrozenModel):
    """What one look at the phone found: the address that answered (``None`` when none did) and whether it is locked
    (``None`` when that could not be had: no address answered, or the one that did would not say)."""

    url: str | None
    locked: bool | None

    @property
    def kind(self) -> PhoneStateKind:
        if self.url is None:
            return "unreachable"
        if self.locked is None:
            return "unclear"
        return "locked" if self.locked else "up"


class PhoneState(FrozenModel):
    """The link to the phone as the last look left it: its kind, since when (a monotonic time of the daemon), the
    address that answered, and whether the owner was told of this state already."""

    kind: PhoneStateKind
    since: float
    url: str | None
    notified: bool
    checked_at: float


class PhoneElement(FrozenModel):
    """A visible element of the phone's screen. ``kind`` is the XCUIElementType without its prefix ("Button"); a
    secure field has no ``value``, whatever it holds."""

    ref: int
    kind: str
    label: str
    name: str
    value: str | None
    x: int
    y: int
    width: int
    height: int
    enabled: bool
    focused: bool
    secure: bool

    @property
    def center(self) -> tuple[int, int]:
        return self.x + self.width // 2, self.y + self.height // 2

    @property
    def text(self) -> str:
        """What the element is called, for the words of the safety rules: its label and its accessibility name."""
        return " ".join(dict.fromkeys(part for part in (self.label, self.name) if part))


class PhoneKeyboard(FrozenModel):
    """The on-screen keyboard: its area and its keys (kind ``Key``, their labels such as "a", "Return", "send"). It is
    not shown to the model, whose steps type text; it is kept so that a tap on it is judged as the key it presses."""

    x: int
    y: int
    width: int
    height: int
    keys: tuple[PhoneElement, ...]

    def holds(self, x: int, y: int) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height


class PhoneScreen(FrozenModel):
    """One reading of the screen: the application in front (its name, its bundle id) and its elements, in the order of
    the screen, the keyboard when one is open, and the titles the screen shows (navigation bars, alerts), which the
    rules read to know Settings' Passwords pane and Dot's web UI in a browser."""

    app_name: str
    app_bundle: str | None
    width: int
    height: int
    keyboard: PhoneKeyboard | None
    elements: tuple[PhoneElement, ...]
    titles: tuple[str, ...]


class PhoneStep(FrozenModel):
    """One step of ``phone_act``: ``tap`` takes a ``ref`` of the latest snapshot or an ``x`` and ``y``; ``type`` takes
    the ``text`` (and the ``ref`` of the field to tap first); ``swipe`` a ``direction``; ``open_app`` a ``bundle``."""

    action: PhoneAction
    ref: str | None = None
    x: int | None = None
    y: int | None = None
    text: str | None = None
    direction: SwipeDirection | None = None
    bundle: str | None = None

    @model_validator(mode="after")
    def _has_what_it_needs(self) -> Self:
        needs: dict[str, tuple[bool, str]] = {
            "tap": (self.ref is not None or (self.x is not None and self.y is not None), "a ref, or x and y"),
            "type": (bool(self.text), "text"),
            "swipe": (self.direction is not None, "a direction"),
            "home": (True, ""),
            "open_app": (bool(self.bundle), "a bundle"),
        }
        present, what = needs[self.action]
        if not present:
            raise ValueError(f"a {self.action} step needs {what}")
        return self


class StepReport(FrozenModel):
    """What one step of ``phone_act`` did: its words; whether it reached the phone (``maybe_sent`` for a step whose
    request failed on the way, which may have landed); ``ok`` when it was sent and nothing went wrong; ``error``, what
    went wrong in the phone's or the screen's words (shown fenced); and ``refusal``, the gate's, the rules' or the
    owner's words when the step was not let through (shown as Dot's own)."""

    index: int
    summary: str
    sent: StepSent
    ok: bool
    error: str | None
    refusal: str | None


class StepReview(FrozenModel):
    """What a step meets as it is about to run, read from the live screen: the element it lands on (``None`` when it
    lands on none or on a place no element holds), the role of the app in front and whether a secure field shows."""

    index: int
    step: PhoneStep
    target: PhoneElement | None
    role: PhoneAppRole
    secure_field_shown: bool


class ActOutcome(FrozenModel):
    """The result of a batch of ``steps`` steps: a report for each step that ran or was stopped (the ones after that
    were not run), and the screen after it (``None`` with the reason in ``screen_error`` when it could not be read or
    may not be shown)."""

    steps: int
    reports: tuple[StepReport, ...]
    screen: PhoneScreen | None
    screen_error: str | None


# How a run comes to hold the phone (``[phone] take``): asked by a notification; taken unasked while the phone charges
# and its screen has not changed, else asked; or only while it charges and is idle, never asked.
type TakeRule = Literal["ask", "idle_then_ask", "idle_only"]
# Why a run stopped holding the phone.
type LeaseEnd = Literal["done", "expired", "touched", "locked", "taken_back", "unplugged"]


class PhoneLease(FrozenModel):
    """A run's hold of the phone: which run, until when (the desk's clock), how it was given (``asked``: the owner's
    Allow; ``idle``: the phone charged and was idle), the app Dot left in front after its last step (``None`` before
    the first), against which the next call tells whether the owner took the phone back, and the phone that allowed
    it."""

    run_id: str
    until: float
    given: Literal["asked", "idle"]
    left_app: str | None
    # The paired phone whose key answered Allow, whose writes the guard refuses while the hold lasts (item 2338);
    # ``None`` under ``idle_*``, when no phone answered: then every paired phone's.
    phone_id: str | None


class TakeAsk(FrozenModel):
    """A question to the owner, waiting: may the run ``run_id`` of the chat ``thread_id`` use the phone for
    ``minutes``; ``tainted`` says whether the run read outside content, which the owner is shown. ``id`` is what the
    owner's answer names."""

    id: str
    run_id: str
    thread_id: str
    tainted: bool
    minutes: int
    asked_at: float
