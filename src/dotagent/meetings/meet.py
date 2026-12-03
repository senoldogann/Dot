"""Google Meet's page, and nothing else knows it (item 1138).

Meet is a web page with no API for a guest, so Dot drives it like a person: it turns the microphone and camera off,
asks to join, turns captions on and reads them, and types in the chat. Everything that depends on how Meet draws
itself is in ``SELECTORS``, ``_STATE_TEXT`` and ``_WATCH_SCRIPT`` here, so a change of Meet's layout is mended in
this one file. A failure says what was looked for; there is no retry loop and no guess at another layout.
"""

import json
import re
import unicodedata
from typing import Final

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Locator, Page
from pydantic import JsonValue

from dotagent.core.errors import DotError
from dotagent.meetings.types import CaptionSeen, ChatSeen, MeetState, PageBatch, PageTick

MEET_HOST: Final[str] = "meet.google.com"
_CODE: Final[re.Pattern[str]] = re.compile(r"[a-z]{3}-[a-z]{4}-[a-z]{3}")
_SHORT_MS: Final[int] = 3000
_STEP_MS: Final[int] = 10000

# Every selector is an aria label or role Meet draws, gathered 2026-11-12 from two open-source Meet bots, Attendee and
# TranscripTonic (neither is a contract: Meet may change them without a word). The toggles' labels carry the keyboard
# shortcut of the machine ("Turn off microphone (ctrl + d)", "(⌘ + d)" on a Mac), so they are matched by their start
# (item 1287: the exact labels refused both real tries of 2026-11-12).
SELECTORS: Final[dict[str, str]] = {
    # Pre-join and in-call microphone and camera toggles: the label names what a click does.
    "mic_off": 'button[aria-label^="Turn off microphone"], [role="button"][aria-label^="Turn off microphone"]',
    "mic_on": 'button[aria-label^="Turn on microphone"], [role="button"][aria-label^="Turn on microphone"]',
    "camera_off": 'button[aria-label^="Turn off camera"], [role="button"][aria-label^="Turn off camera"]',
    "camera_on": 'button[aria-label^="Turn on camera"], [role="button"][aria-label^="Turn on camera"]',
    # The guest's name field on the pre-join screen of a call joined with no account.
    "name_field": 'input[type="text"][aria-label="Your name"]',
    # In the call: the button that leaves it is there only while Dot is in.
    "leave": 'button[aria-label="Leave call"]',
    # Captions: the toggle, its other face when they are on, and the region their blocks are drawn in.
    "captions_turn_on": 'button[aria-label^="Turn on captions"]',
    "captions_turn_off": 'button[aria-label^="Turn off captions"]',
    "captions_region": 'div[role="region"][tabindex="0"]',
    # Chat: the button that opens the panel, the message box (Enter sends) and the live region of the messages.
    "chat_open": 'button[aria-label="Chat with everyone"]',
    "chat_input": 'textarea[aria-label="Send a message"]',
    "chat_region": 'div[aria-live="polite"]',
}

# The texts Meet shows for each state, from the same two bots. ``classify_page`` reads them in this order.
_STATE_TEXT: Final[dict[str, tuple[str, ...]]] = {
    "ended": ("You left the meeting", "The call has ended"),
    "removed": ("You've been removed from the meeting", "You’ve been removed from the meeting"),
    "refused": (
        "You can't join this video call",
        "You can’t join this video call",
        "Someone in the call denied your request",
    ),
    "waiting": ("Asking to be let in", "Waiting for the host to join"),
}
_JOIN_BUTTON: Final[re.Pattern[str]] = re.compile(r"^(Join now|Ask to join)$")

