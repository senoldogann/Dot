"""The scopes the owner may test (item 1888, docs/recon.md): a bug bounty program's hosts, in one file of their own.

``scopes.toml`` in Dot's home is the one place a scope is written, and it is Dot that writes it — ``dotx scope add``,
``dotx scope remove``, or a run that read the program's published scope and registered it. Recon and security_scan
never ask who owns a host: they ask which scope covers it, and this store answers with the program and its rules.

The file is read on every call by its stamp, so a scope added in one run holds for the next one without a restart:

```toml
[[scopes]]
program = "Bugcrowd · Klaviyo"
hosts = ["a.klaviyo.com", "klaviyo.com"]
url = "https://bugcrowd.com/engagements/klaviyo-og"
note = "no scanners; 5 req/s"
```
"""

import fcntl
import os
import tomllib
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date
from fnmatch import fnmatchcase
from pathlib import Path
from urllib.parse import unquote, urlsplit

from pydantic import ValidationError

from dotagent.config import ReconAuthority, ReconConfig, ReconScope
from dotagent.core.errors import ConfigError, HopRefused
from dotagent.core.files import write_whole
from dotagent.core.logs import get_logger
from dotagent.core.paths import dot_home
from dotagent.core.types import FrozenModel
from dotagent.web.limits import Requests
from dotagent.web.types import HopCheck

log = get_logger(__name__)


class ScopesFileError(ConfigError):
    """``scopes.toml`` cannot be read as scopes: it is not TOML, or an entry in it is not a valid scope. The message
    names the file and what is wrong, so the owner can fix the line or run ``dotx scope add`` again."""


_HEADER: str = (
    "# The programs and engagements the owner may test (item 1888, docs/recon.md).\n"
    "# Written by `dotx scope add` and `dotx scope remove`; a host in a scope is treated as an owned host.\n"
    "\n"
)

# The scopes of the file last read, by the file, its stamp and its size: reading it for every tool call is cheap and a
# write from another process lands on the next call.
_read: dict[tuple[str, float, int], tuple[ReconScope, ...]] = {}


def host_of(target: str) -> str:
    """The bare host of what was typed, as ``dotx scope check`` and a run's ``scope_check`` read it (item 2395): a
    URL's host, or the name itself, in lower case and without the trailing dot. Empty when nothing is left."""
    text: str = target.strip()
    try:
        host: str | None = urlsplit(text if "://" in text else f"//{text}").hostname
    except ValueError:
        host = None
    return (host or text).strip().lower().rstrip(".")


def scopes_path() -> Path:
    """The file the scopes are kept in: ``scopes.toml`` in Dot's home."""
    return dot_home() / "scopes.toml"


