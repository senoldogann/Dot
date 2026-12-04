"""The evidence a finished scan leaves (item 2399): a bundle of what was tested, under which allowance, with what
answer, and a digest a reader can recompute.

A finding that comes without evidence is a story: the owner cannot tell a port they should close from a mistake of the
run's, and nobody else can check either. A scan of a host the gate allowed writes ``evidence/<host>-<run>.json`` and
``.md`` into the run's folder when it finishes — the program and the rules that allowed it, the requests that went out,
each finding with its method, path, status and a short quote of the answer, and the digest of the bundle.

What a bundle never holds matters as much as what it does: no cookie, no token, no password, no request header and no
whole answer body. A quote is one line, cut, and a value written beside a word like ``password`` or ``token`` is
replaced before the cut. The files are written with :func:`dotagent.core.files.write_whole`, so a reader never meets
one half written, and the bundle carries the digest of its own fields — its ``sha256`` left out, the rest sorted —
which the markdown beside it states, so a reader can recompute it.
"""

import asyncio
import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field

from dotagent import __version__
from dotagent.config import ReconScope
from dotagent.core.files import write_whole
from dotagent.core.types import JsonObject
from dotagent.tools.context import ToolContext

# The event of a bundle a scan wrote (item 2399): recorded with the run's events, the file's path and its digest; no
# view draws it yet, and the report's last line names the file.
SCOPE_EVIDENCE_EVENT: str = "scope_evidence"
# The folder in the run's workspace that holds the bundles, and one bundle per host and run.
EVIDENCE_FOLDER: str = "evidence"
# A quote is one line of an answer, cut here: enough to check a finding, too little to carry a page.
_QUOTE_CHARS: int = 200
# A value written beside one of these words is a credential whatever it holds: it does not reach a bundle. A header
# like ``Authorization: Bearer …`` writes its token after a scheme, so the rest of that line goes rather than one word.
_AUTH = re.compile(r"""(?i)\b(authorization|auth)\b(["']?\s*[:=]\s*["']?)([^\n;}]+)""")
# A credential's name. The long words may stand anywhere in it (``access_token``, ``user_password``); the short session
# words only as a whole part of a name, set off by ``_``, ``-`` or a capital (``sid``, ``user_sid``, ``sess-id``,
# ``session_key``, ``sessionKey``, ``userSession``, ``ASP.NET_SessionId``), or at its end (``mysession``, ``PHPSESSID``,
# ``JSESSIONID``), so that ``inside``, ``assessment`` and ``sidebar`` are words, not names. A name that only holds such
# a word is hidden too, and hiding a harmless value is the cheaper mistake.
_PART_START: str = r"(?:[_-]|(?-i:(?<=[a-z0-9])(?=[A-Z])))"
_PART_END: str = r"(?:[_-]|(?-i:(?<=[a-z])(?=[A-Z])))"
_FIELD_WORDS: str = (
    r"(?<![\w-])(?:"
    r"[\w-]*(?:password|passwd|pwd|secret|token|api[_-]?key|csrf|cookie|credential)[\w-]*"
    rf"|(?:[\w-]*{_PART_START})?(?:sid|sess|session)(?:id)?(?:{_PART_END}[\w-]*)?(?![\w-])"
    r"|[\w-]*sess(?:ion)?(?:id)?(?![\w-])"
    r")"
)
_SECRETS = re.compile(rf"""(?i)({_FIELD_WORDS})(["']?\s*[:=]\s*["']?)([^\s,;&}}"']+)""")
# A form field whose name holds such a word carries its value in an attribute of its own (``<input name="csrf_token"
# value="…">``): the value goes, whichever of the two attributes comes first.
_NAME_THEN_VALUE = re.compile(rf"""(?i)(\bname\s*=\s*["']?{_FIELD_WORDS}["']?[^>]*?\bvalue\s*=\s*["']?)([^"'\s>]+)""")
_VALUE_THEN_NAME = re.compile(rf"""(?i)(\bvalue\s*=\s*["']?)([^"'\s>]+)(["']?[^>]*?\bname\s*=\s*["']?{_FIELD_WORDS})""")
# A JSON web token stands for its holder wherever it is written, with or without a name beside it.
_JWT = re.compile(r"\beyJ[\w-]+\.[\w-]+(?:\.[\w-]*)?")


