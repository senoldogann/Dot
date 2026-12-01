"""The ports at which WebDriverAgent on the owner's iPhone answers (items 2343, 2345): its server (8100) and its picture
stream (9100), and the port of each address of ``[phone] wda_urls``. WebDriverAgent asks for no password, so only the
phone tools, with their handover and rules, may reach them: the sandbox of a run's processes and Dot's browser refuse
them at every host, as a phone answers at its Tailscale address, at the home network's and behind any name."""

from collections.abc import Sequence
from urllib.parse import urlsplit

DEFAULT_PHONE_PORTS: tuple[int, ...] = (8100, 9100)
_DEFAULT_SCHEME_PORTS: dict[str, int] = {"http": 80, "https": 443}


def phone_ports(wda_urls: Sequence[str]) -> tuple[int, ...]:
    """:data:`DEFAULT_PHONE_PORTS` and the port of each of ``wda_urls`` (its scheme's when it names none), sorted
    once each. An address that cannot be read adds nothing: ``[phone] wda_urls`` is checked as it loads."""
    found: set[int] = set(DEFAULT_PHONE_PORTS)
    for url in wda_urls:
        parts = urlsplit(url)
        try:
            port: int | None = parts.port
        except ValueError:
            continue
        found.add(port if port is not None else _DEFAULT_SCHEME_PORTS.get(parts.scheme, 80))
    return tuple(sorted(found))
