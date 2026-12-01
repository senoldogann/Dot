"""The domain a host belongs to, by the Public Suffix List (item 2318): ``apple.com`` for ``idmsa.apple.com`` and
``appstoreconnect.apple.com``, ``example.co.uk`` for ``shop.example.co.uk``, and ``alice.github.io`` for
``alice.github.io``. GitHub Pages, Heroku and the like let anyone have a name under their domain, and the list names
those domains as suffixes, so two of their sites never count as one domain.

``public_suffix_list.dat`` is the list as https://publicsuffix.org/list/public_suffix_list.dat serves it (Mozilla
Public License 2.0, its notice at its top), unchanged, taken at commit ``38e0f384d199f2c98b7417f699adfbe1df144e49`` of
github.com/publicsuffix/list (2026-11-30). To bring it up to date, download that address over this file. Both of its
parts count, the registries' (ICANN) and the companies' (PRIVATE), as browsers and password managers read it."""

import ipaddress
from dataclasses import dataclass
from functools import cache
from importlib import resources

_FILE: str = "public_suffix_list.dat"


@dataclass(frozen=True)
class SuffixRules:
    """The list's rules, each as its labels joined by dots: plain (``com``, ``github.io``), wildcard (``*.ck``,
    kept here as ``ck``) and exception (``!www.ck``, kept as ``www.ck``)."""

    plain: frozenset[str]
    wildcard: frozenset[str]
    exception: frozenset[str]


def parse_rules(text: str) -> SuffixRules:
    """The rules of a list written as publicsuffix.org writes it: one rule a line, its first word; ``//`` comments and
    blank lines skipped; names in lower case (the list writes non-ASCII names in Unicode, read here in their ASCII form,
    as a browser's address writes a host)."""
    plain: set[str] = set()
    wildcard: set[str] = set()
    exception: set[str] = set()
    for line in text.splitlines():
        words: list[str] = line.split()
        if not words or words[0].startswith("//"):
            continue
        rule: str = _ascii(words[0].lower())
        if rule.startswith("!"):
            exception.add(rule[1:])
        elif rule.startswith("*."):
            wildcard.add(rule[2:])
        else:
            plain.add(rule)
    return SuffixRules(plain=frozenset(plain), wildcard=frozenset(wildcard), exception=frozenset(exception))


def _ascii(name: str) -> str:
    """``name`` with each label in its ASCII form (``xn--…``); a label Python's codec cannot write stays as it is."""
    labels: list[str] = []
    for label in name.split("."):
        try:
            labels.append(label.encode("idna").decode("ascii") if not label.isascii() else label)
        except UnicodeError:
            labels.append(label)
    return ".".join(labels)


@cache
def _rules() -> SuffixRules:
    return parse_rules(resources.files("dotagent.vault").joinpath(_FILE).read_text(encoding="utf-8"))


def registrable_domain_in(host: str, rules: SuffixRules) -> str | None:
    """The domain ``host`` belongs to under ``rules``: its public suffix and the one label before it, by the list's
    algorithm (the longest matching rule wins, an exception before all, a host no rule matches has the suffix ``*``).
    ``None`` for an address, a host that is a public suffix itself (``com``, ``github.io``), and a host with an empty
    label."""
    name: str = host.lower().rstrip(".")
    try:
        ipaddress.ip_address(name.strip("[]"))
    except ValueError:
        pass
    else:
        return None
    labels: list[str] = name.split(".")
    if any(label == "" for label in labels):
        return None
    suffix_size: int = 1
    for start in range(len(labels)):
        candidate: str = ".".join(labels[start:])
        if candidate in rules.exception:
            # An exception names a registrable domain: its suffix is the rule less its first label.
            suffix_size = len(labels) - start - 1
            break
        size: int = len(labels) - start
        if candidate in rules.plain:
            suffix_size = max(suffix_size, size)
        if start > 0 and candidate in rules.wildcard:
            suffix_size = max(suffix_size, size + 1)
    if len(labels) <= suffix_size:
        return None
    return ".".join(labels[len(labels) - suffix_size - 1 :])


def registrable_domain(host: str) -> str | None:
    """The domain ``host`` belongs to by the bundled Public Suffix List (:func:`registrable_domain_in`)."""
    return registrable_domain_in(host, _rules())