class ScopeSnapshot(BaseModel):
    """The allowance as it stood when the scan ran: the program, the hosts it names, the rules it wrote and the page
    they came from."""

    program: str = ""
    hosts: tuple[str, ...] = ()
    note: str = ""
    rate_limit_rps: float = 0.0
    exclude: tuple[str, ...] = ()
    expires: str = ""
    source_url: str = ""


class Finding(BaseModel):
    """One thing a scan found or saw: its kind, the request that brought it, the status and a short quote."""

    kind: str
    method: str
    path: str
    status: int | None = None
    quote: str = ""
    at: str = ""


class Evidence(BaseModel):
    """A finished scan's bundle: what allowed it, what went out, what came back, and its own digest."""

    tool: str
    version: str
    run_id: str
    host: str
    started: str
    ended: str
    scope: ScopeSnapshot = Field(default_factory=ScopeSnapshot)
    requests: dict[str, int] = Field(default_factory=dict)
    ports_probed: int | None = None
    findings: tuple[Finding, ...] = ()
    sha256: str = ""


def scrub(text: str) -> str:
    """``text`` with every value written beside a credential's name replaced: a bundle keeps what was said, never what
    it let someone in with."""
    fields: str = _VALUE_THEN_NAME.sub(r"\1<hidden>\3", _NAME_THEN_VALUE.sub(r"\1<hidden>", text))
    return _JWT.sub("<hidden>", _SECRETS.sub(r"\1\2<hidden>", _AUTH.sub(r"\1\2<hidden>", fields)))


def quote_of(text: str) -> str:
    """One line of ``text``, scrubbed and cut: the short quote of an answer a bundle keeps."""
    return " ".join(scrub(text).split())[:_QUOTE_CHARS]


def digest(bundle: Evidence) -> str:
    """The sha256 of ``bundle``'s fields with its own ``sha256`` empty and the rest sorted, so a reader of the file can
    recompute it."""
    payload: dict[str, object] = bundle.model_dump(mode="json")
    payload["sha256"] = ""
    canonical: str = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def snapshot_of(scope: ReconScope | None) -> ScopeSnapshot:
    """``scope`` as a bundle keeps it; none for a host of the owner's own list, which the gate allows without one."""
    if scope is None:
        return ScopeSnapshot()
    return ScopeSnapshot(
        program=scope.program,
        hosts=scope.hosts,
        note=scope.note,
        rate_limit_rps=scope.rate_limit_rps,
        exclude=scope.exclude,
        expires=scope.expires,
        source_url=scope.url,
    )


