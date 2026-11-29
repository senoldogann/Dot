"""The values a login of the password manager filled into a page (item 493), or a login of Dot's own vault (item 621),
taken out of what the browser tools of the same chat give back: a page that shows a code it was given, a script's
value, an error that quotes a field. Every value is masked, a short one too: a three-digit PIN is a secret as a
password is, and a word it cuts is the lesser cost (item 2194)."""

from collections.abc import Iterable
from urllib.parse import unquote

from pydantic import JsonValue

from dotagent.core.errors import DotError, ForbiddenUrlError
from dotagent.core.secret_forms import mask_values

# What stands where a value was.
MASK: str = "[filled from your vault]"
# The shortest value masked: none. The values are the ones the owner's vault or password manager filled, not guesses, so
# a short one is a secret the page was given and not a word of the text; masking it may hide an ordinary word of the
# same spelling, which is the only cost (item 2194: a three-digit PIN went to the model in clear).
_MASKED_FROM_CHARS: int = 1
# How many times over the escapes of an address are read back, for a value escaped again and again.
_READ_BACK_TIMES: int = 3


def masked(text: str, values: Iterable[str], mask: str = MASK) -> str:
    """``text`` with each of ``values`` of a few characters or more replaced by ``mask`` (:data:`MASK` for a value of
    a vault), in each of the forms a page may write it in (:func:`dotagent.core.secret_forms.forms_of`), the longest
    first, so that a value inside another is masked with it."""
    return mask_values(text, values, mask, _MASKED_FROM_CHARS)


def _read_back(address: str) -> frozenset[str]:
    """``address`` as it is and with its escapes read back, up to :data:`_READ_BACK_TIMES` times over (an escape of
    an escape), as UTF-8 and as a page of Western European text writes them (Windows-1252, which browsers read Latin-1
    as), with ``+`` as a space and as itself."""
    readings: set[str] = {address}
    latest: set[str] = {address}
    for _ in range(_READ_BACK_TIMES):
        latest = {
            unquote(spelled, encoding=encoding, errors="replace")
            for reading in latest
            for spelled in (reading, reading.replace("+", " "))
            for encoding in ("utf-8", "cp1252")
        } - readings
        if not latest:
            break
        readings |= latest
    return frozenset(readings)


def in_address(address: str, values: Iterable[str]) -> bool:
    """Whether ``address`` carries one of ``values`` of a few characters or more: in any of the forms :func:`masked`
    knows, in the address as it is or once its escapes are read back. Reading them back finds a value as a form or a
    script escaped it, an escape left as it was, a byte of a Western European charset, or escapes of escapes, a few
    times over; a value a script changed otherwise is not found."""
    kept: tuple[str, ...] = tuple(values)
    return any(masked(reading, kept) != reading for reading in _read_back(address))


def masked_json(value: JsonValue, values: Iterable[str], mask: str = MASK) -> JsonValue:
    """``value`` with each of its strings masked as :func:`masked` masks text, its keys among them, all the way down."""
    kept: tuple[str, ...] = tuple(values)
    if isinstance(value, str):
        return masked(value, kept, mask)
    if isinstance(value, list):
        return [masked_json(item, kept, mask) for item in value]
    if isinstance(value, dict):
        return {masked(key, kept, mask): masked_json(item, kept, mask) for key, item in value.items()}
    return value


def mask_error(error: DotError, values: Iterable[str], mask: str = MASK) -> None:
    """Mask ``values`` in ``error``'s words and in its context, which the model reads as well (``str`` of the error),
    and in the address a refused one names."""
    kept: tuple[str, ...] = tuple(values)
    error.message = masked(error.message, kept, mask)
    error.context = {key: masked_json(item, kept, mask) for key, item in error.context.items()}
    if isinstance(error, ForbiddenUrlError):
        error.url = masked(error.url, kept, mask)