@contextmanager
def _changing(path: Path | None) -> Iterator[None]:
    """Hold the lock of the scopes file at ``path`` (or at :func:`scopes_path`) while it is read, changed and written:
    two runs adding at once, or an add during the chat's Remove, would otherwise each write over the other's change."""
    file: Path = path if path is not None else scopes_path()
    file.parent.mkdir(parents=True, exist_ok=True)
    descriptor: int = os.open(file.with_name(f"{file.name}.lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def _parsed(text: str, file: Path) -> tuple[ReconScope, ...]:
    """The scopes ``text``, the contents of ``file``, holds; :class:`ScopesFileError` naming ``file`` when it is not
    TOML or an entry is not a valid scope."""
    try:
        raw: dict[str, object] = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ScopesFileError(
            f"{file} is not valid TOML ({exc}); fix the line or remove the file", {"file": str(file)}
        ) from exc
    items: object = raw.get("scopes", [])
    if not isinstance(items, list):
        raise ScopesFileError(
            f"{file}: 'scopes' must be a list of [[scopes]] tables, found {type(items).__name__}", {"file": str(file)}
        )
    entries: list[ReconScope] = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ScopesFileError(f"{file}: scope {index} is not a [[scopes]] table", {"file": str(file)})
        hosts: object = item.get("hosts", [])
        if not isinstance(hosts, list):
            raise ScopesFileError(f"{file}: scope {index} has 'hosts' that is not a list", {"file": str(file)})
        exclude: object = item.get("exclude", [])
        if not isinstance(exclude, list):
            raise ScopesFileError(f"{file}: scope {index} has 'exclude' that is not a list", {"file": str(file)})
        try:
            entries.append(
                ReconScope(
                    program=item.get("program"),
                    hosts=tuple(str(host) for host in hosts),
                    url=item.get("url", ""),
                    note=item.get("note", ""),
                    source_run=item.get("source_run", ""),
                    rate_limit_rps=item.get("rate_limit_rps", 0.0),
                    exclude=tuple(str(entry) for entry in exclude),
                    expires=item.get("expires", ""),
                )
            )
        except ValidationError as exc:
            raise ScopesFileError(f"{file}: scope {index} is not a valid scope: {exc}", {"file": str(file)}) from exc
    return tuple(entries)


def load_scopes(path: Path | None = None) -> tuple[ReconScope, ...]:
    """The scopes held in ``path`` (or in :func:`scopes_path`), in the order they were added; empty when the file is
    not there yet."""
    file: Path = path if path is not None else scopes_path()
    try:
        stamp = file.stat()
    except FileNotFoundError:
        return ()
    except OSError as exc:
        raise ScopesFileError(f"{file} cannot be read ({exc})", {"file": str(file)}) from exc
    key: tuple[str, float, int] = (str(file), stamp.st_mtime, stamp.st_size)
    held: tuple[ReconScope, ...] | None = _read.get(key)
    if held is not None:
        return held
    try:
        text: str = file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ScopesFileError(f"{file} cannot be read as UTF-8 text ({exc})", {"file": str(file)}) from exc
    value: tuple[ReconScope, ...] = _parsed(text, file)
    _read.clear()
    _read[key] = value
    return value


# The escapes a TOML basic string has for the characters it cannot hold as they are.
_ESCAPES: dict[str, str] = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t", "\b": "\\b", "\f": "\\f"}


def _quoted(text: str) -> str:
    """``text`` as a TOML basic string: a backslash, a quote and every control character escaped, so that a program's
    rules of several lines are read back as they were written."""
    escaped: str = "".join(
        _ESCAPES.get(
            character, f"\\u{ord(character):04X}" if ord(character) < 0x20 or ord(character) == 0x7F else character
        )
        for character in text
    )
    return f'"{escaped}"'


def save_scopes(scopes: tuple[ReconScope, ...], path: Path | None = None) -> Path:
    """Write ``scopes`` as the whole file at ``path`` (or at :func:`scopes_path`), and answer the file written."""
    file: Path = path if path is not None else scopes_path()
    lines: list[str] = [_HEADER]
    for scope in scopes:
        lines.append("[[scopes]]\n")
        lines.append(f"program = {_quoted(scope.program)}\n")
        hosts: str = ", ".join(_quoted(host) for host in scope.hosts)
        lines.append(f"hosts = [{hosts}]\n")
        if scope.url:
            lines.append(f"url = {_quoted(scope.url)}\n")
        if scope.note:
            lines.append(f"note = {_quoted(scope.note)}\n")
        if scope.rate_limit_rps:
            lines.append(f"rate_limit_rps = {scope.rate_limit_rps:g}\n")
        if scope.exclude:
            lines.append(f"exclude = [{', '.join(_quoted(entry) for entry in scope.exclude)}]\n")
        if scope.expires:
            lines.append(f"expires = {_quoted(scope.expires)}\n")
        if scope.source_run:
            lines.append(f"source_run = {_quoted(scope.source_run)}\n")
        lines.append("\n")
    text: str = "".join(lines)
    # The text is read back before it replaces the file, so that a scope reported added is one the gate can read and a
    # text that would not be leaves the scopes held as they were.
    if _parsed(text, file) != scopes:
        raise ScopesFileError(
            f"{file} would not read back as the scopes given; nothing was written", {"file": str(file)}
        )
    file.parent.mkdir(parents=True, exist_ok=True)
    write_whole(file, text)
    return file


def add_scope(
    program: str,
    hosts: tuple[str, ...],
    url: str = "",
    note: str = "",
    path: Path | None = None,
    *,
    rate_limit_rps: float = 0.0,
    exclude: tuple[str, ...] = (),
    expires: str = "",
) -> tuple[ReconScope, bool]:
    """Add the scope of ``program``, or replace the one the file holds for it; answer it and whether it replaced one.

    The hosts are written the one way a scope holds them (a bare name, no wildcard, port, scheme or path), and a name
    covers its subdomains. A program added without hosts is still written: the rules and the program page are worth
    keeping, and its hosts come with the next ``add``."""
    entry = ReconScope(
        program=program.strip(),
        hosts=hosts,
        url=url.strip(),
        note=note.strip(),
        rate_limit_rps=rate_limit_rps,
        exclude=exclude,
        expires=expires,
    )
    with _changing(path):
        held: list[ReconScope] = list(load_scopes(path))
        for index, scope in enumerate(held):
            if scope.program.strip().casefold() == entry.program.casefold():
                held[index] = entry
                save_scopes(tuple(held), path)
                return entry, True
        held.append(entry)
        save_scopes(tuple(held), path)
        return entry, False


class Merged(FrozenModel):
    """What :func:`merge_scope` did: the scope as it now stands, the hosts it did not hold before, and whether the
    program was new."""

    scope: ReconScope
    added: tuple[str, ...]
    created: bool
    # The run that had written the held scope before this join ("" when the owner did, or the program is new): its
    # program, page and rules are that run's words to the caller.
    earlier_run: str


def merged(held: tuple[ReconScope, ...], entry: ReconScope) -> tuple[tuple[ReconScope, ...], Merged]:
    """``held`` with ``entry``'s hosts joined to the scope of its program (made when there is none), and what changed.
    A scope already held keeps its hosts, its page and its rules (the owner's, or the first run's): ``entry``'s fill
    them only where they are empty, so a later run cannot quietly loosen the rules every report quotes; ``source_run``
    becomes ``entry``'s when it added a host."""
    wanted: str = entry.program.strip().casefold()
    for index, scope in enumerate(held):
        if scope.program.strip().casefold() != wanted:
            continue
        added: tuple[str, ...] = tuple(host for host in entry.hosts if host not in scope.hosts)
        joined: ReconScope = ReconScope(
            program=scope.program,
            hosts=(*scope.hosts, *added),
            url=scope.url or entry.url,
            note=scope.note or entry.note,
            # A later add fills a rule that is empty and never moves one: an end date is not stretched by a run that
            # adds a host (item 2398), and a limit already written stands.
            rate_limit_rps=scope.rate_limit_rps or entry.rate_limit_rps,
            exclude=scope.exclude or entry.exclude,
            expires=scope.expires or entry.expires,
            source_run=(entry.source_run or scope.source_run) if added else scope.source_run,
        )
        kept: tuple[ReconScope, ...] = (*held[:index], joined, *held[index + 1 :])
        return kept, Merged(scope=joined, added=added, created=False, earlier_run=scope.source_run)
    return (*held, entry), Merged(scope=entry, added=entry.hosts, created=True, earlier_run="")


def merge_scope(entry: ReconScope, path: Path | None = None) -> Merged:
    """Join ``entry`` to the scopes of the file at ``path`` (or at :func:`scopes_path`), as :func:`merged` does, and
    write the file when something changed (item 2215: ``scope_add``)."""
    with _changing(path):
        held: tuple[ReconScope, ...] = load_scopes(path)
        kept, change = merged(held, entry)
        if kept != held:
            save_scopes(kept, path)
        return change


class Removed(FrozenModel):
    """What :func:`remove_hosts` took out of a program's scope, and whether the scope is still held."""

    removed: tuple[str, ...]
    scope_left: bool


def without_hosts(
    held: tuple[ReconScope, ...], program: str, hosts: tuple[str, ...]
) -> tuple[tuple[ReconScope, ...], Removed]:
    """``held`` with ``hosts`` taken out of the scope of ``program`` (item 2215: Remove on the chat's line of a
    ``scope_add``); a scope left with no host goes with them, as one that covers nothing. The hosts the scope did not
    hold are not named as removed."""
    wanted: str = program.strip().casefold()
    kept: list[ReconScope] = []
    removed: tuple[str, ...] = ()
    left: bool = False
    for scope in held:
        if scope.program.strip().casefold() != wanted:
            kept.append(scope)
            continue
        removed = tuple(host for host in scope.hosts if host in hosts)
        remaining: tuple[str, ...] = tuple(host for host in scope.hosts if host not in hosts)
        if remaining:
            kept.append(scope.model_copy(update={"hosts": remaining}))
            left = True
    return tuple(kept), Removed(removed=removed, scope_left=left)


def remove_hosts(program: str, hosts: tuple[str, ...], path: Path | None = None) -> Removed:
    """Take ``hosts`` out of the scope of ``program`` in the file at ``path`` (or at :func:`scopes_path`), as
    :func:`without_hosts` does, and write the file when something changed."""
    with _changing(path):
        held: tuple[ReconScope, ...] = load_scopes(path)
        kept, change = without_hosts(held, program, hosts)
        if kept != held:
            save_scopes(kept, path)
        return change


class RunsAddScopes:
    """Whether runs are offered ``scope_add`` now (``[recon] runs_add_scopes``, item 2219): read as each run starts, and
    switched by the owner in Settings while the daemon runs, so the next run sees it without a restart."""

    def __init__(self, on: bool) -> None:
        self._on: bool = on

    @property
    def on(self) -> bool:
        return self._on

    def switch(self, on: bool) -> None:
        self._on = on


def remove_scope(program: str, path: Path | None = None) -> bool:
    """Remove the scope of ``program`` from the file; answer whether one was there."""
    wanted: str = program.strip().casefold()
    with _changing(path):
        held: list[ReconScope] = list(load_scopes(path))
        kept: list[ReconScope] = [scope for scope in held if scope.program.strip().casefold() != wanted]
        if len(kept) == len(held):
            return False
        save_scopes(tuple(kept), path)
        return True


def authorising_if_readable(host: str, recon: ReconConfig) -> ReconAuthority | None:
    """:func:`authorising`, where a scope only adds context to work that does not depend on it (item 1889: the grounds
    of a refusal, the model a security task starts on): a ``scopes.toml`` that cannot be read covers no host there,
    and the warning names the file and what is wrong. The port scan and ``security_scan`` call :func:`authorising`
    and stop on it."""
    try:
        return authorising(host, recon)
    except ScopesFileError as error:
        log.warning("scopes_unreadable", host=host, error=error.message, context=error.context)
        return None


def authorising(host: str, recon: ReconConfig, today: date | None = None) -> ReconAuthority | None:
    """Who allows a test of ``host``: the owner's own list first, then a scope of the config file, then a scope of the
    store, with the program's name and the rules it wrote — which the tools apply: the rate limit, the exclusions and
    the end date (item 2398). A scope whose last day passed covers nothing. ``None`` when nothing covers it;
    :class:`ScopesFileError` when the store cannot be read."""
    found: ReconAuthority | None = recon.authorising(host, today)
    if found is not None:
        return found
    wanted: str = host.strip().lower().rstrip(".")
    day: date = today if today is not None else date.today()
    for scope in load_scopes():
        if not scope.active(day):
            continue
        if any(wanted == entry or wanted.endswith(f".{entry}") for entry in scope.hosts):
            return authority_of(scope)
    return None


def ended(host: str, recon: ReconConfig, today: date | None = None) -> ReconScope | None:
    """The scope whose last day passed and which would otherwise cover ``host`` (item 2398), so that a refusal can
    say the allowance ended rather than that no program names the host."""
    wanted: str = host.strip().lower().rstrip(".")
    day: date = today if today is not None else date.today()
    held: tuple[ReconScope, ...] = (*recon.scopes, *load_scopes())
    for scope in held:
        if scope.active(day):
            continue
        if any(wanted == entry or wanted.endswith(f".{entry}") for entry in scope.hosts):
            return scope
    return None


def ended_for(
    program: str, hosts: Sequence[str], recon: ReconConfig, today: date | None = None
) -> tuple[ReconScope, ...]:
    """The scopes whose last day passed that a run's ``scope_add`` of ``program`` and ``hosts`` would join or go around
    (item 2398): the program's own by its name, and any that holds one of the hosts. Only the owner extends an
    allowance, so a run's add of either is refused: a run joining an ended scope would change nothing, and one naming
    the program differently would stretch the end date under another name."""
    wanted: str = program.strip().casefold()
    day: date = today if today is not None else date.today()
    found: list[ReconScope] = [
        scope
        for scope in (*recon.scopes, *load_scopes())
        if not scope.active(day) and scope.program.strip().casefold() == wanted
    ]
    for host in hosts:
        scope: ReconScope | None = ended(host, recon, day)
        if scope is not None:
            found.append(scope)
    return tuple(dict.fromkeys(found))


def covering(host: str, recon: ReconConfig, today: date | None = None) -> ReconScope | None:
    """The scope that covers ``host`` today, as an evidence bundle quotes it (item 2399): its program, its hosts and the
    rules it wrote. ``None`` for a host of the owner's own list, which the gate allows without a scope."""
    wanted: str = host.strip().lower().rstrip(".")
    # The gate reads the owner's list first: a host on it was allowed by the owner, whatever program also names it.
    if any(wanted == entry or wanted.endswith(f".{entry}") for entry in recon.owned_hosts):
        return None
    day: date = today if today is not None else date.today()
    for scope in (*recon.scopes, *load_scopes()):
        if scope.active(day) and any(wanted == entry or wanted.endswith(f".{entry}") for entry in scope.hosts):
            return scope
    return None


def authority_of(scope: ReconScope) -> ReconAuthority:
    """``scope`` as the tools read it: its program, the rules it wrote and the page they came from (item 2398)."""
    return ReconAuthority(
        program=scope.program,
        note=scope.note,
        rate_limit_rps=scope.rate_limit_rps,
        exclude=scope.exclude,
        expires=scope.expires,
        url=scope.url,
        source_run=scope.source_run,
    )


def rate_limit_of(authority: ReconAuthority | None, recon: ReconConfig) -> float:
    """The requests a second one host may answer (item 2398): the scope's own rule when it writes one, else the
    default of ``[recon] rate_limit_rps``, else ``0.0`` for no pause."""
    if authority is not None and authority.rate_limit_rps > 0:
        return authority.rate_limit_rps
    return recon.rate_limit_rps


def normal_path(path: str) -> str:
    """``path`` the one way an exclusion is matched against (item 2398): percent-decoded, a segment's ``;params``
    dropped, empty and ``.`` segments gone and ``..`` resolved, in lower case. ``/%61dmin``, ``//admin``,
    ``/admin;jsessionid=x`` and ``/Admin`` are all ``/admin``, so no other spelling of a path goes around a rule."""
    text: str = path
    # Decoded until it stops changing, a few times at most: ``%2561`` is ``%61`` once decoded, and ``a`` twice.
    for _ in range(3):
        decoded: str = unquote(text)
        if decoded == text:
            break
        text = decoded
    segments: list[str] = []
    for segment in text.split("/"):
        name: str = segment.split(";", 1)[0]
        if name in {"", "."}:
            continue
        if name == "..":
            if segments:
                segments.pop()
            continue
        segments.append(name)
    return "/" + "/".join(segments).casefold()


def excluded_by(host: str, path: str, exclude: Sequence[str]) -> str | None:
    """The rule of ``exclude`` that puts ``host`` or ``path`` out of bounds (item 2398), or ``None``. An entry with no
    ``/`` in it names a host, a name covering its subdomains and ``*.name`` as written; an entry with a ``/`` names a
    path, matched whole or, for a prefix such as ``/admin``, as the start of the path asked for. Both sides are
    compared in lower case, and the path as :func:`normal_path` reads it."""
    wanted_host: str = host.casefold().rstrip(".")
    wanted_path: str = normal_path(path)
    for entry in exclude:
        rule: str = entry.casefold()
        if "/" not in rule:
            if fnmatchcase(wanted_host, rule) or wanted_host == rule or wanted_host.endswith(f".{rule}"):
                return entry
            continue
        if fnmatchcase(wanted_path, rule) or fnmatchcase(f"{wanted_path}/", rule):
            return entry
        if not any(character in rule for character in "*?["):
            prefix: str = normal_path(rule)
            if wanted_path == prefix or wanted_path.startswith(f"{prefix.rstrip('/')}/"):
                return entry
    return None


def hop_refusal(authority: ReconAuthority, host: str, path: str, recon: ReconConfig, today: date) -> str | None:
    """Why a request of a scan allowed by ``authority`` may not go to ``host`` and ``path`` (item 2398), or ``None``.
    It holds for every request the scan sends, a redirect's target as much as the address it asked for: the host must
    be allowed on ``today`` by that same allowance, not another program's and not one whose last day passed, and the
    program's exclusions must leave the host and the path alone. :class:`ScopesFileError` when the store cannot be
    read."""
    allowed_by: str = authority.program if authority.program is not None else "the owner's [recon] owned_hosts"
    now: ReconAuthority | None = authorising(host, recon, today)
    if now is None:
        gone: ReconScope | None = ended(host, recon, today)
        if gone is not None:
            return f"the scope of {gone.program} that covers {host} ended on {gone.expires}"
        return f"{host} is outside the scope of {allowed_by}"
    if now != authority:
        other: str = now.program if now.program is not None else "the owner's [recon] owned_hosts"
        return f"{host} is allowed by {other}, not by {allowed_by}, whose rules this scan follows"
    rule: str | None = excluded_by(host, path, authority.exclude)
    if rule is not None:
        return f"{host}{normal_path(path)} is excluded by the program's own rule {rule!r}"
    return None


def scoped_hops(authority: ReconAuthority | None, recon: ReconConfig, pacer: Requests) -> HopCheck:
    """The check a scan's GET awaits before each of its requests (:meth:`WebClient.get_checked`, item 2398): a host
    the scan was allowed under ``authority`` keeps every hop to what :func:`hop_refusal` allows, refusing the rest with
    :class:`HopRefused`, and every request sent waits for its host's token in ``pacer`` and is counted there. Without
    an authority (the passive audit of any public site) only the pace applies."""

    async def check(url: str) -> None:
        parts = urlsplit(url)
        host: str = (parts.hostname or "").rstrip(".")
        if authority is not None:
            try:
                reason: str | None = hop_refusal(authority, host, parts.path or "/", recon, date.today())
            except ScopesFileError as exc:
                raise HopRefused(
                    f"{exc.message} No request goes to {url} until the scopes can be read.",
                    {**exc.context, "url": url},
                ) from exc
            if reason is not None:
                raise HopRefused(reason, {"url": url, "host": host})
        await pacer.wait(host)

    return check


def rules_of(authority: ReconAuthority) -> str:
    """The rules a report quotes at its end (item 2398): what the program wrote, the rate limit, the hosts and paths it
    excludes and the day the allowance ends."""
    parts: list[str] = [authority.note] if authority.note else []
    if authority.rate_limit_rps > 0:
        parts.append(f"{authority.rate_limit_rps:g} req/s")
    if authority.exclude:
        parts.append(f"excluding {', '.join(authority.exclude)}")
    if authority.expires:
        parts.append(f"until {authority.expires}")
    return "; ".join(parts)