def markdown_of(bundle: Evidence) -> str:
    """The bundle for a person: the allowance, the requests, the findings, and the digest to check the JSON by."""
    scope: ScopeSnapshot = bundle.scope
    program: str = scope.program or "none: a host of the owner's own list"
    lines: list[str] = [
        f"# Evidence — {bundle.host}",
        "",
        f"- Tool: `{bundle.tool}`",
        f"- Dot: {bundle.version}",
        f"- Run: `{bundle.run_id}`",
        f"- Started: {bundle.started}",
        f"- Ended: {bundle.ended}",
        f"- Digest: `{bundle.sha256}` — the bundle's fields with `sha256` empty, sorted",
        "",
        "## The allowance",
        "",
        f"- Program: {program}",
    ]
    if scope.source_url:
        lines.append(f"- Page: {scope.source_url}")
    lines.append(f"- Hosts: {', '.join(scope.hosts) if scope.hosts else 'none written'}")
    if scope.note:
        lines.append(f"- Note: {scope.note}")
    if scope.rate_limit_rps:
        lines.append(f"- Rate limit: {scope.rate_limit_rps:g} req/s")
    if scope.exclude:
        lines.append(f"- Excluded: {', '.join(scope.exclude)}")
    if scope.expires:
        lines.append(f"- Ends: {scope.expires}")
    lines.append("")
    lines.append("## Requests")
    lines.append("")
    if bundle.requests:
        lines.extend(f"- {host}: {count}" for host, count in sorted(bundle.requests.items()))
    else:
        lines.append("- none went out")
    if bundle.ports_probed is not None:
        lines.append(f"- TCP ports probed: {bundle.ports_probed}")
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    if bundle.findings:
        for finding in bundle.findings:
            status: str = "" if finding.status is None else f" → {finding.status}"
            quote: str = f' — "{finding.quote}"' if finding.quote else ""
            lines.append(f"- [{finding.kind}] {finding.method} {finding.path}{status}{quote}")
    else:
        lines.append("- nothing this scan found")
    lines.append("")
    lines.append("No cookie, token, password or whole answer body is kept here: a value written beside a word like")
    lines.append(f"`password` or `token` is replaced before a quote is cut, and a quote is one line of {_QUOTE_CHARS}")
    lines.append("characters at most.")
    lines.append("")
    return "\n".join(lines)


def _write(folder: Path, name: str, bundle: Evidence) -> None:
    """Write the bundle's two files whole, a reader never meeting one half written: the JSON and the markdown."""
    folder.mkdir(parents=True, exist_ok=True)
    write_whole(folder / f"{name}.json", bundle.model_dump_json(indent=2) + "\n")
    write_whole(folder / f"{name}.md", markdown_of(bundle))


def _shown(path: Path, workspace: Path) -> str:
    """``path`` the way the run's owner reads it: inside the workspace it is relative to it."""
    try:
        return str(path.relative_to(workspace))
    except ValueError:
        return str(path)


async def leave(
    ctx: ToolContext,
    *,
    tool: str,
    host: str,
    scope: ReconScope | None,
    started: datetime,
    requests: Mapping[str, int],
    findings: Sequence[Finding],
    ports_probed: int | None = None,
) -> str:
    """Write the bundle of a finished scan of ``host`` into the run's folder and publish its event once; return the line
    the report ends with, or the line that says why nothing was written. A folder that cannot be written costs the
    evidence, never the report the scan already made."""
    bundle = Evidence(
        tool=tool,
        version=__version__,
        run_id=ctx.run_id,
        host=host,
        started=started.isoformat(timespec="seconds"),
        ended=datetime.now(UTC).isoformat(timespec="seconds"),
        scope=snapshot_of(scope),
        requests=dict(requests),
        ports_probed=ports_probed,
        # The path a finding names and its quote are scrubbed here too, whoever built them: a form's action may carry
        # a token in its query, and a bundle holds none.
        findings=tuple(
            finding.model_copy(update={"path": scrub(finding.path), "quote": quote_of(finding.quote)})
            for finding in findings
        ),
    )
    sealed: Evidence = bundle.model_copy(update={"sha256": digest(bundle)})
    folder: Path = ctx.workspace / EVIDENCE_FOLDER
    try:
        await asyncio.to_thread(_write, folder, f"{host}-{bundle.run_id}", sealed)
    except OSError as exc:
        return f"Evidence not written: {' '.join(str(exc).split())[:200]}"
    json_path: Path = folder / f"{host}-{bundle.run_id}.json"
    shown: str = _shown(json_path, ctx.workspace)
    data: JsonObject = {
        "tool": tool,
        "host": host,
        "program": sealed.scope.program,
        "path": shown,
        "sha256": sealed.sha256,
        "findings": len(findings),
    }
    await ctx.runtime.bus.emit(ctx.run_id, SCOPE_EVIDENCE_EVENT, data, True)
    return f"Evidence: {shown} — sha256 {sealed.sha256[:12]}"
