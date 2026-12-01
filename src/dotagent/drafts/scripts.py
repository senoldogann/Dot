"""The AppleScripts that hand a draft to Mail or to Messages. The values of a draft reach them as the arguments of the
``run`` handler, never as words of the script, so that no text of a draft can change what the script does."""

import re
from typing import Literal

from dotagent.store.models import DraftChannel, DraftRecord

# What a Mail send that failed allows (item 2331): ``again`` when it failed before Mail was asked to send (the
# message was being made), ``unknown`` when it may have gone, ``final`` when trying again would fail the same way.
type MailRetry = Literal["again", "unknown", "final"]

# Arguments: the subject, the body, how many "to" recipients follow, those, then the "cc" ones.
_MAIL: str = "\n".join(
    (
        "on run argv",
        "  set theSubject to item 1 of argv",
        "  set theBody to item 2 of argv",
        "  set toCount to (item 3 of argv) as integer",
        '  tell application "Mail"',
        "    set theMessage to make new outgoing message with properties "
        "{subject:theSubject, content:theBody, visible:false}",
        "    tell theMessage",
        "      repeat with i from 1 to toCount",
        "        make new to recipient at end of to recipients with properties {address:(item (3 + i) of argv)}",
        "      end repeat",
        "      repeat with i from (4 + toCount) to (count of argv)",
        "        make new cc recipient at end of cc recipients with properties {address:(item i of argv)}",
        "      end repeat",
        "    end tell",
        # Mail's send says whether it sent: false (no account to send from, a message it refuses) raises no error of
        # its own, and osascript would end well for a mail that went nowhere (item 558).
        '    if not (send theMessage) then error "Mail did not send the message"',
        "  end tell",
        "end run",
    )
)
# Arguments: the body, then the recipients, each sent the body over iMessage.
_MESSAGE: str = "\n".join(
    (
        "on run argv",
        "  set theBody to item 1 of argv",
        '  tell application "Messages"',
        "    set theService to 1st account whose service type = iMessage",
        "    repeat with i from 2 to (count of argv)",
        "      send theBody to participant (item i of argv) of theService",
        "    end repeat",
        "  end tell",
        "end run",
    )
)
SCRIPTS: dict[DraftChannel, str] = {"mail": _MAIL, "message": _MESSAGE}
# Where in the Mail script the message is handed to Mail to send: nothing before it sends anything.
MAIL_SEND_AT: int = _MAIL.index("(send theMessage)")
# Mail not running (-600), or its connection broken while the script ran (-609: it quit or crashed): started again.
MAIL_GONE_ERRORS: frozenset[int] = frozenset({-600, -609})
# osascript's error names the characters of the statement that failed, then the number: ``172:266: execution error:
# Mail got an error: Connection is invalid. (-609)``, the message in the owner's language.
_FAILED_AT: re.Pattern[str] = re.compile(r"(\d+):(\d+): execution error:.*\((-?\d+)\)\s*$", re.DOTALL)
# Mail started again, then asked whether it answers.
WAKE_MAIL: str = 'tell application "Mail" to launch'
MAIL_ANSWERS: str = 'tell application "Mail" to count accounts'


def send_arguments(draft: DraftRecord) -> tuple[str, ...]:
    """The arguments the script of the draft's channel takes (see the scripts above)."""
    if draft.channel == "mail":
        return (draft.subject, draft.body, str(len(draft.to)), *draft.to, *draft.cc)
    return (draft.body, *draft.to)


def send_calls(draft: DraftRecord) -> tuple[tuple[str, ...], ...]:
    """The arguments of each run of the draft's script: one for an email, whose recipients are one message, and one for
    each recipient of a message, so that a send that fails partway knows who was reached (item 558)."""
    if draft.channel == "mail":
        return (send_arguments(draft),)
    return tuple((draft.body, recipient) for recipient in draft.to)


def mail_retry(stderr: str) -> MailRetry:
    """Whether the Mail send whose ``osascript`` failed with ``stderr`` is tried again once Mail answers (item 2331):
    only when Mail had gone (not running, or crashed while the script ran) at a statement before the send, so the
    message never reached Mail's outbox. Gone at the send itself or after it, the mail may have left; a failure whose
    place or number is not read is not tried again, never twice."""
    found: re.Match[str] | None = _FAILED_AT.search(stderr.strip())
    if found is None or int(found.group(3)) not in MAIL_GONE_ERRORS:
        return "final"
    return "again" if int(found.group(2)) <= MAIL_SEND_AT else "unknown"
