"""The adapter over WebDriverAgent's HTTP API on the phone (the XCUITest runner app whose server listens on port 8100),
items 1196 and 2334.

One ``httpx.AsyncClient`` is reused for every request. The address that answers is found from ``[phone] wda_urls`` in
order and kept until it stops answering. Whether the server answers (``/status``), whether the phone is locked
(``/wda/locked``) and how it charges (``/wda/batteryInfo``) need no WebDriver session; the screen, the app in front and
every step on the phone use one, made on the first call that needs it, kept, and made again when WebDriverAgent says it
is gone.

A read that fails to get through is retried with backoff (a warning each time) and then raised. A request that acts on
the phone (a tap, keys, a button, an app opened) is sent once: one whose answer was lost may have landed, and sent again
it would tap or type twice, a message among them (the pre-push review of item 1196). What the phone answered goes to
the log, never into an error: a run reads these errors as Dot's own words, and an address on the home network may be
answered by another device. A locked phone answers whether it is locked, but WebDriverAgent can neither read its screen
nor act on it ("Not authorized for performing UI testing actions", seen on the owner's iPhone on 2026-11-15): such a
refusal is a :class:`PhoneLockedError`.
"""

import base64
import re
from collections.abc import Sequence
from typing import Literal

import httpx
from pydantic import JsonValue

from dotagent.core.errors import PhoneError, PhoneLockedError, PhoneUnreachableError
from dotagent.core.logs import get_logger
from dotagent.core.retry import RetryPolicy, retry_async
from dotagent.core.types import JsonObject
from dotagent.phone.types import PhoneProbe, SwipeDirection

log = get_logger(__name__)

_PROBE_TIMEOUT_S: float = 4.0
_BODY_CHARS: int = 600
_RETRY: RetryPolicy = RetryPolicy(attempts=3, base_delay_s=0.5, max_delay_s=4.0)
# What WebDriverAgent says of a locked phone: an app it cannot open there (FBSOpenApplicationErrorDomain's code 7) and
# a screen it may not read or touch. Another failure to open an app (one not installed) is not a lock.
_LOCKED: re.Pattern[str] = re.compile(
    r"FBSOpenApplicationErrorDomain(?:[^\n]{0,40}?)(?:Code=|error )7\b|Not authorized for performing UI testing"
)
_INVALID_SESSION: str = "invalid session id"
_TAP_PAUSE_MS: int = 60
_SWIPE_MS: int = 400
_SWIPE_SPAN: float = 0.4
# The requests that act on the phone: each is sent once (above).
_ACTING_PATHS: tuple[str, ...] = ("/actions", "/wda/keys", "/wda/pressButton", "/wda/apps/activate", "/wda/unlock")
# What /wda/batteryInfo's state means (UIDeviceBatteryState): charging, or full while on power.
_ON_POWER: frozenset[int] = frozenset({2, 3})

type Method = Literal["GET", "POST"]


def _is_retryable(error: Exception) -> bool:
    return isinstance(error, httpx.TransportError)


def acts_on_phone(method: Method, path: str) -> bool:
    """Whether a request acts on the phone, so that it is sent once: a POST to one of :data:`_ACTING_PATHS`."""
    return method == "POST" and path.endswith(_ACTING_PATHS)


def swipe_points(direction: SwipeDirection, width: int, height: int) -> tuple[int, int, int, int]:
    """The start and the end (x1, y1, x2, y2) of a swipe whose finger moves ``direction`` across a screen of
    ``width`` x ``height`` points, through its middle and over :data:`_SWIPE_SPAN` of its length."""
    cx, cy = width // 2, height // 2
    dx, dy = int(width * _SWIPE_SPAN), int(height * _SWIPE_SPAN)
    moves: dict[SwipeDirection, tuple[int, int, int, int]] = {
        "up": (cx, cy + dy, cx, cy - dy),
        "down": (cx, cy - dy, cx, cy + dy),
        "left": (cx + dx, cy, cx - dx, cy),
        "right": (cx - dx, cy, cx + dx, cy),
    }
    return moves[direction]


def _session_id_of(body: JsonValue) -> str | None:
    if not isinstance(body, dict):
        return None
    value: JsonValue = body.get("value")
    nested: JsonValue = value.get("sessionId") if isinstance(value, dict) else None
    top: JsonValue = body.get("sessionId")
    found: JsonValue = nested if isinstance(nested, str) else top
    return found if isinstance(found, str) else None


def _no_hint(error: Exception) -> float | None:
    return None


def _clip(text: str) -> str:
    return text if len(text) <= _BODY_CHARS else f"{text[:_BODY_CHARS]}…"


def _value_of(body: JsonValue) -> JsonValue:
    return body.get("value") if isinstance(body, dict) else None


