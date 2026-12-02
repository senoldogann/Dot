"""Pure safety rules for the phone (item 2334): what kind of app is in front, what is refused in every mode, and how
much damage a step can do.

These rules hold in every approval mode, yolo and free mode included, and are refusals of the phone tools themselves
(:func:`refusal_for_screen`, :func:`refusal_for_step`), as the Mac's desktop refuses a password manager (roadmap item
2333 has why): a password manager, Wallet or an authenticator is never read and never driven; Dot's own app (Dot Next)
and Dot's web UI in a browser are never read and never driven, since its approval cards (a payment's among them, which
Dot Next answers without Face ID), the free mode switch and the pairing are there; Shortcuts (an automation it holds
runs later with nobody holding the phone) and Settings (its panes cut Dot's own channel to the owner) are never driven.

Everything else is judged with the policy's own words (:mod:`dotagent.policy.elements`), the ones the Mac's desktop
steps are judged by: a tap on a send, a payment or a deletion, typing into a secure field, a line break in any app but a
known editor, a tap that places a call; every step in a money app is a payment. Names on the screen come from apps and
third parties, so they can only make a step look riskier than the action alone, never safer. The policy engine decides
what the resulting risk and flags mean.
"""

import re
from collections.abc import Collection

from dotagent.phone.types import KEY_KIND, PhoneAppRole, PhoneElement, PhoneScreen, PhoneStep
from dotagent.policy.elements import (
    Element,
    StepAssessment,
    assessment_for,
    clicking_reasons,
    combine_assessments,
    quiet_assessment,
    typing_reasons,
)

_MESSAGING_BUNDLES: frozenset[str] = frozenset(
    {
        "com.apple.mobilesms",
        "com.apple.mobilemail",
        "net.whatsapp.whatsapp",
        "net.whatsapp.whatsappsmb",
        "ph.telegra.telegraph",
        "com.facebook.messenger",
        "org.whispersystems.signal",
        "com.tinyspeck.chatlyio",
        "com.hammerandchisel.discord",
        "com.microsoft.skype.teams",
        "com.google.gmail",
        "com.microsoft.office.outlook",
        "com.burbn.instagram",
        "com.atebits.tweetie2",
        "com.linkedin.linkedin",
    }
)
# The apps where a tap on a name or a number may place a call: the person is reached as by a message, so every tap
# there counts as one.
_CALLING_BUNDLES: frozenset[str] = frozenset({"com.apple.mobilephone", "com.apple.facetime"})
_SETTINGS_BUNDLES: frozenset[str] = frozenset({"com.apple.preferences"})
# Shortcuts runs what is written in it (messages, scripts over SSH, requests to any address), later and with nobody
# holding the phone: never driven.
_AUTOMATION_BUNDLES: frozenset[str] = frozenset({"com.apple.shortcuts"})
# The apps where a line break is only a new line: every other app may send on Return.
_EDITOR_BUNDLES: frozenset[str] = frozenset(
    {"com.apple.mobilenotes", "com.apple.pages", "com.apple.reminders", "com.microsoft.office.word"}
)
# The apps that move money: a "Send" there pays and a swipe may confirm, so every step in one is a payment.
_MONEY_BUNDLES: frozenset[str] = frozenset(
    {
        "com.yourcompany.ppclient",
        "com.revolut.revolut",
        "net.kortina.labs.venmo",
        "com.transferwise.transferwise",
        "com.squareup.cash",
        "com.klarna.klarnaapp",
        "com.danskebank.mobilepay",
        "dk.danskebank.mobilepay",
        "com.nordea.mobilebank",
        "fi.op.op-mobiili",
        "fi.spankki.mobiilipankki",
        "com.apple.store.jolly",
        "com.amazon.amazon",
    }
)
_MONEY_NAME_PARTS: tuple[str, ...] = ("bank", "pankki", "banka", "paypal", "revolut", "venmo", "klarna", "mobilepay")
# A tap on an element that names a call places one, in any app.
_CALL_WORDS: re.Pattern[str] = re.compile(r"(?i)\b(?:call|video call|facetime|ara|aramas[ıi]|soita|puhelu)\b")
_SPRINGBOARD: str = "com.apple.springboard"
_BUNDLE_UNSAFE: re.Pattern[str] = re.compile(r"[^A-Za-z0-9._-]")
_SECRETS_BUNDLES: frozenset[str] = frozenset(
    {
        "com.apple.passwords",
        # Wallet holds the cards that pay with a tap.
        "com.apple.passbook",
        "com.1password.1password",
        "com.agilebits.onepassword-ios",
        "com.8bit.bitwarden",
        "com.bitwarden.ios",
        "com.lastpass.ilastpass",
        "com.lastpass.lpios",
        "com.dashlane.dashlanephonefinal",
        "com.callpod.keeperlite",
        "me.proton.pass.ios",
        "in.sinew.enpass",
        "com.nordsec.nordpass",
        # Authenticators show the codes of the owner's second factor.
        "com.google.authenticator",
        "com.microsoft.azureauthenticator",
        "com.authy",
        # Second factors that approve a sign-in with a tap, and more vaults (item 2369).
        "com.duosecurity.duomobile",
        "com.okta.mobile",
        "com.keepassium.ios",
        "com.markmcguill.strongbox",
    }
)
# Names of such apps as the phone gives them, in part or whole (the Mac's list, with the phone's own apps).
_SECRETS_NAME_PARTS: tuple[str, ...] = (
    "1password",
    "bitwarden",
    "lastpass",
    "dashlane",
    "keeper",
    "enpass",
    "nordpass",
    "proton pass",
    "authenticator",
    "authy",
    "duo mobile",
    "okta verify",
    "keepass",
    "strongbox",
    "2fas",
)
_SECRETS_NAMES: frozenset[str] = frozenset(
    {
        "passwords", "parolalar", "salasanat", "wallet", "cüzdan", "lompakko", "passkeys", "geçiş anahtarları",
        "wallet & apple pay", "cüzdan ve apple pay", "wallet ja apple pay", "payment & shipping", "ödeme ve gönderim",
        "maksu ja toimitus",
    }
)  # fmt: skip
# Dot Next and its extensions (the share sheet's, the Live Activity's): every bundle id of Dot's phone app starts so.
_DOT_PREFIX: str = "dev.dotagent.phone"
_DOT_APP_NAME: str = "dot next"
# The title Dot's web UI gives its page ("Dot", "<page> · Dot", "(2) Dot"), as the Mac's rule reads it.
_DOT_TITLE: re.Pattern[str] = re.compile(r"(?:\(\d+\) )?(?:.* · )?Dot(?: [-–—] .*)?")