# The one script that reads Meet's captions and chat. It watches the page for changes and keeps, for each caption block
# on the page, its last words (Meet rewrites a block's words as the speaker goes on, and takes old blocks away after a
# while), and every chat message once, in a buffer on ``window`` of at most ``cap`` messages, counting what it had to
# drop. Caption blocks and new chat rows receive keys on their elements. A remounted panel reconciles its initial
# rows with the last rows seen in the old panel, in order, before emitting any new rows.
_WATCH_SCRIPT: Final[str] = """
(spec) => {
  if (window.__dotMeet) { return; }
  const state = { spec, blocks: {}, chat: [], dropped: 0, next: 1, timer: null };
  const seenChat = new WeakSet();
  let chatPanels = new Map();
  window.__dotMeet = state;
  const blockOf = (el) => {
    const kids = Array.from(el.children);
    if (kids.length >= 2) {
      return { who: (kids[0].innerText || '').trim(), text: (kids[kids.length - 1].innerText || '').trim() };
    }
    const lines = (el.innerText || '').split('\\n').map((s) => s.trim()).filter((s) => s);
    return { who: lines.length > 1 ? lines[0] : '', text: lines.slice(1).join(' ') };
  };
  const keyOf = (el) => {
    if (!el.dataset.dotKey) { el.dataset.dotKey = 'b' + state.next++; }
    return el.dataset.dotKey;
  };
  // The caption blocks on the page now, each with its words as they stand.
  state.present = () => {
    const region = document.querySelector(spec.captions);
    const now = Date.now() / 1000;
    const out = [];
    if (region) {
      for (const el of Array.from(region.children)) {
        const b = blockOf(el);
        out.push({ key: keyOf(el), speaker: b.who, text: b.text, at: now });
      }
    }
    return out;
  };
  const sameChat = (left, right) => left.who === right.who && left.text === right.text && left.time === right.time;
  const overlap = (previous, current) => {
    // Look for the largest suffix the new panel still shows at its start. Identical messages occupy separate rows.
    for (let count = Math.min(previous.length, current.length); count > 0; count--) {
      if (current.slice(0, count).every((row, i) => sameChat(row, previous[previous.length - count + i]))) {
        return count;
      }
    }
    return 0;
  };
  const scan = () => {
    state.timer = null;
    for (const block of state.present()) { state.blocks[block.key] = block; }
    const region = document.querySelector(spec.captions);
    const panels = new Map();
    for (const live of document.querySelectorAll(spec.chat)) {
      if (region && region.contains(live)) { continue; }
      const rows = Array.from(live.children, (el) => ({
        ...blockOf(el), el, time: el.querySelector('time')?.getAttribute('datetime') ?? '',
      })).filter((row) => row.text);
      if (!rows.length) { continue; }
      panels.set(live, rows);
      let retained = 0;
      if (!rows.some((row) => seenChat.has(row.el))) {
        let matched = null;
        for (const [panel, previous] of chatPanels) {
          if (panel !== live && panel.isConnected) { continue; }
          const count = overlap(previous, rows);
          if (count > retained) { retained = count; matched = panel; }
        }
        if (matched) { chatPanels.delete(matched); }
      }
      for (const [index, row] of rows.entries()) {
        const {el, who, text} = row;
        if (seenChat.has(el)) { continue; }
        seenChat.add(el);
        if (index < retained) { continue; }
        if (state.chat.length >= spec.cap) { state.chat.shift(); state.dropped += 1; }
        state.chat.push({ key: keyOf(el), sender: who, text, at: Date.now() / 1000 });
      }
    }
    // Closing the chat can leave no rows on the page until it opens again.
    if (panels.size) { chatPanels = panels; }
  };
  const later = () => { if (state.timer === null) { state.timer = setTimeout(scan, 30); } };
  new MutationObserver(later).observe(document.body, { subtree: true, childList: true, characterData: true });
  scan();
}
"""

# What one drain returns: the blocks on the page now, the blocks that left it since the last drain (with the last words
# the script saw), and the chat messages that came; the chat buffer is emptied.
_DRAIN_SCRIPT: Final[str] = """
() => {
  const s = window.__dotMeet;
  if (!s) { return null; }
  const present = s.present();
  const here = new Set(present.map((b) => b.key));
  const vanished = [];
  for (const key of Object.keys(s.blocks)) {
    if (!here.has(key)) { vanished.push(s.blocks[key]); delete s.blocks[key]; }
  }
  for (const block of present) { s.blocks[block.key] = block; }
  const out = { captions: present, vanished, chat: s.chat, dropped: s.dropped };
  s.chat = []; s.dropped = 0;
  return out;
}
"""

# One read of the call in one call into the page, as often as Dot reads it (item 1150): whether Leave call, the
# captions' Turn off toggle and the chat (its message box, or its messages when the host turned writing off) show, and
# the drain while Dot is in the call. The whole page's text, and the role query of a join button that ``state`` makes,
# are left for when Leave call is gone.
_TICK_SCRIPT: Final[str] = (
    """
(spec) => {
  const shown = (sel) => {
    const el = document.querySelector(sel);
    return el !== null && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
  };
  const leave = document.querySelector(spec.leave) !== null;
  return {
    leave,
    captions: shown(spec.captions_off),
    chat: shown(spec.chat_input) || shown(spec.chat_region),
    // Drained only while Dot is in the call: a page Meet drew anew for its end has no watcher, and is no failure.
    batch: !leave ? null : ("""
    + _DRAIN_SCRIPT.strip()
    + """)(),
  };
}
"""
)

