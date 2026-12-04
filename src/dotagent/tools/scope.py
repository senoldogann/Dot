"""``scope_add`` and ``scope_list`` (item 2215, docs/recon.md): a run registers a bug bounty program's scope itself.

``dotx scope add`` writes ``scopes.toml`` in Dot's home, which the sandbox closes to a run's commands; the tool writes
it from Dot's own process, through the same store (:mod:`dotagent.scopes`), so a run under the sandbox registers the
program as a yolo run does. What must hold is checked here, in every mode (:mod:`dotagent.scope_grounds`): each host
is written in the owner's own words of the run or on the program's scope page the run read with ``web_fetch`` (a page of
a bug bounty platform or of the host itself), and no host is a private address, a local name, a bare public suffix
or this Mac. What only asks is the policy's: the call carries ``persistence``, so a run that read outside content is
asked once, in every mode but yolo and free mode.
"""

import asyncio
import secrets
import socket
from datetime import date
from urllib.parse import urlsplit

from pydantic import Field, JsonValue, ValidationError

from dotagent import scopes
from dotagent.agent.orders import fenced
from dotagent.config import ReconAuthority, ReconScope
from dotagent.core.errors import ToolInputError
from dotagent.core.text import truncate_middle
from dotagent.core.types import JsonObject
from dotagent.policy.types import ActionInfo, Flag
from dotagent.scope_grounds import (
    grounded_in,
    normal_host,
    page_speaks_for,
    refusal_of,
    registrable_label,
    registrable_suffix,
)
from dotagent.tools.base import (
    ACTING_MODES,
    ALL_MODES,
    RegisteredTool,
    ToolArgs,
    ToolResult,
    fail,
    make_tool,
    mark_untrusted,
    ok,
    refuse,
)
from dotagent.tools.browser import checked_url
from dotagent.tools.context import ToolContext
from dotagent.web.documents import ReadDocument

SCOPE_ADD_TOOL: str = "scope_add"
SCOPE_LIST_TOOL: str = "scope_list"
SCOPE_CHECK_TOOL: str = "scope_check"
# The event of hosts a run added to a scope (item 2215), which the chat draws as a line with Remove (item 2215).
SCOPE_ADDED_EVENT: str = "scope_added"
_TIMEOUT_S: float = 15.0
_MAX_HOSTS: int = 100
# A scope widens what the port scan and security_scan may touch in every later run: written as a lasting note is, so
# once the run has read untrusted content the policy asks first, in every mode but yolo and free mode.
_SHAPES_LATER_RUNS: tuple[Flag, ...] = ("persistence",)


class ScopeAddArgs(ToolArgs):
    program: str = Field(
        min_length=2,
        max_length=120,
        description="The program and its platform, e.g. 'HackerOne · Acme'.",
    )
    hosts: list[str] = Field(
        min_length=1,
        max_length=_MAX_HOSTS,
        description="In-scope hosts as the page lists them (`*.acme.com` is kept as acme.com, covering subdomains).",
    )
    source_url: str = Field(
        default="",
        max_length=300,
        description="The program's scope page you read with web_fetch; empty only when the owner named the hosts.",
    )
    note: str = Field(
        default="",
        max_length=600,
        description="Its rules in a line: rate limit, exclusions, bans.",
    )
    rate_limit_rps: float = Field(
        default=0.0,
        ge=0.0,
        le=100.0,
        description="The requests a second one host may answer, as the program's page says; 0 when it writes none.",
    )
    exclude: list[str] = Field(
        default_factory=list,
        max_length=50,
        description="What the program puts out of bounds: a host (`admin.acme.com`) or a path (`/admin`).",
    )
    expires: str = Field(
        default="",
        max_length=10,
        description="The last day the allowance runs, as YYYY-MM-DD; empty when the program's page sets none.",
    )


class ScopeListArgs(ToolArgs):
    pass


class ScopeCheckArgs(ToolArgs):
    target: str = Field(
        min_length=1,
        max_length=300,
        description="The host or URL to ask about, e.g. `api.acme.com` or `https://acme.com/login`.",
    )