_SECRETS_REFUSAL: str = (
    "holds passwords, payment cards or second-factor codes; on the iPhone, as on the Mac, it is never read and never "
    "controlled, in every mode"
)
_DOT_REFUSAL: str = (
    "is Dot's own app or web UI, where its approvals, free mode and pairing are; on the iPhone it is never read and "
    "never controlled, in every mode"
)
_AUTOMATION_REFUSAL: str = (
    "is Shortcuts, whose automations run later with nobody holding the phone; on the iPhone it is never controlled, "
    "in every mode"
)
_SETTINGS_REFUSAL: str = (
    "is Settings, whose panes can silence Dot's notifications or cut its link; on the iPhone it is never controlled, "
    "in every mode (the owner changes settings)"
)
_MONEY_ASSESSMENT: StepAssessment = StepAssessment(
    risk="high", flags=("financial",), reasons=("works in an app that moves money",)
)
_NEWLINE_SENDS: StepAssessment = StepAssessment(
    risk="medium", flags=("external_send", "message_send"), reasons=("a line break sends the message",)
)
_TAP_CALLS: StepAssessment = StepAssessment(
    risk="medium", flags=("external_send", "message_send"), reasons=("a tap here may place a call",)
)
# What a finger lands on and does something: a control, but also a row, a link, a label or a picture that is one.
PHONE_TAPPABLE_KINDS: frozenset[str] = frozenset(
    {
        "Button",
        "Cell",
        "Link",
        "Switch",
        "Toggle",
        "Tab",
        "MenuItem",
        "SegmentedControl",
        "Other",
        "StaticText",
        "Image",
        "Icon",
        "TextField",
        "SearchField",
        "TextView",
    }
)
# The keys of the on-screen keyboard that send what was typed, or may: the return key and the names apps give it
# (send, go, join, search, done, next), in English, Turkish and Finnish; an unnamed key counts as one, as its meaning
# cannot be read. A tap on one is judged as a line break typed.
_SENDING_KEYS: frozenset[str] = frozenset(
    {
        "return", "send", "go", "join", "search", "done", "enter", "next",
        "gönder", "git", "ara", "bitti", "katıl", "ileri",
        "lähetä", "siirry", "hae", "valmis", "seuraava", "liity",
    }
)  # fmt: skip


