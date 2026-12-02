"""The ports at which WebDriverAgent on the owner's iPhone answers (items 2343, 2345): its server (8100) and its picture
stream (9100), and the port each address of ``[phone] wda_urls`` names. WebDriverAgent asks for no password, so only the
phone tools, with their handover and rules, may reach them: the sandbox of a run's processes and Dot's browser refuse
them at every host, as a phone answers at its Tailscale address, at the home network's and behind any name."""

from collections.abc import Sequence
from urllib.parse import urlsplit

DEFAULT_PHONE_PORTS: tuple[int, ...] = (8100, 9100)
# The web's own ports, which an address names when WebDriverAgent sits behind a proxy: never refused (item 2365).
WEB_PORTS: frozenset[int] = frozenset({80, 443})


def phone_ports(wda_urls: Sequence[str]) -> tuple[int, ...]:
    """:data:`DEFAULT_PHONE_PORTS` and the port each of ``wda_urls`` names, sorted once each. An address at the web's
    own ports (WebDriverAgent behind a proxy at 80 or 443), written with the port (``https://phone.example:443``) or
    without, adds none: refusing 80 or 443 would refuse the whole web to the browser, the web tools and a run's
    commands (item 2365). An address that cannot be read adds nothing: ``[phone] wda_urls`` is checked as it loads."""
    found: set[int] = set(DEFAULT_PHONE_PORTS)
    for url in wda_urls:
        try:
            port: int | None = urlsplit(url).port
        except ValueError:
            continue
        if port is not None and port not in WEB_PORTS:
            found.add(port)
    return tuple(sorted(found))