def mac_names() -> tuple[str, ...]:
    """The names this Mac answers to on its network: its host name, with and without ``.local``."""
    name: str = socket.gethostname().strip().lower().rstrip(".")
    bare: str = name.removesuffix(".local")
    return tuple(dict.fromkeys(item for item in (name, bare, f"{bare}.local") if item))


def _source(args: ScopeAddArgs, ctx: ToolContext) -> ReadDocument | str | None:
    """The page ``source_url`` names, as this run's ``web_fetch`` read it; ``None`` when no page is named, and the line
    that says what to do when the run has not read it."""
    if not args.source_url.strip():
        return None
    try:
        url: str = checked_url(args.source_url, ctx.runtime.config)
    except ToolInputError as exc:
        return f"source_url cannot be read: {exc.message}"
    read: ReadDocument | None = ctx.read_documents.read_at(url)
    if read is None:
        return (
            f"This run has not read {url} with web_fetch. Read it with web_fetch, then call scope_add "
            "immediately: the hosts are checked against that page."
        )
    # The page the hosts are checked against is pinned for the rest of the run (item 2396): reading on, past the pages
    # a run keeps, does not make this call "read it too many pages ago".
    ctx.read_documents.pin(url)
    return read


def _ungrounded(
    hosts: tuple[str, ...], owner_words: str, page: ReadDocument | None, platforms: tuple[str, ...]
) -> tuple[str, ...]:
    """Why each host of ``hosts`` the owner's words and ``page`` do not ground is not added, one line each."""
    page_host: str = (urlsplit(page.document.url).hostname or "") if page is not None else ""
    page_text: str = (
        f"{page.readable.title}\n{page.readable.description}\n{page.readable.text}" if page is not None else ""
    )
    lines: list[str] = []
    for host in hosts:
        if grounded_in(host, owner_words, by_label=True):
            continue
        label: str | None = registrable_label(host)
        # The line names every way the host could have been written, so the run fixes its call in one step instead of
        # trying one spelling after another.
        also: str = f" or {label}" if label is not None else ""
        if page is None:
            lines.append(
                f"{host}: not in the owner's words ({host}{also} is not written there), and no scope page was "
                "named (source_url)"
            )
        elif not page_speaks_for(page_host, host, platforms):
            lines.append(
                f"{host}: {page_host} is neither a bug bounty platform ([recon] scope_platforms) nor {host} or a "
                "name above it, so its page cannot put the host in a scope"
            )
        elif not grounded_in(host, page_text):
            lines.append(f"{host}: not written on {page.document.url} as a whole name (nor as *.{host})")
    return tuple(lines)


def _same_name(
    hosts: tuple[str, ...], owner_words: str, page: ReadDocument | None, platforms: tuple[str, ...]
) -> tuple[str, ...]:
    """Why a host the owner's words name only by its label may not join another host of the same label on another
    suffix (item 2237): ``nettiauto`` is one site, and ``nettiauto.com`` and ``nettiauto.de`` are two — the bare label
    opens the first, and the second only when the words write it whole. A subdomain and its parent share both the label
    and the suffix, so neither is the other's twin; a host the words or the page write whole stands as it is, and one
    neither writes is left to :func:`_ungrounded` alone, which says why it is not added."""
    page_host: str = (urlsplit(page.document.url).hostname or "") if page is not None else ""
    page_text: str = (
        f"{page.readable.title}\n{page.readable.description}\n{page.readable.text}" if page is not None else ""
    )
    lines: list[str] = []
    for host in hosts:
        label: str | None = registrable_label(host)
        if label is None:
            continue
        if grounded_in(host, owner_words):
            continue
        page_written: bool = (
            page is not None and page_speaks_for(page_host, host, platforms) and grounded_in(host, page_text)
        )
        if page_written:
            continue
        if not grounded_in(host, owner_words, by_label=True):
            continue  # neither the words nor the page write it: _ungrounded says why it is not added

        def twin_of(other: str, host: str = host, label: str = label) -> bool:
            return (
                other != host
                and registrable_label(other) == label
                and registrable_suffix(other) != registrable_suffix(host)
            )

        twin: str | None = next((other for other in hosts if twin_of(other)), None) or next(
            (other for scope in scopes.load_scopes() for other in scope.hosts if twin_of(other)),
            None,
        )
        if twin is not None:
            lines.append(
                f"{host}: {twin} is the same site as {host} by the name {label}, and your words name it only as "
                f"{label} — write {host} whole to add it"
            )
    return tuple(lines)