def _key(text: str) -> str:
    return text.strip().casefold()


def is_secrets_app(bundle: str | None, name: str) -> bool:
    """Whether the app holds passwords, payment cards or second-factor codes, by its bundle id or its name."""
    folded: str = _key(name)
    return (
        _key(bundle or "") in _SECRETS_BUNDLES
        or folded in _SECRETS_NAMES
        or any(part in folded for part in _SECRETS_NAME_PARTS)
    )


def is_dot_app(bundle: str | None, name: str) -> bool:
    """Whether the app is Dot Next or one of its extensions."""
    return _key(bundle or "").startswith(_DOT_PREFIX) or _key(name) == _DOT_APP_NAME


def shows_dot(titles: Collection[str], own_hosts: Collection[str]) -> bool:
    """Whether a screen's titles are Dot's web UI's: a title as the page gives it, or an address on one of the hosts
    Dot is reached at (``[server] reach``), whose pages are Dot's. A page that only takes such a title is refused as
    well: a refusal is the safe side of a guess."""
    hosts: list[str] = [_key(host) for host in own_hosts if host.strip()]
    return any(
        _DOT_TITLE.fullmatch(title.strip()) is not None or any(host in _key(title) for host in hosts)
        for title in titles
    )


def is_money_app(bundle: str | None, name: str) -> bool:
    """Whether the app moves money: a payment app's or a bank's, by its bundle id or its name."""
    folded: str = _key(name)
    return _key(bundle or "") in _MONEY_BUNDLES or any(part in folded for part in _MONEY_NAME_PARTS)


def app_role(bundle: str | None, name: str) -> PhoneAppRole:
    """The kind of app a bundle id (or its name) names; an unknown or missing one is ``other``."""
    key: str = _key(bundle or "")
    if is_secrets_app(bundle, name):
        return "secrets"
    if is_dot_app(bundle, name):
        return "dot"
    if is_money_app(bundle, name):
        return "money"
    if key in _EDITOR_BUNDLES:
        return "editor"
    if key in _SETTINGS_BUNDLES:
        return "system_settings"
    if key in _AUTOMATION_BUNDLES:
        return "automation"
    if key in _MESSAGING_BUNDLES:
        return "messaging"
    if key in _CALLING_BUNDLES:
        return "calling"
    return "other"


def screen_role(screen: PhoneScreen, own_hosts: Collection[str]) -> PhoneAppRole:
    """The kind of screen: its app's (:func:`app_role`), a secrets one when its titles name a passwords pane (Settings'
    Passwords, a sheet of saved passwords), Dot's when they are Dot's web UI's, or when Notification Center or a
    banner of SpringBoard shows one of Dot Next's notifications."""
    role: PhoneAppRole = app_role(screen.app_bundle, screen.app_name)
    if role in ("secrets", "dot"):
        return role
    if any(_key(title) in _SECRETS_NAMES for title in screen.titles):
        return "secrets"
    if shows_dot(screen.titles, own_hosts):
        return "dot"
    if _key(screen.app_bundle or "") == _SPRINGBOARD and any(
        _DOT_APP_NAME in _key(element.text) for element in screen.elements
    ):
        return "dot"
    return role


def refusal_for_screen(screen: PhoneScreen, own_hosts: Collection[str]) -> str | None:
    """Why the screen may not be read, or ``None``: a secrets app's or a passwords pane, and Dot's own app or web UI,
    are never read, in any mode."""
    role: PhoneAppRole = screen_role(screen, own_hosts)
    return _refusal_of_role(role, _named(screen)) if role in ("secrets", "dot") else None


