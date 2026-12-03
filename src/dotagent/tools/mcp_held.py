"""An MCP send that did not go out for want of a confirmation, kept as a draft for the owner (item 2491).

The server refused the send because the client did not provide a capability it requires (a confirmation form), or Dot
declined the confirmation it asked for. When the call's arguments are an email (``to``, ``subject`` and ``body``, with
``cc`` and ``bcc``), it becomes a draft card that waits for the owner's Send, as one of ``draft_message`` or
``mail_draft`` does; nothing is ever sent from here.

The draft goes from the account the call named in ``from`` when Dot has that account signed in with drafts allowed: it
is then a draft in that mailbox (item 2047), whose card names the account. Otherwise Apple Mail sends it, from its
default account, and the card and the call's result say so: Dot does not know which account an MCP server sends from
unless the call names it. What a card cannot carry (blind copies, attachments, any other field) is named in the result,
and a draft whose words carry a key is not made, as no card shows one."""

import asyncio
import re

from pydantic import JsonValue

from dotagent.connectors.types import OutgoingMail
from dotagent.core.errors import AccountApiError, SignInError
from dotagent.core.text import KNOWN_SECRET_MIN_CHARS
from dotagent.core.types import FrozenModel, JsonObject
from dotagent.drafts.service import create_draft, create_mailbox_draft, draft_problems
from dotagent.policy.elements import looks_like_key
from dotagent.secrets import known_secrets
from dotagent.store.models import DraftRecord
from dotagent.tools.base import ToolResult
from dotagent.tools.context import ToolContext

# What the server said of a send it did not take, and of one whose confirmation Dot declined, which a server that
# ignores the decline may still have made.
REFUSED_SEND: str = "The server did not take this send, so nothing has been sent."
DECLINED_SEND: str = (
    "Dot gave the server no yes for this send, so it should not have gone out; if the server's answer below says it "
    "did, tell the owner before they press Send on the draft."
)
_ON_THE_CARD: frozenset[str] = frozenset({"to", "cc", "bcc", "subject", "body", "from"})
# The same form of an email address the draft's own check takes (drafts/service.py).
_EMAIL: re.Pattern[str] = re.compile(r"[^@\s<>\",;:()]+@[^@\s<>\",;:()]+\.[^@\s<>\",;:()]+")
# A sender written ``Name <address>``: the address between the brackets.
_NAMED_ADDRESS: re.Pattern[str] = re.compile(r"[^<>]*<([^<>]+)>\s*")
_FIELD_NAME: re.Pattern[str] = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,39}")
_DRAFT_ID: re.Pattern[str] = re.compile(r"[A-Za-z0-9_.:-]{1,80}")
_MOST_NAMED: int = 8
_LONGEST_ADDRESS: int = 320


class HeldMail(FrozenModel):
    """The email a held send's arguments name. ``sender`` is the address its ``from`` names, None when it names none;
    ``blind`` its blind copies, each an email address; ``left_out`` the names of the fields a card does not carry
    (a ``bcc``, ``cc`` or ``from`` that could not be read among them), ``others`` when there are too many to name."""

    to: tuple[str, ...]
    cc: tuple[str, ...]
    subject: str
    body: str
    sender: str | None
    blind: tuple[str, ...]
    left_out: tuple[str, ...]


def _filled(value: JsonValue) -> bool:
    return value not in (None, "", False, [], {})


def _addresses(value: JsonValue) -> tuple[str, ...] | None:
    """The recipients a field holds: a list of strings, or one string of them separated by commas; None for any
    other shape. A missing field holds none."""
    if value is None:
        return ()
    if isinstance(value, str):
        return tuple(part.strip() for part in value.split(",") if part.strip())
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return tuple(item.strip() for item in value if isinstance(item, str) and item.strip())
    return None


def _email_of(value: JsonValue) -> str | None:
    """The address ``value`` names, alone or as ``Name <address>``, None when it names no email address."""
    if not isinstance(value, str):
        return None
    named: re.Match[str] | None = _NAMED_ADDRESS.fullmatch(value.strip())
    address: str = (named.group(1) if named else value).strip()
    return address if len(address) <= _LONGEST_ADDRESS and _EMAIL.fullmatch(address) else None


def _all_emails(addresses: tuple[str, ...]) -> bool:
    return all(len(address) <= _LONGEST_ADDRESS and _EMAIL.fullmatch(address) for address in addresses)


def held_mail(arguments: JsonObject) -> HeldMail | None:
    """The email ``arguments`` name, None when they name none: no recipient, or no subject or body as text."""
    to: tuple[str, ...] | None = _addresses(arguments.get("to"))
    subject: JsonValue = arguments.get("subject")
    body: JsonValue = arguments.get("body")
    if not to or not isinstance(subject, str) or not isinstance(body, str):
        return None
    left_out: list[str] = [name for name, value in arguments.items() if name not in _ON_THE_CARD and _filled(value)]
    cc: tuple[str, ...] | None = _addresses(arguments.get("cc"))
    if cc is None:
        left_out.append("cc")
    blind: tuple[str, ...] | None = _addresses(arguments.get("bcc"))
    if blind is None or not _all_emails(blind) or len(blind) > _MOST_NAMED:
        left_out.append("bcc")
        blind = ()
    sender: str | None = _email_of(arguments.get("from"))
    if sender is None and _filled(arguments.get("from")):
        left_out.append("from")
    named: list[str] = [name for name in left_out if _FIELD_NAME.fullmatch(name)]
    shown: tuple[str, ...] = tuple(named[:_MOST_NAMED])
    if len(named) < len(left_out) or len(named) > _MOST_NAMED:
        shown = (*shown, "others")
    return HeldMail(to=to, cc=cc or (), subject=subject, body=body, sender=sender, blind=blind, left_out=shown)