def _shown(scope: ReconScope) -> str:
    """A scope in one line: its program, its page, its hosts and the rules the tools apply — which say when the
    allowance has ended (item 2398)."""
    hosts: str = ", ".join(scope.hosts) if scope.hosts else "(no hosts yet)"
    rules: str = scopes.rules_of(scopes.authority_of(scope))
    if not scope.active(date.today()):
        rules = f"{rules}; expired" if rules else "expired"
    page: str = f" ({scope.url})" if scope.url else ""
    suffix: str = f" — {rules}" if rules else ""
    return f"{scope.program}{page}: {hosts}{suffix}"


def build_scope_add_tool() -> RegisteredTool:
    def classify(args: ScopeAddArgs, ctx: ToolContext) -> ActionInfo:
        hosts: str = ", ".join(normal_host(host) for host in args.hosts)
        source: str = f" from {args.source_url.strip()}" if args.source_url.strip() else " from the owner's words"
        return ActionInfo(
            tool=SCOPE_ADD_TOOL,
            kind="meta",
            risk="low",
            summary=truncate_middle(f"Add to the scope of {args.program.strip()}: {hosts}{source}", 600),
            target="scopes",
            flags=_SHAPES_LATER_RUNS,
        )

    async def run(args: ScopeAddArgs, ctx: ToolContext) -> ToolResult:
        hosts: tuple[str, ...] = tuple(dict.fromkeys(normal_host(host) for host in args.hosts if host.strip()))
        if not hosts:
            return fail("Not added: no host was named.")
        own: tuple[str, ...] = mac_names()
        refused: list[str] = [f"{host}: {why}" for host in hosts if (why := refusal_of(host, own)) is not None]
        source: ReadDocument | str | None = _source(args, ctx)
        if isinstance(source, str):
            return fail(f"Not added. {source}")
        platforms: tuple[str, ...] = ctx.runtime.config.recon.scope_platforms
        try:
            problems: tuple[str, ...] = (
                *refused,
                *_ungrounded(
                    tuple(host for host in hosts if refusal_of(host, own) is None), ctx.user_text(), source, platforms
                ),
                *_same_name(
                    tuple(host for host in hosts if refusal_of(host, own) is None), ctx.user_text(), source, platforms
                ),
            )
            ended: tuple[ReconScope, ...] = scopes.ended_for(args.program, hosts, ctx.runtime.config.recon)
        except scopes.ScopesFileError as exc:
            return fail(f"Not added: {exc.message}")
        if ended:
            # An allowance that has passed is the owner's to extend (item 2398): a run's add would either change
            # nothing or, under another program's name, stretch the end date.
            names: str = "; ".join(
                f"{scope.program} ({', '.join(scope.hosts)}) ended on {scope.expires}" for scope in ended
            )
            return refuse(
                f"Not added; nothing was written: {names}. Only the owner extends an allowance that has passed: ask "
                "them whether the program extended it, and they type `dotx scope add` with the new `--expires` in "
                "their own terminal; do not run it from this run."
            )
        if problems:
            # The check is named for a host it can answer about: one refused in every mode (a private address, this
            # Mac) is no program's.
            checkable: tuple[str, ...] = tuple(host for host in hosts if refusal_of(host, own) is None)
            check: str = (
                f" Call scope_check({checkable[0]}) first, so that a host a program already covers is not registered "
                "again."
                if checkable
                else ""
            )
            return refuse(
                "Not added; nothing was written:\n- "
                + "\n- ".join(problems)
                + "\nA host is added only when the program's scope page you read with web_fetch (a bug bounty "
                "platform's, or one served from the host itself or a name above it) or the owner's own words name it."
                + check
            )
        url: str = source.document.url if source is not None else ""
        try:
            entry: ReconScope = ReconScope(
                program=args.program.strip(),
                hosts=hosts,
                url=truncate_middle(url, 300),
                note=args.note.strip(),
                source_run=ctx.run_id,
                rate_limit_rps=args.rate_limit_rps,
                exclude=tuple(args.exclude),
                expires=args.expires.strip(),
            )
        except ValidationError as exc:
            problems_text: str = "; ".join(
                f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}" for error in exc.errors()
            )
            return fail(f"Not added: {problems_text}")
        try:
            change: scopes.Merged = await asyncio.to_thread(scopes.merge_scope, entry)
        except scopes.ScopesFileError as exc:
            return fail(f"Not added: {exc.message}")
        added: list[JsonValue] = list(change.added)
        data: JsonObject = {
            "program": change.scope.program,
            "hosts": added,
            "url": url,
            "note": change.scope.note,
            "created": change.created,
        }
        if change.added:
            await ctx.runtime.bus.emit(ctx.run_id, SCOPE_ADDED_EVENT, data, True)
        verb: str = "Registered" if change.created else "Updated"
        news: str = ", ".join(change.added) if change.added else "none (it held every host already)"
        # Which of the words opened a host by its name (item 2237): the owner sees what his own words ground, beside a
        # page's host written whole.
        named: tuple[str, ...] = tuple(
            f"{registrable_label(host)} → {host}"
            for host in change.added
            if registrable_label(host) is not None
            and not grounded_in(host, ctx.user_text())
            and grounded_in(host, ctx.user_text(), by_label=True)
        )
        by_name: str = f"\nYour words opened them by name: {', '.join(named)}." if named else ""
        text: str = (
            f"{verb} the scope: {_shown(change.scope)}\nNew hosts: {news}.{by_name}\nrecon's port scan and "
            "security_scan now run on these hosts, and every report names the program. Keep to its rules."
        )
        if not change.earlier_run or change.earlier_run == ctx.run_id:
            return ok(text)
        # The held program, page and rules are another run's words (perhaps copied from a page it read): fenced, as in
        # scope_list, and this run is marked as having read outside content.
        return mark_untrusted(ok(fenced("scope_add", text, secrets.token_hex(8))))

    return make_tool(
        name=SCOPE_ADD_TOOL,
        description=(
            "Register a bug bounty program's scope so recon's port scan and security_scan may test its hosts. Read "
            "its scope page with web_fetch first; each host must be written there or in the owner's words."
        ),
        args_model=ScopeAddArgs,
        modes=ACTING_MODES,
        parallel_safe=False,
        timeout_s=_TIMEOUT_S,
        classify=classify,
        run=run,
    )