_READ_SCRIPT: Final[str] = """
(spec) => ({
  text: document.body ? document.body.innerText : '',
  headings: Array.from(document.querySelectorAll('h1')).map((h) => h.innerText),
  leave: document.querySelector(spec.leave) !== null,
})
"""

_BUFFER_CAP: Final[int] = 500
_LABELS_SEEN: Final[int] = 40
_LABEL_CHARS: Final[int] = 120
# What a read of a page Dot is not in the call on gives: nothing new.
_NOTHING: Final[PageBatch] = PageBatch(captions=(), vanished=(), chat=(), dropped=0)


class MeetPageError(DotError):
    """Meet's page was not what Dot expected: the message says what was looked for and where."""


def meeting_address(url: str) -> str:
    """The meeting's address, ``https://meet.google.com/<code>``, with any query or fragment dropped.

    Only that host and a code like ``abc-defg-hij`` are accepted: a meeting tab never opens another address.
    """
    match: re.Match[str] | None = re.fullmatch(
        rf"https://{re.escape(MEET_HOST)}/({_CODE.pattern})(?:[?#].*)?", url.strip()
    )
    if match is None:
        raise MeetPageError(f"A meeting address is https://{MEET_HOST}/abc-defg-hij; this is not one.", {"url": url})
    return f"https://{MEET_HOST}/{match.group(1)}"


def classify_page(text: str, headings: tuple[str, ...], has_leave: bool, has_join: bool) -> MeetState:
    """The call's state from what the page shows: its text, its h1s, whether Leave call and a join button are there.
    While Leave call is there Dot is in the call, whatever the page's text says: the text holds the call's captions and
    chat, where anyone can write "The call has ended" (the security review of item 1138)."""
    if has_leave:
        return "in_call"
    if any(phrase in text for phrase in _STATE_TEXT["ended"]):
        return "ended"
    if any(phrase in text for phrase in _STATE_TEXT["removed"]):
        return "removed"
    if any(phrase in text for phrase in _STATE_TEXT["refused"]):
        return "refused"
    if any("Sign in" in heading for heading in headings):
        return "sign_in"
    if any(phrase in text for phrase in _STATE_TEXT["waiting"]):
        return "waiting"
    if has_join:
        return "joining"
    return "unknown"


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _visible(text: str) -> str:
    """``text`` with each character of Unicode category C (controls, line breaks as controls, format marks such as the
    ones that turn the direction of text, zero-width ones) made a space: a call's own names must not reach the log
    as they were written."""
    return "".join(" " if unicodedata.category(character)[0] == "C" else character for character in text)


def _number(value: object) -> float:
    return float(value) if isinstance(value, (int, float)) else 0.0


def _entries(value: object) -> tuple[dict[str, object], ...]:
    if not isinstance(value, list):
        return ()
    return tuple(item for item in value if isinstance(item, dict))


def _captions(value: object) -> tuple[CaptionSeen, ...]:
    return tuple(
        CaptionSeen(
            key=_text(e.get("key")), speaker=_text(e.get("speaker")), text=_text(e.get("text")), at=_number(e.get("at"))
        )
        for e in _entries(value)
    )