class WdaClient:
    """WebDriverAgent as the daemon reaches it: ``urls`` in order, ``timeout_s`` for a request."""

    def __init__(self, urls: Sequence[str], timeout_s: float) -> None:
        self._urls: tuple[str, ...] = tuple(url.rstrip("/") for url in urls)
        self._http: httpx.AsyncClient = httpx.AsyncClient(timeout=timeout_s)
        self._base: str | None = None
        self._session: str | None = None

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _answers(self, url: str) -> bool:
        """Whether ``url`` answers ``/status`` with 200: one out of reach, or whose answer cannot be read, does not."""
        try:
            response: httpx.Response = await self._http.get(f"{url}/status", timeout=_PROBE_TIMEOUT_S)
        except httpx.TransportError:
            return False
        except httpx.HTTPError as error:
            log.warning("wda_status_unreadable", url=url, error=f"{type(error).__name__}: {error}")
            return False
        return response.status_code == 200

    async def find_base(self) -> str:
        """The first of the addresses that answers ``/status``, kept for the calls after it. Raises
        :class:`PhoneUnreachableError` when none does."""
        for url in self._urls:
            if await self._answers(url):
                if url != self._base:
                    self._session = None
                self._base = url
                return url
        self._base = None
        self._session = None
        raise PhoneUnreachableError("no address of WebDriverAgent on the phone answered", {"urls": list(self._urls)})

    async def _send(self, method: Method, url: str, body: JsonObject | None) -> httpx.Response:
        """One request: a read retried while it does not get through, a request that acts sent once (above); either
        that never got an answer is a :class:`PhoneUnreachableError`, and the address is looked for again next time."""

        async def once() -> httpx.Response:
            return await self._http.request(method, url, json=body)

        path: str = url.split("/", 3)[-1]
        try:
            if acts_on_phone(method, f"/{path}"):
                return await once()
            return await retry_async(once, _is_retryable, _no_hint, _RETRY, f"wda {method} /{path}")
        except httpx.TransportError as error:
            self._base = None
            self._session = None
            raise PhoneUnreachableError(
                "WebDriverAgent did not answer",
                {"method": method, "url": url, "error": f"{type(error).__name__}: {error}"},
            ) from error
        except httpx.HTTPError as error:
            log.warning("wda_unreadable", method=method, url=url, error=f"{type(error).__name__}: {error}")
            raise PhoneError(
                "WebDriverAgent's answer could not be read",
                {"method": method, "url": url, "error": f"{type(error).__name__}: {error}"},
            ) from error

    def _refused(self, method: Method, url: str, response: httpx.Response) -> PhoneError:
        """The error of an answer of 400 or more: a locked phone's, or a refusal; the body goes to the log only."""
        log.warning("wda_refused", method=method, url=url, status=response.status_code, body=_clip(response.text))
        context: dict[str, JsonValue] = {"method": method, "url": url, "status": response.status_code}
        if _LOCKED.search(response.text) is not None:
            return PhoneLockedError("the iPhone is locked: its screen can be neither read nor acted on", context)
        return PhoneError("WebDriverAgent refused the request (its answer is in the daemon's log)", context)

    def _parsed(self, method: Method, url: str, response: httpx.Response) -> JsonValue:
        if response.status_code >= 400:
            raise self._refused(method, url, response)
        try:
            parsed: JsonValue = response.json()
        except ValueError as error:
            log.warning("wda_not_json", method=method, url=url, status=response.status_code, body=_clip(response.text))
            raise PhoneError(
                "WebDriverAgent answered with something that is not JSON",
                {"method": method, "url": url, "status": response.status_code},
            ) from error
        return parsed

    async def _get(self, path: str) -> JsonValue:
        """``path`` read from the address that answers, with no session, as JSON."""
        base: str = self._base or await self.find_base()
        url: str = f"{base}{path}"
        return self._parsed("GET", url, await self._send("GET", url, None))

    async def _ensure_session(self, base: str) -> str:
        if self._session is not None:
            return self._session
        url: str = f"{base}/session"
        body: JsonObject = {"capabilities": {"alwaysMatch": {}}}
        created: str | None = _session_id_of(self._parsed("POST", url, await self._send("POST", url, body)))
        if created is None:
            raise PhoneError("WebDriverAgent opened no session", {"url": url})
        self._session = created
        return created

    async def _in_session(self, method: Method, path: str, body: JsonObject | None) -> JsonValue:
        """``path`` within the WebDriver session, made again once when WebDriverAgent says it is gone. A request that
        acts is not sent again after an answer of a session gone: that answer says it did not land."""
        base: str = self._base or await self.find_base()
        url: str = f"{base}/session/{await self._ensure_session(base)}{path}"
        response: httpx.Response = await self._send(method, url, body)
        if response.status_code >= 400 and _INVALID_SESSION in response.text:
            log.warning("wda_session_invalid", url=base, path=path)
            self._session = None
            url = f"{base}/session/{await self._ensure_session(base)}{path}"
            response = await self._send(method, url, body)
        return self._parsed(method, url, response)

    async def locked(self) -> bool:
        """Whether the phone is locked, as ``/wda/locked`` says with a true or a false."""
        value: JsonValue = _value_of(await self._get("/wda/locked"))
        if not isinstance(value, bool):
            log.warning("wda_locked_unclear", url=self._base, value=repr(value)[:_BODY_CHARS])
            raise PhoneError(
                "WebDriverAgent did not say whether the phone is locked",
                {"url": self._base, "kind": type(value).__name__},
            )
        return value

    async def probe(self) -> PhoneProbe:
        """Where the phone answers and whether it is locked: ``url`` is ``None`` when no address answers, and ``locked``
        is ``None`` too when the address that answers does not say (a refusal, an answer that is no JSON or neither a
        true nor a false, each logged with what came where it was read)."""
        try:
            base: str = await self.find_base()
        except PhoneUnreachableError:
            return PhoneProbe(url=None, locked=None)
        try:
            return PhoneProbe(url=base, locked=await self.locked())
        except PhoneUnreachableError:
            return PhoneProbe(url=None, locked=None)
        except PhoneError as error:
            log.info("phone_lock_state_unclear", url=base, error=str(error))
            return PhoneProbe(url=base, locked=None)

    async def on_power(self) -> bool:
        """Whether the phone is charging or full on its charger, as ``/wda/batteryInfo`` says."""
        value: JsonValue = _value_of(await self._get("/wda/batteryInfo"))
        state: JsonValue = value.get("state") if isinstance(value, dict) else None
        if not isinstance(state, int):
            raise PhoneError("WebDriverAgent did not say how the phone charges", {"url": self._base})
        return state in _ON_POWER

    async def active_app(self) -> tuple[str | None, str]:
        """The bundle id and the name of the app in front."""
        value: JsonValue = _value_of(await self._in_session("GET", "/wda/activeAppInfo", None))
        if not isinstance(value, dict):
            raise PhoneError("WebDriverAgent gave no app in front", {"url": self._base})
        bundle: JsonValue = value.get("bundleId")
        name: JsonValue = value.get("name")
        return (bundle if isinstance(bundle, str) else None), (name if isinstance(name, str) else "")

    async def source(self) -> str:
        value: JsonValue = _value_of(await self._in_session("GET", "/source", None))
        if not isinstance(value, str):
            raise PhoneError("WebDriverAgent gave no screen source", {"url": self._base})
        return value

    async def screenshot(self) -> bytes:
        value: JsonValue = _value_of(await self._in_session("GET", "/screenshot", None))
        if not isinstance(value, str):
            raise PhoneError("WebDriverAgent gave no screenshot", {"url": self._base})
        return base64.b64decode(value)

    async def _touch(self, moves: list[JsonValue]) -> None:
        body: JsonObject = {
            "actions": [{"type": "pointer", "id": "finger1", "parameters": {"pointerType": "touch"}, "actions": moves}]
        }
        await self._in_session("POST", "/actions", body)

    async def tap(self, x: int, y: int) -> None:
        await self._touch(
            [
                {"type": "pointerMove", "duration": 0, "x": x, "y": y},
                {"type": "pointerDown", "button": 0},
                {"type": "pause", "duration": _TAP_PAUSE_MS},
                {"type": "pointerUp", "button": 0},
            ]
        )

    async def swipe(self, direction: SwipeDirection, width: int, height: int) -> None:
        x1, y1, x2, y2 = swipe_points(direction, width, height)
        await self._touch(
            [
                {"type": "pointerMove", "duration": 0, "x": x1, "y": y1},
                {"type": "pointerDown", "button": 0},
                {"type": "pointerMove", "duration": _SWIPE_MS, "x": x2, "y": y2},
                {"type": "pointerUp", "button": 0},
            ]
        )

    async def type_text(self, text: str) -> None:
        await self._in_session("POST", "/wda/keys", {"value": list(text)})

    async def press_home(self) -> None:
        await self._in_session("POST", "/wda/pressButton", {"name": "home"})

    async def activate(self, bundle: str) -> None:
        await self._in_session("POST", "/wda/apps/activate", {"bundleId": bundle})

    async def unlock(self) -> None:
        """Go past the lock screen: WebDriverAgent wakes the screen and swipes up, which opens a phone that Face ID has
        unlocked and leaves one that needs its passcode on the lock screen."""
        base: str = self._base or await self.find_base()
        url: str = f"{base}/wda/unlock"
        self._parsed("POST", url, await self._send("POST", url, None))