def build_scope_check_tool() -> RegisteredTool:
    """``scope_check``: who covers a host, before anything is sent to it (item 2395). It reads the store and answers;
    it opens no connection and writes nothing, so a run may ask about any host."""

    def classify(args: ScopeCheckArgs, ctx: ToolContext) -> ActionInfo:
        host: str = scopes.host_of(args.target)
        return ActionInfo(
            tool=SCOPE_CHECK_TOOL,
            kind="meta",
            risk="safe",
            summary=truncate_middle(f"Ask who covers {host}", 120),
            target=host or "scopes",
            flags=(),
        )

    async def run(args: ScopeCheckArgs, ctx: ToolContext) -> ToolResult:
        host: str = scopes.host_of(args.target)
        if not host:
            return fail("Not checked: name a host or a URL, such as api.acme.com.")
        try:
            found: ReconAuthority | None = scopes.authorising(host, ctx.runtime.config.recon)
            ended: ReconScope | None = scopes.ended(host, ctx.runtime.config.recon) if found is None else None
        except scopes.ScopesFileError as exc:
            return fail(f"{exc.message} No host is covered until the scopes can be read.")
        if ended is not None:
            # A scope whose last day passed covers nothing (item 2398): the check says so with the date, so the run
            # asks the owner whether the program was extended instead of registering it again unasked.
            text_ended: str = (
                f"{host}: the scope of {ended.program} covered it until {ended.expires}, and that day has passed. "
                "Recon's port scan and security_scan will not touch it. Ask the owner whether the program extended it."
            )
            if not ended.source_run or ended.source_run == ctx.run_id:
                return ok(text_ended)
            return mark_untrusted(ok(fenced("scope_check", text_ended, secrets.token_hex(8))))
        if found is None:
            line: str = f'dotx scope add --program "<program>" --hosts {host} --url "<the program\'s scope page>"'
            return ok(
                f"{host}: no scope covers it. Recon's port scan and security_scan will not touch it.\n"
                "If a program you are in lists it, read its scope page with web_fetch and register the program with "
                f"scope_add; when scope_add is unavailable, tell the owner to type this line in their own terminal (do "
                f"not run it from this run): {line}\n"
                "The host must be written in your words or on the program's page."
            )
        if found.program is None:
            return ok(
                f"{host}: yours. It is in [recon] owned_hosts, so recon's port scan and security_scan may run on it."
            )
        written: str = scopes.rules_of(found)
        rules: str = f"\nRules: {written}" if written else ""
        text: str = (
            f"{host}: may be tested under {found.program}.{rules}\n"
            "Recon's port scan and security_scan may run on it; keep to the program's rules."
        )
        if not found.source_run or found.source_run == ctx.run_id:
            return ok(text)
        # Another run wrote this program and its rules (scope_add, perhaps from a page it had read): fenced as outside
        # words, as in scope_list, and this run is marked as having read outside content.
        return mark_untrusted(ok(fenced("scope_check", text, secrets.token_hex(8))))

    return make_tool(
        name=SCOPE_CHECK_TOOL,
        description=(
            "Ask who covers a host before anything is sent to it: your own [recon] owned_hosts, a registered bug "
            "bounty program and its rules, or nothing. It reads the scopes and opens no connection."
        ),
        args_model=ScopeCheckArgs,
        modes=ALL_MODES,
        parallel_safe=True,
        timeout_s=_TIMEOUT_S,
        classify=classify,
        run=run,
    )