class MeetPage:
    """An adapter over one Playwright page that shows a Meet call."""

    def __init__(self, page: Page) -> None:
        self._page: Page = page

    async def open(self, url: str) -> None:
        """Go to ``url``. The host is not checked here (a test serves a stand-in from 127.0.0.1): the desk passes
        the address through ``meeting_address`` before it calls this."""
        await self._page.goto(url, wait_until="domcontentloaded")

    async def _labels_seen(self) -> list[JsonValue]:
        """The aria labels of the buttons the page shows now (at most :data:`_LABELS_SEEN`, each cut to
        :data:`_LABEL_CHARS` and without any character of Unicode category C, since a call's own names are among
        them): what a failed look for a toggle can say the page did offer, so that the next change of Meet's labels is
        mended from the record, not from a guess. Best effort: a page that is gone gives none, and the error being
        built stays the one that was raised."""
        try:
            raw: object = await self._page.evaluate(
                "(max) => Array.from(document.querySelectorAll('button[aria-label], [role=button][aria-label]'))"
                ".map((e) => e.getAttribute('aria-label') || '').filter((l) => l).slice(0, max)",
                _LABELS_SEEN,
            )
        except PlaywrightError:
            return []
        if not isinstance(raw, list):
            return []
        return [_visible(_text(label))[:_LABEL_CHARS] for label in raw]

    async def _off(self, label: str, off_now: str, on_now: str) -> None:
        """Make ``label`` (microphone or camera) off, and check that its toggle now offers to turn it on."""
        if await self._page.locator(on_now).first.is_visible():
            return
        button: Locator = self._page.locator(off_now).first
        try:
            await button.click(timeout=_SHORT_MS)
            await self._page.locator(on_now).first.wait_for(state="visible", timeout=_SHORT_MS)
        except PlaywrightError as error:
            raise MeetPageError(
                f"Dot could not turn the {label} off before joining, so it did not ask to join.",
                {
                    "url": self._page.url,
                    "looked_for": [off_now, on_now],
                    "page_labels": await self._labels_seen(),
                    "error": str(error),
                },
            ) from error

    async def _state_or_unknown(self) -> MeetState:
        """The page's state for an error being built: ``unknown`` when the page cannot be read, so that the error
        that was raised is not replaced by the failure to describe it."""
        try:
            return await self.state()
        except PlaywrightError:
            return "unknown"

    async def prepare(self, name: str) -> MeetState:
        """Turn the microphone and the camera off (verified), fill the guest name when the field is there, and press
        Join now or Ask to join. Returns the state the page is in after that."""
        await self._off("microphone", SELECTORS["mic_off"], SELECTORS["mic_on"])
        await self._off("camera", SELECTORS["camera_off"], SELECTORS["camera_on"])
        field: Locator = self._page.locator(SELECTORS["name_field"]).first
        if await field.is_visible():
            await field.fill(name)
        join: Locator = self._page.get_by_role("button", name=_JOIN_BUTTON)
        try:
            await join.first.click(timeout=_STEP_MS)
        except PlaywrightError as error:
            raise MeetPageError(
                "Dot found no Join now or Ask to join button on the page.",
                {
                    "url": self._page.url,
                    "state": await self._state_or_unknown(),
                    "page_labels": await self._labels_seen(),
                    "error": str(error),
                },
            ) from error
        return await self.state()

    async def state(self) -> MeetState:
        """What the page shows now."""
        raw: object = await self._page.evaluate(_READ_SCRIPT, {"leave": SELECTORS["leave"]})
        if not isinstance(raw, dict):
            return "unknown"
        headings: object = raw.get("headings")
        heads: tuple[str, ...] = tuple(_text(h) for h in headings) if isinstance(headings, list) else ()
        join_visible: bool = await self._page.get_by_role("button", name=_JOIN_BUTTON).count() > 0
        return classify_page(_text(raw.get("text")), heads, raw.get("leave") is True, join_visible)

    async def captions_on(self) -> bool:
        """Whether the captions are on: Meet then offers Turn off captions."""
        return await self._page.locator(SELECTORS["captions_turn_off"]).first.is_visible()

    async def turn_captions_on(self) -> None:
        """Turn the captions on when they are off, and check that the page says they are on."""
        if await self.captions_on():
            return
        try:
            await self._page.locator(SELECTORS["captions_turn_on"]).first.click(timeout=_STEP_MS)
            await self._page.locator(SELECTORS["captions_turn_off"]).first.wait_for(state="visible", timeout=_STEP_MS)
        except PlaywrightError as error:
            raise MeetPageError(
                "Dot could not turn the captions on.",
                {
                    "url": self._page.url,
                    "looked_for": [SELECTORS["captions_turn_on"]],
                    "page_labels": await self._labels_seen(),
                    "error": str(error),
                },
            ) from error

    async def watch(self) -> None:
        """Install the page script that keeps the captions and the chat in a bounded buffer. Once per page."""
        await self._page.evaluate(
            _WATCH_SCRIPT,
            {"captions": SELECTORS["captions_region"], "chat": SELECTORS["chat_region"], "cap": _BUFFER_CAP},
        )

    async def tick(self) -> PageTick:
        """One quick read of the call: whether Dot is in it, whether the captions and the chat show, and what the page
        buffered since the last read, emptied (:meth:`drain`)."""
        raw: object = await self._page.evaluate(
            _TICK_SCRIPT,
            {
                "leave": SELECTORS["leave"],
                "captions_off": SELECTORS["captions_turn_off"],
                "chat_input": SELECTORS["chat_input"],
                "chat_region": SELECTORS["chat_region"],
            },
        )
        if not isinstance(raw, dict):
            raise MeetPageError("The page gave no reading of the call.", {"url": self._page.url})
        return PageTick(
            in_call=raw.get("leave") is True,
            captions_on=raw.get("captions") is True,
            chat_open=raw.get("chat") is True,
            batch=_NOTHING if raw.get("leave") is not True else self._batch(raw.get("batch")),
        )

    async def open_chat(self) -> None:
        """Open the call's chat, whose messages are on the page only while it is open."""
        try:
            await self._page.locator(SELECTORS["chat_open"]).first.click(timeout=_STEP_MS)
        except PlaywrightError as error:
            raise MeetPageError(
                "Dot could not open the meeting's chat.",
                {
                    "url": self._page.url,
                    "looked_for": [SELECTORS["chat_open"]],
                    "page_labels": await self._labels_seen(),
                    "error": str(error),
                },
            ) from error

    async def drain(self) -> PageBatch:
        """Return what the page buffered since the last drain, and empty the buffer."""
        return self._batch(await self._page.evaluate(_DRAIN_SCRIPT))

    def _batch(self, raw: object) -> PageBatch:
        """What a drain returned, read; none is a page whose watcher is gone."""
        if not isinstance(raw, dict):
            raise MeetPageError(
                "The page has no watcher: watch() was not called, or the page was reloaded.",
                {"url": self._page.url},
            )
        captions: tuple[CaptionSeen, ...] = _captions(raw.get("captions"))
        vanished: tuple[CaptionSeen, ...] = _captions(raw.get("vanished"))
        chat: tuple[ChatSeen, ...] = tuple(
            ChatSeen(
                key=_text(e.get("key")),
                sender=_text(e.get("sender")),
                text=_text(e.get("text")),
                at=_number(e.get("at")),
            )
            for e in _entries(raw.get("chat"))
        )
        return PageBatch(captions=captions, vanished=vanished, chat=chat, dropped=int(_number(raw.get("dropped"))))

    async def post(self, text: str) -> None:
        """Type ``text`` in the chat, send it with Enter, and check that it appears in the chat. Opens the chat
        first when it is closed. Raises when the message does not show up."""
        box: Locator = self._page.locator(SELECTORS["chat_input"]).first
        try:
            if not await box.is_visible():
                await self._page.locator(SELECTORS["chat_open"]).first.click(timeout=_STEP_MS)
            before: int = await self._chat_count()
            await box.fill(text, timeout=_STEP_MS)
            await box.press("Enter")
            # A new message must come with the words: the same words someone wrote before are no proof the post went.
            await self._page.wait_for_function(
                "([sel, words, before]) => {"
                " const items = Array.from(document.querySelectorAll(sel)).flatMap((e) => Array.from(e.children));"
                " return items.length > before && items.slice(before).some((e) => e.innerText.includes(words)); }",
                arg=[SELECTORS["chat_region"], text, before],
                timeout=_STEP_MS,
            )
        except PlaywrightError as error:
            raise MeetPageError(
                "Dot typed a message in the meeting's chat but could not see it appear there.",
                {
                    "url": self._page.url,
                    "looked_for": [SELECTORS["chat_open"], SELECTORS["chat_input"], SELECTORS["chat_region"]],
                    "text": json.dumps(text[:80], ensure_ascii=False),
                    "error": str(error),
                },
            ) from error

    async def _chat_count(self) -> int:
        """How many messages the chat shows now."""
        counted: object = await self._page.evaluate(
            "(sel) => Array.from(document.querySelectorAll(sel)).reduce((n, e) => n + e.children.length, 0)",
            SELECTORS["chat_region"],
        )
        return int(counted) if isinstance(counted, int) else 0

    async def leave(self) -> None:
        """Press Leave call."""
        try:
            await self._page.locator(SELECTORS["leave"]).first.click(timeout=_STEP_MS)
        except PlaywrightError as error:
            raise MeetPageError(
                "Dot found no Leave call button, so it may not be in the call.",
                {"url": self._page.url, "looked_for": [SELECTORS["leave"]], "error": str(error)},
            ) from error