def _named(screen: PhoneScreen) -> str:
    """The screen as a refusal names it: the bundle id iOS gives the app in front, kept to the characters of one, never
    a name the screen gives itself, which a run reads as Dot's words."""
    bundle: str = _BUNDLE_UNSAFE.sub("", screen.app_bundle or "")
    return f"This screen ({bundle})" if bundle else "This screen"


def _refusal_of_role(role: PhoneAppRole, what: str) -> str | None:
    words: dict[PhoneAppRole, str] = {
        "secrets": _SECRETS_REFUSAL,
        "dot": _DOT_REFUSAL,
        "automation": _AUTOMATION_REFUSAL,
        "system_settings": _SETTINGS_REFUSAL,
    }
    found: str | None = words.get(role)
    return None if found is None else f"{what} {found}"


def refusal_for_step(
    step: PhoneStep, live: PhoneScreen | None, target: PhoneElement | None, own_hosts: Collection[str]
) -> str | None:
    """Why the step may not be sent, in every mode, or ``None``: opening a secrets app, Dot Next, Shortcuts or
    Settings, any step but going home on such a screen (``live``, the screen right before it), or a tap on an element
    that names Dot Next (its notification, its row in a share sheet)."""
    if step.action == "open_app":
        return _refusal_of_role(app_role(step.bundle, ""), _BUNDLE_UNSAFE.sub("", step.bundle or "") or "This app")
    if step.action == "home" or live is None:
        return None
    refused: str | None = _refusal_of_role(screen_role(live, own_hosts), _named(live))
    if refused is not None:
        return refused
    if target is not None and _DOT_APP_NAME in _key(target.text):
        return f"what names Dot Next {_DOT_REFUSAL}"
    return None


def _tapped(element: PhoneElement | None) -> Element | None:
    return None if element is None else Element(role=element.kind, name=element.text)


def _key_parts(key: PhoneElement, role: PhoneAppRole, secure_field_shown: bool) -> list[StepAssessment]:
    """A tap on a key of the keyboard, judged as the typing it is: a key that sends (or one whose name cannot be read)
    as a line break and by its name as a button's, any key as part of a password while a secure field shows."""
    names: set[str] = {_key(part) for part in (key.label, key.name) if part}
    parts: list[StepAssessment] = [assessment_for(typing_reasons(None, key.text or None))]
    if secure_field_shown:
        parts.append(assessment_for(["credential"]))
    if not names or names & _SENDING_KEYS:
        parts.append(assessment_for(clicking_reasons(Element(role="Button", name=key.text), PHONE_TAPPABLE_KINDS)))
        if role != "editor":
            parts.append(_NEWLINE_SENDS)
    return parts


def assess_step(
    step: PhoneStep, target: PhoneElement | None, role: PhoneAppRole, secure_field_shown: bool
) -> StepAssessment:
    """Risk and flags of one step on the screen it meets. ``target`` is the element a tap lands on or a typed text is
    entered into (the focused one when the step names none), ``role`` the kind of app in front, and
    ``secure_field_shown`` whether a secure field is on the screen: typing with no known target then may be a
    password, which the step is judged as. A line break or a carriage return may send in any app but a known editor.
    The refusals of :func:`refusal_for_step` come before this and are not repeated here."""
    if step.action == "open_app":
        return assessment_for([])
    if step.action == "home":
        return quiet_assessment()
    parts: list[StepAssessment] = [assessment_for([])]
    if role == "money":
        parts.append(_MONEY_ASSESSMENT)
    if step.action == "tap":
        if target is not None and target.kind == KEY_KIND:
            parts.extend(_key_parts(target, role, secure_field_shown))
        else:
            parts.append(assessment_for(clicking_reasons(_tapped(target), PHONE_TAPPABLE_KINDS)))
        if role == "calling" or (target is not None and _CALL_WORDS.search(target.text) is not None):
            parts.append(_TAP_CALLS)
    if step.action == "type":
        reasons: list[str] = typing_reasons(_tapped(target), step.text)
        if (target is not None and target.secure) or (target is None and secure_field_shown):
            reasons.append("credential")
        parts.append(assessment_for(list(dict.fromkeys(reasons))))
        text: str = step.text or ""
        if role != "editor" and ("\n" in text or "\r" in text):
            parts.append(_NEWLINE_SENDS)
    return combine_assessments(parts)