def build_scope_list_tool() -> RegisteredTool:
    def classify(args: ScopeListArgs, ctx: ToolContext) -> ActionInfo:
        return ActionInfo(
            tool=SCOPE_LIST_TOOL, kind="meta", risk="safe", summary="List the scopes", target="scopes", flags=()
        )

    async def run(args: ScopeListArgs, ctx: ToolContext) -> ToolResult:
        recon = ctx.runtime.config.recon
        try:
            held: tuple[ReconScope, ...] = (*recon.scopes, *scopes.load_scopes())
        except scopes.ScopesFileError as exc:
            return fail(exc.message)
        owned: str = ", ".join(recon.owned_hosts) if recon.owned_hosts else "(none)"
        lines: list[str] = [f"Owned hosts: {owned}"]
        if not held:
            lines.append("No scope yet: register a program with scope_add after reading its scope page.")
        lines.extend(f"- {_shown(scope)}" for scope in held)
        text: str = truncate_middle("\n".join(lines), ctx.output_chars)
        if not any(scope.source_run for scope in held):
            return ok(text)
        # A run wrote a scope's program, page and rules (scope_add, perhaps from a page it had just read): they are
        # fenced as outside words, and the run that reads them is marked as having read outside content.
        return mark_untrusted(ok(fenced("scopes", text, secrets.token_hex(8))))

    return make_tool(
        name=SCOPE_LIST_TOOL,
        description=("The owner's own hosts and the registered bug bounty scopes, with their rules."),
        args_model=ScopeListArgs,
        modes=ALL_MODES,
        parallel_safe=True,
        timeout_s=_TIMEOUT_S,
        classify=classify,
        run=run,
    )