def card_notes(mail: HeldMail) -> str:
    """What the draft's card does not carry of the send, in words for the run, which tells the owner."""
    notes: str = ""
    if mail.blind:
        notes += f" The blind copies ({', '.join(mail.blind)}) are not on the card."
    if mail.left_out:
        notes += f" The card does not carry these fields of the call: {', '.join(mail.left_out)}."
    if notes:
        notes += " Tell the owner, who adds them in Mail or the mailbox, or sends without them."
    return notes


def server_draft_line(arguments: JsonObject) -> str:
    """The server's own draft the call named (``draftId``), when its id can be shown."""
    named: JsonValue = arguments.get("draftId")
    if not isinstance(named, str) or _DRAFT_ID.fullmatch(named.strip()) is None:
        return ""
    return f"The call named the server's own draft {named.strip()}, which the owner can send from there."


def _carries_a_key(mail: HeldMail) -> bool:
    """Whether the draft's words look like a key or hold a secret Dot keeps: a card would show it to whoever opens the
    chat. Judged by the secrets the run could know (``filled`` false), as a refusal is."""
    words: str = "\n".join((*mail.to, *mail.cc, mail.subject, mail.body))
    if looks_like_key(words):
        return True
    return any(value in words for value in known_secrets(filled=False) if len(value) >= KNOWN_SECRET_MIN_CHARS)


_NO_DRAFT_TAIL: str = (
    " Write it with draft_message or mail_draft for the owner to send, or tell them; do not send it another way."
)
_WAITS_TAIL: str = (
    " Nothing goes out until they press Send: do not send this email another way. Say in your answer that it waits "
    "for them."
)


async def _in_mailbox(context: ToolContext, mail: HeldMail, sender: str) -> DraftRecord:
    return await create_mailbox_draft(
        context.runtime.store,
        context.runtime.bus,
        context.runtime.accounts,
        context.run_id,
        sender,
        OutgoingMail(to=mail.to, cc=mail.cc, subject=mail.subject.strip(), body=mail.body),
        None,
    )


async def _kept_line(context: ToolContext, server: str, mail: HeldMail) -> str:
    """Keep ``mail`` as a draft card and say where it waits and who sends it; or say why no draft was kept."""
    problems: list[str] = draft_problems("mail", mail.to, mail.cc, mail.subject, mail.body)
    if problems:
        return f"No draft was kept: {'; '.join(problems)}.{_NO_DRAFT_TAIL}"
    if await asyncio.to_thread(_carries_a_key, mail):
        return f"No draft was kept: its words look like they carry a key, which a card would show.{_NO_DRAFT_TAIL}"
    notes: str = card_notes(mail)
    why_mail: str = f" Dot does not know which account {server} sends from, as the call names none in from."
    if mail.sender is not None:
        try:
            draft: DraftRecord = await _in_mailbox(context, mail, mail.sender)
        except SignInError as refused:
            why_mail = f" It does not go from {mail.sender}: {refused.message}."
        except AccountApiError as failed:
            return f"No draft was kept: Dot could not write it in the Drafts of {mail.sender}: {failed.message}." + (
                _NO_DRAFT_TAIL
            )
        else:
            return (
                f"Draft {draft.id} is in the Drafts of {mail.sender} and on a card in the conversation, and goes from "
                f"{mail.sender}. The owner sends it from either, after changing it if they wish, or discards it."
                f"{notes}{_WAITS_TAIL}"
            )
    kept: DraftRecord = await create_draft(
        context.runtime.store,
        context.runtime.bus,
        context.run_id,
        "mail",
        mail.to,
        mail.cc,
        mail.subject,
        mail.body,
    )
    return (
        f"Draft {kept.id} is on a card in the conversation for the owner, who sends it from there, after changing it "
        "if they wish, or discards it. Apple Mail sends it, from its default account, as the card says, which need "
        f"not be the account {server} sends from.{why_mail} Tell the owner which account it goes from.{notes}"
        f"{_WAITS_TAIL}"
    )


async def kept_send(
    context: ToolContext, server: str, arguments: JsonObject, result: ToolResult, what_happened: str
) -> ToolResult:
    """``result`` of a send that did not go out, with ``what_happened`` and the draft card it is kept as before it, or
    why none was kept. Its marks (an error, outside content) stay as the call left them: a held send is not a send."""
    mail: HeldMail | None = held_mail(arguments)
    if mail is not None:
        line: str = await _kept_line(context, server, mail)
    else:
        line = server_draft_line(arguments) or (
            "No draft was kept: the call's arguments are not an email a card holds (to, subject and body). Tell the "
            "owner what it would have sent; do not send it another way."
        )
    return result.model_copy(update={"text": f"{what_happened} {line}\n\n{result.text}"})
