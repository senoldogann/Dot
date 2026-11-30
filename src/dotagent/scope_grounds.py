"""What a scope a run registers must stand on (item 2215, docs/recon.md): pure checks of a host it names.

A run that tests a bug bounty program registers the program's scope with ``scope_add``; a host in a scope is one the
port scan and ``security_scan`` run on. So a host a run adds must come from somewhere that may say it can be tested: the
owner's own words in the run, or the program's published scope page the run read — a page of a bug bounty platform, or
one served from the host itself or a name above it. Some hosts are never added, whoever names them: an address that is
not public, a name only a local network knows, a bare public suffix, and this Mac itself.

Everything here is pure: the tool reads the run's words, its kept page and the Mac's names, and passes them in.
"""

import ipaddress
import re
from collections.abc import Iterable
from functools import cache

# The labels a country's registry puts under its own name for others to register under (``co.uk``, ``com.au``): a name
# of two labels whose first is one of these and whose second is a country's two letters is a public suffix, not a site.
_SECOND_LEVEL: frozenset[str] = frozenset(
    {"ac", "co", "com", "edu", "go", "gob", "gov", "mil", "ne", "net", "nic", "or", "org"}
)
# The names that only a local network or no network at all knows (RFC 6761, RFC 6762, RFC 8375, RFC 7686, and the
# suffixes home routers and companies hand out): never a program's host.
_LOCAL_SUFFIXES: tuple[str, ...] = (
    "localhost",
    "local",
    "internal",
    "lan",
    "home",
    "home.arpa",
    "arpa",
    "test",
    "invalid",
    "onion",
    "localdomain",
    "intranet",
    "corp",
)


def normal_host(text: str) -> str:
    """``text`` as a scope holds a name: lower case, no trailing dot, and a leading ``*.`` dropped, since a name in a
    scope covers its subdomains (``*.example.com`` is written ``example.com``)."""
    name: str = text.strip().lower().rstrip(".")
    return name.removeprefix("*.")


def _labels(host: str) -> list[str]:
    return [label for label in host.split(".") if label]


def is_public_suffix(host: str) -> bool:
    """Whether ``host`` is a bare top-level name or a country's registry suffix of the common shape (``com``,
    ``co.uk``): a scope of one would cover every site under it. This is no Public Suffix List: a hosting domain
    (``github.io``) passes here, and only a page of that very name, a platform's page or the owner's words could
    ground it (:func:`page_speaks_for`)."""
    labels: list[str] = _labels(host)
    if len(labels) <= 1:
        return True
    return len(labels) == 2 and labels[0] in _SECOND_LEVEL and len(labels[1]) == 2


def registrable_label(host: str) -> str | None:
    """The label a site goes by before its public suffix (``nettiauto`` for ``www.nettiauto.com``, ``acme`` for
    ``acme.co.uk``), or ``None`` when it has none (``com``, an address): the name the owner and a program's page write
    for a site when they leave the suffix out. This is no Public Suffix List: the label is the one right before the
    rest of the host :func:`is_public_suffix` first calls a suffix."""
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        return None
    labels: list[str] = _labels(host)
    for index, label in enumerate(labels[:-1]):
        if is_public_suffix(".".join(labels[index + 1 :])):
            return label
    return None


def registrable_suffix(host: str) -> str | None:
    """The public suffix ``host`` goes by (``com`` for ``www.nettiauto.com``, ``co.uk`` for ``acme.co.uk``), or ``None``
    when it has none (``com`` itself, an address): the rest of the name :func:`registrable_label` finds the label
    before."""
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        return None
    labels: list[str] = _labels(host)
    for index in range(len(labels) - 1):
        rest: str = ".".join(labels[index + 1 :])
        if is_public_suffix(rest):
            return rest
    return None


def refusal_of(host: str, own_names: Iterable[str]) -> str | None:
    """Why ``host`` is never added to a scope, or ``None`` when it may be: an address that is not public (private,
    loopback, link-local, shared, reserved, multicast), a name only a local network knows, a bare public suffix, or one
    of ``own_names``, the names of this Mac."""
    try:
        address: ipaddress.IPv4Address | ipaddress.IPv6Address = ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if not address.is_global:
            return f"{host} is not a public address (private, loopback, link-local, shared or reserved)"
        return None
    if host in {name.strip().lower().rstrip(".") for name in own_names if name.strip()}:
        return f"{host} is this Mac"
    for suffix in _LOCAL_SUFFIXES:
        if host == suffix or host.endswith(f".{suffix}"):
            return f"{host} is a name only a local network knows (.{suffix})"
    if is_public_suffix(host):
        return f"{host} is a public suffix, not a site: a scope of it would cover every site under it"
    return None


@cache
def _whole_name(host: str) -> re.Pattern[str]:
    # The name stands alone or as ``*.name``: no letter, digit, hyphen or dot right before it (``api.example.com`` does
    # not name ``example.com``), and no label right after it (``example.com.evil.net`` does not either). A dot that
    # ends a sentence is allowed.
    return re.compile(rf"(?<![a-z0-9.\-_])(?:\*\.)?{re.escape(host)}(?![a-z0-9\-_]|\.[a-z0-9])")


def grounded_in(host: str, text: str, *, by_label: bool = False) -> bool:
    """Whether ``text`` names ``host``: as a whole name, bare or as ``*.host``, in any letter case — and, when
    ``by_label`` is set for the owner's own words, also by the label the site goes by before its public suffix
    (``nettiauto`` for ``nettiauto.com``). A name that is only part of a longer one names nothing: ``notacme`` and
    ``acme.com.evil.net`` do not name ``acme.com``.

    A page keeps to whole names, ``by_label`` unset: a page that only mentions the brand may be a competitor's, or say
    the site is out of scope, and neither may put the host in a scope."""
    lowered: str = text.lower()
    if _whole_name(host).search(lowered) is not None:
        return True
    if not by_label:
        return False
    label: str | None = registrable_label(host)
    return label is not None and _whole_name(label).search(lowered) is not None


def page_speaks_for(page_host: str, host: str, platforms: Iterable[str]) -> bool:
    """Whether a page served from ``page_host`` may say ``host`` can be tested: it is on a bug bounty platform of
    ``platforms`` (or a subdomain of one), or ``host`` is the page's own host or a name under it (``acme.com/security``
    for ``api.acme.com``). Never a sibling or a parent of the page's host: on shared hosting (``x.github.io``,
    ``bucket.s3.amazonaws.com``) a page speaks for its own tenant alone, and an address page for that address alone. A
    page of any other site is a target's own output, which never widens a scope."""
    page: str = page_host.strip().lower().rstrip(".")
    if any(page == platform or page.endswith(f".{platform}") for platform in platforms):
        return True
    return host == page or host.endswith(f".{page}")
