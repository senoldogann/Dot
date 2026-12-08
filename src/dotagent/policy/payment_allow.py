"""The owner's yes to one payment click Dot makes itself (item 2965): the choice "Allow Dot to do this payment" of a
hand-off card, and the owner's typed yes that turns a hand-off into the question whose answer is proven.

Every payment Dot makes goes under one :class:`PaymentAllowance`, whatever yes let it through (the card's choice, the
proven question a typed yes or the pre-approved caps of :mod:`dotagent.policy.spend` raise): the gate makes it from
the owner's yes, the broker holds it, and the browser tool takes it, once, right before the click and refuses the
click unless the step, the page and the amount are still the ones the yes was given to (:func:`refusal`).

A payment is handed to the owner (:func:`dotagent.policy.engine.hard_stop`); the card of the hand-off may offer to let
Dot make that one click. The yes carries the owner's own proof (Face ID or a passkey, item 2339), as every yes to a
payment does, and lets exactly one step through: the lone click of a button, on the page it was asked on, at the amount
it was asked at, within :data:`ALLOW_TTL_S`. Never a batch, a click at a pixel, a key, a step that types (a card number
is a ``financial`` field too) or a step whose amount the page does not say. Pure functions and the allowance's value.

The owner's typed yes (:func:`is_payment_yes`) is no proof: the source of a message is declared by the client, so a task
holding the installation's token could write it. It only makes the next try of a step already handed off a question,
whose yes still needs the proof (item 2965's red team)."""

import re
import unicodedata
from collections.abc import Sequence
from urllib.parse import SplitResult, urlsplit

from dotagent.core.types import FrozenModel, JsonObject
from dotagent.policy.spend import render_amount
from dotagent.policy.types import ActionInfo, Amount

# How long the owner's yes to a payment click holds, from the yes: the click comes at once unless the run is held (a
# takeover), and a page that changed since is refused anyway.
ALLOW_TTL_S: float = 120.0
# How long a typed yes holds for the step it follows.
TYPED_YES_TTL_S: float = 600.0
_BUTTON_CHARS: int = 80
# The whole of a typed message that counts as the owner's yes to a payment, after :func:`_plain`: its words name the
# payment, since "allow" or "do it" alone answer other cards too. No model reads a message for a yes.
_YES_PHRASES: frozenset[str] = frozenset(
    {
        "allow the payment",
        "allow payment",
        "i allow the payment",
        "you may pay",
        "pay it",
        "do the payment",
        "odemeye izin veriyorum",
        "odemeyi yap",
        "odemeye izin var",
        "izin veriyorum odemeyi yap",
    }
)


class PaymentAllowance(FrozenModel):
    """What one yes lets through: its id (it is taken once by that id), the run, the step's fingerprint (its tool, its
    button's ref and name, its page, its amount: :func:`dotagent.agent.parking.kept_digest`), the page's address (the
    click happens there alone), the amount asked at and when the yes lapses (Unix seconds)."""

    id: str
    run_id: str
    digest: str
    url: str
    amount: Amount
    expires_at: float


def card_host(target: str) -> str | None:
    """The site of the card's address as it is written in ASCII (a look-alike name shows as its ``xn--`` form), or
    ``None`` for an address that is no web page."""
    parts: SplitResult = urlsplit(target)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    try:
        return parts.hostname.encode("idna").decode("ascii")
    except UnicodeError:
        return None


def bindable(info: ActionInfo, digest: str | None) -> bool:
    """Whether a payment step can be checked right before it acts, so that Dot may make it on the owner's yes: the
    lone click of a ref of a web page, with an amount the page says and a fingerprint (a card that shows less than the
    whole step has none). A batch, a click at a pixel, a key, typing and a payment of another tool are never made by
    Dot: they stay the owner's to do."""
    return (
        info.lone_click
        and info.kind == "browser_click"
        and "financial" in info.flags
        and info.amount is not None
        and digest is not None
        and card_host(info.target) is not None
    )


def allowable(info: ActionInfo, digest: str | None) -> bool:
    """Whether the hand-off of ``info`` may offer the choice: a step Dot can check at the click (:func:`bindable`) whose
    only flag is the payment."""
    return bindable(info, digest) and info.flags == ("financial",)


def _clean(text: str, limit: int) -> str:
    """``text`` on one line with control, format (bidi) and separator characters out, cut to ``limit``."""
    kept: str = "".join(c if unicodedata.category(c)[0] not in "CZ" else " " for c in text)
    return " ".join(kept.split())[:limit]


def shown_payment(info: ActionInfo) -> JsonObject | None:
    """What the card says is paid, from the step alone (never a text of the page beyond the button's label): the site,
    the button and the amount; ``None`` when no amount was read."""
    if info.amount is None:
        return None
    return {
        "host": card_host(info.target),
        "button": _clean(info.summary, _BUTTON_CHARS),
        "amount": render_amount(info.amount),
    }


def grant(info: ActionInfo, digest: str, allowance_id: str, run_id: str, now: float) -> PaymentAllowance | None:
    """The allowance the owner's yes to the payment step ``info`` makes, or ``None`` when the step is none Dot can
    check at the click (:func:`bindable`)."""
    if not bindable(info, digest) or info.amount is None:
        return None
    return PaymentAllowance(
        id=allowance_id, run_id=run_id, digest=digest, url=info.target, amount=info.amount, expires_at=now + ALLOW_TTL_S
    )


def same_page(asked: str, now: str) -> bool:
    """Whether the page is the one the card was asked on: the same scheme, host, port and path (the fragment and a
    query that a page rewrites may differ; the payment's own address does not)."""
    a: SplitResult = urlsplit(asked)
    b: SplitResult = urlsplit(now)
    return (a.scheme, a.netloc.lower(), a.path) == (b.scheme, b.netloc.lower(), b.path)


def refusal(
    allowance: PaymentAllowance, run_id: str, digest: str | None, url: str, amounts: Sequence[Amount], now: float
) -> str | None:
    """Why the click does not happen under ``allowance`` (read right before it), or ``None`` when it does: the run or
    the step (its fingerprint: tool, button, page, amount) is another, the yes lapsed, the page is another, or the
    amounts read now (the button's and the page's total) are not the one asked at: none says it, or one as large or
    larger is another number or another currency (a smaller one is a coupon's)."""
    if run_id != allowance.run_id or digest != allowance.digest:
        return "the owner's yes to a payment covers the one step it was given to, in its run, and nothing else"
    if now >= allowance.expires_at:
        return "your yes to this payment lapsed before the click"
    if not same_page(allowance.url, url):
        return "the page is no longer the one the payment was asked on"
    asked: Amount = allowance.amount
    if allowance.amount not in amounts or any(a.value >= asked.value and a != asked for a in amounts):
        return "the amount on the page is no longer the one the payment was asked at"
    return None


def _plain(text: str) -> str:
    """``text`` as a yes is compared: Turkish letters folded the way a person reads them ("İZİN", "ızın"), accents
    off, lower case, one space between words, no punctuation at its ends."""
    folded: str = text.replace("İ", "i").replace("I", "i").replace("ı", "i")
    decomposed: str = unicodedata.normalize("NFKD", folded.casefold())
    stripped: str = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", stripped).strip(" .!")


def is_payment_yes(text: str) -> bool:
    """Whether the whole of ``text`` is one of the fixed phrases of the owner's yes to a payment."""
    return _plain(text) in _YES_PHRASES
