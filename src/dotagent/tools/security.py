"""Security scan (item 781, docs/security.md): the forms of a page on a host the owner listed in ``[recon]``
``owned_hosts`` or in one of its ``scopes``, read and then tried with a small, benign set of payloads — SQL injection,
reflected XSS, a login bypass, default credentials.

It is a quick check of a site the owner may test, never of someone else's: the host must be in ``owned_hosts`` or in a
scope, every form action must stay on that host, the payloads change no database on their own, the number of requests
is capped, and the report says what a form answered rather than dumping a page. It sends no exploit, but a form keeps
what it is sent when that is its job (a comment, a sign-up, a contact message): sending the payloads is an act, which
a research run, that only observes, is refused (item 2536); listing the forms is a read.
"""

import asyncio
import html
import re
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Literal
from urllib.parse import urlencode, urljoin, urlsplit

from pydantic import Field

from dotagent import scopes
from dotagent.config import ReconAuthority
from dotagent.core.errors import PolicyDenied, ToolInputError, WebError
from dotagent.core.text import truncate_tail
from dotagent.policy.types import ActionInfo
from dotagent.tools.base import (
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
from dotagent.tools.context import ToolContext
from dotagent.tools.recon import Target, parse_target
from dotagent.tools.web import checked_address
from dotagent.web.text import decode_body
from dotagent.web.types import FetchedDocument

SECURITY_TOOL: str = "security_scan"
_MAX_BODY_BYTES: int = 512_000
_SPACING_S: float = 0.15
_MAX_FORMS: int = 8
_MAX_FIELDS: int = 8
_EVIDENCE_CHARS: int = 180
# The seconds the attempts may take (item 2538): within the tool's limit of 180, so that a slow host leaves a report of
# what was sent and answered rather than a call cut with all of it lost.
_BUDGET_S: float = 150.0

# Payloads that ask a database a question without changing it: a quote to break the statement, a tautology to pass a
# check, and a false one to tell a real answer from a page that looks the same either way.
_SQLI: tuple[str, ...] = ("'", '"', "' OR '1'='1", "' OR '1'='1' -- ", "1' AND '1'='2", "admin'--")
# A marker a page that reflects its input unescaped cannot hide: the exact string comes back when it is not encoded.
_XSS: tuple[str, ...] = (
    "<script>alert(1)</script>",
    '"><svg onload=alert(1)>',
    "'><img src=x onerror=alert(1)>",
)
# A login that trusts the name or the password it is given; the password is a junk value.
_LOGIN: tuple[str, ...] = ("' OR '1'='1' -- ", "admin'--", "' OR 1=1#", '" OR ""="')
# The first credentials a fresh install leaves behind; the list is short on purpose (no credential stuffing).
_DEFAULT_CREDS: tuple[tuple[str, str], ...] = (
    ("admin", "admin"),
    ("admin", "password"),
    ("admin", "admin123"),
    ("root", "root"),
    ("test", "test"),
    ("administrator", "administrator"),
    ("admin", "123456"),
)
_SQL_ERRORS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"you have an error in your sql syntax",
        r"warning:\s+mysql",
        r"mysqli?_",
        r"pg_query\(\)",
        r"postgresql.*error",
        r"sqlite.*error",
        r"unrecognized token",
        r"unclosed quotation mark",
        r"quoted string not properly terminated",
        r"sqlstate\[",
        r"ora-\d{5}",
        r"microsoft ole db",
        r"odbc sql server driver",
        r"syntax error at or near",
    )
)
_LOGIN_FAIL: re.Pattern[str] = re.compile(
    r"invalid|incorrect|wrong|failed|denied|not found|try again|geçersiz|hatalı|yanlış", re.IGNORECASE
)
_LOGIN_OK: re.Pattern[str] = re.compile(
    r"log\s*out|sign\s*out|dashboard|welcome|my account|profile|çıkış|hoş geldin", re.IGNORECASE
)
# A redirect back to the login, or to an error, is a refusal even when its words do not say "invalid".
_LOGIN_WALL: re.Pattern[str] = re.compile(r"log\s*in|sign\s*in|error|denied", re.IGNORECASE)
_IGNORED_INPUTS: frozenset[str] = frozenset({"submit", "button", "reset", "image", "file"})
_FILLABLE: frozenset[str] = frozenset(
    {"text", "search", "email", "url", "tel", "number", "textarea", "select", "password"}
)


class SecurityArgs(ToolArgs):
    target: str = Field(
        min_length=3,
        max_length=300,
        description=(
            "The page with the forms, on a host you own or a registered scope allows (scope_list): a URL "
            "(`https://example.com/login`) or a bare domain."
        ),
    )
    depth: Literal["forms", "payloads"] = Field(
        default="payloads",
        description=(
            "`forms` lists the forms and their fields without sending a payload; `payloads` tries SQL injection, "
            "reflected XSS, a login bypass and default credentials on every field it can."
        ),
    )
    max_attempts: int = Field(
        default=40,
        ge=1,
        le=120,
        description="The most form submissions the test sends; each one waits for the answer before the next.",
    )


@dataclass(frozen=True)
class _Field:
    """One field of a form: its name, its kind and the value the page gives it."""

    name: str
    kind: str
    value: str


@dataclass(frozen=True)
class _Form:
    """A form's action, method and fields, with the action resolved against the page."""

    action: str
    method: str
    fields: tuple[_Field, ...]


@dataclass(frozen=True)
class _Attempt:
    """One payload in one place: the data to send, and what to say about it."""

    form: _Form
    kind: str
    where: str
    payload: str
    data: Mapping[str, str]


@dataclass(frozen=True)
class _Finding:
    """What a form's answer showed, in the words of the report."""

    severity: str
    kind: str
    where: str
    evidence: str


@dataclass(frozen=True)
class _Tally:
    """What the attempts came to (item 2538): the findings, how many were sent and how many of those answered, the
    first reason one got no answer (empty when every one did), and how many were not sent when the time ran out."""

    findings: tuple[_Finding, ...]
    sent: int
    answered: int
    failure: str
    unsent: int


@dataclass
class _Building:
    """A form the parser is inside of."""

    action: str
    method: str
    fields: list[_Field]


class _Forms(HTMLParser):
    """The forms of a page: their action and method, and every field that carries a name."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.forms: list[tuple[str, str, list[_Field]]] = []
        self._form: _Building | None = None
        self._select: _Field | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values: dict[str, str] = {name.lower(): (value or "") for name, value in attrs}
        if tag == "form":
            self._form = _Building(values.get("action", ""), values.get("method", "get").lower(), [])
            return
        if self._form is None:
            return
        fields: list[_Field] = self._form.fields
        if tag == "input":
            name: str = values.get("name", "").strip()
            kind: str = values.get("type", "text").strip().lower() or "text"
            if name and kind not in _IGNORED_INPUTS:
                fields.append(_Field(name, kind, values.get("value", "")))
        elif tag == "textarea":
            name = values.get("name", "").strip()
            if name:
                fields.append(_Field(name, "textarea", ""))
        elif tag == "select":
            name = values.get("name", "").strip()
            self._select = _Field(name, "select", "") if name else None
        elif tag == "option" and self._select is not None:
            if not self._select.value or "selected" in values:
                self._select = _Field(self._select.name, "select", values.get("value", ""))
        elif tag == "button":
            name = values.get("name", "").strip()
            kind = values.get("type", "submit").strip().lower() or "submit"
            if name and kind == "submit":
                fields.append(_Field(name, "submit", values.get("value", "")))

    def handle_endtag(self, tag: str) -> None:
        if tag == "select" and self._select is not None and self._form is not None:
            self._form.fields.append(self._select)
            self._select = None
        elif tag == "form" and self._form is not None:
            self.forms.append((self._form.action, self._form.method, self._form.fields))
            self._form = None


def forms_on(page_url: str, body: str) -> tuple[_Form, ...]:
    """The forms a page carries, their actions made absolute and only http(s) kept."""
    parser = _Forms()
    try:
        parser.feed(body)
    except (AssertionError, ValueError):
        return ()
    forms: list[_Form] = []
    for action, method, fields in parser.forms[:_MAX_FORMS]:
        resolved: str = urljoin(page_url, action or page_url)
        if urlsplit(resolved).scheme not in {"http", "https"}:
            continue
        forms.append(_Form(resolved, "post" if method == "post" else "get", tuple(fields[:_MAX_FIELDS])))
    return tuple(forms)


def _same_host(url: str, host: str) -> bool:
    """Whether ``url`` stays on ``host``; a form that posts elsewhere is not tried."""
    try:
        return (urlsplit(url).hostname or "").lower() == host.lower()
    except ValueError:
        return False


def _data(form: _Form, field: str, payload: str) -> dict[str, str]:
    """The form's fields with ``payload`` in ``field`` and every other field at the value the page gave it."""
    data: dict[str, str] = {}
    for item in form.fields:
        if item.name == field:
            data[item.name] = payload
        elif item.kind in {"checkbox", "radio"}:
            data[item.name] = item.value or "on"
        elif item.kind == "submit":
            continue
        else:
            data[item.name] = item.value
    return data


def _attempts(forms: Sequence[_Form], limit: int, host: str) -> tuple[_Attempt, ...]:
    """The payloads to try, form by form, up to ``limit``; login forms get bypass and default credentials, the
    others get SQL injection and a reflected XSS marker on each field that takes text."""
    attempts: list[_Attempt] = []
    for form in forms:
        if not _same_host(form.action, host):
            continue
        passwords: list[_Field] = [field for field in form.fields if field.kind == "password"]
        texts: list[_Field] = [field for field in form.fields if field.kind in _FILLABLE and field.kind != "password"]
        if passwords:
            username: _Field | None = next(
                (field for field in texts if field.kind in {"text", "email"}), texts[0] if texts else None
            )
            if username is None:
                continue
            password: _Field = passwords[0]
            for payload in _LOGIN:
                by_bypass: dict[str, str] = _data(form, username.name, payload)
                by_bypass[password.name] = "x"
                attempts.append(
                    _Attempt(
                        form=form,
                        kind="login",
                        where=f"{_path(form.action)} ({username.name})",
                        payload=payload,
                        data=by_bypass,
                    )
                )
            for name, secret in _DEFAULT_CREDS:
                data: dict[str, str] = _data(form, username.name, name)
                data[password.name] = secret
                attempts.append(
                    _Attempt(
                        form=form,
                        kind="default",
                        where=f"{_path(form.action)} ({username.name}/{password.name})",
                        payload=f"{name}/{secret}",
                        data=data,
                    )
                )
            continue
        for field in texts:
            for payload in _SQLI:
                attempts.append(
                    _Attempt(
                        form=form,
                        kind="sqli",
                        where=f"{_path(form.action)} ({field.name})",
                        payload=payload,
                        data=_data(form, field.name, payload),
                    )
                )
            for payload in _XSS:
                attempts.append(
                    _Attempt(
                        form=form,
                        kind="xss",
                        where=f"{_path(form.action)} ({field.name})",
                        payload=payload,
                        data=_data(form, field.name, payload),
                    )
                )
    return tuple(attempts[:limit])


def _path(url: str) -> str:
    """The address a report shows: the path and query, or the whole URL when it has no path."""
    parts = urlsplit(url)
    return f"{parts.path or '/'}{'?' + parts.query if parts.query else ''}"


def _answer_text(document: FetchedDocument) -> str:
    """The page's words, or empty when its charset is one Python does not know."""
    try:
        return decode_body(document.body, document.charset)
    except WebError:
        return ""


def _header(document: FetchedDocument, name: str) -> str:
    for key, value in document.headers:
        if key.lower() == name:
            return value
    return ""


def _sql_error(body: str) -> str:
    for pattern in _SQL_ERRORS:
        match = pattern.search(body)
        if match is not None:
            return _one_line(body[max(0, match.start() - 40) : match.end() + 80])
    return ""


def _one_line(text: str) -> str:
    return " ".join(html.unescape(text).split())[:_EVIDENCE_CHARS]


def _logged_in(document: FetchedDocument, body: str) -> str:
    """Why an answer looks like a successful login: its redirect, its cookie, or the words only a signed-in page
    has; empty when it looks like a refusal."""
    location: str = _header(document, "location")
    if 300 <= document.status < 400:
        if location and not _LOGIN_FAIL.search(location) and not _LOGIN_WALL.search(location):
            return f"answered {document.status} to {_one_line(location)}"
        return ""
    if _header(document, "set-cookie") and not _LOGIN_FAIL.search(body):
        return "set a cookie and held no refusal"
    if _LOGIN_OK.search(body) and not _LOGIN_FAIL.search(body):
        return "showed a signed-in page"
    return ""


def _judge(attempt: _Attempt, document: FetchedDocument, body: str) -> _Finding | None:
    if attempt.kind == "sqli":
        error: str = _sql_error(body)
        if error:
            return _Finding(
                "high" if "syntax" in error.lower() else "medium",
                "SQL injection",
                attempt.where,
                f'`{attempt.payload}` brought a database error: "{error}"',
            )
        return None
    if attempt.kind == "xss":
        if attempt.payload in body:
            return _Finding(
                "medium",
                "Reflected XSS",
                attempt.where,
                f"`{attempt.payload}` came back unescaped",
            )
        return None
    if attempt.kind == "login":
        reason: str = _logged_in(document, body)
        if reason:
            return _Finding("high", "Login bypass", attempt.where, f"`{attempt.payload}` {reason}")
        return None
    if attempt.kind == "default":
        reason = _logged_in(document, body)
        if reason:
            return _Finding(
                "high",
                "Default credentials",
                attempt.where,
                f"`{attempt.payload}` {reason}",
            )
    return None


async def _submit(ctx: ToolContext, form: _Form, data: Mapping[str, str], max_bytes: int) -> FetchedDocument | str:
    """Send the form's fields the way its method says, and return the answer or why it did not come. Neither method
    follows a redirect (item 2535): the form's action is checked to stay on the host, and a hop could leave it."""
    try:
        if form.method == "post":
            return await ctx.runtime.web.post_form(form.action, data, max_bytes)
        query: str = urlencode(list(data.items()))
        separator: str = "&" if urlsplit(form.action).query else "?"
        return await ctx.runtime.web.get_form(f"{form.action}{separator}{query}", max_bytes)
    except (WebError, ToolInputError) as exc:
        return exc.message


def _render_forms(target: Target, page: FetchedDocument, forms: Sequence[_Form]) -> str:
    lines: list[str] = [f"Security scan of {target.host}: {len(forms)} form(s) on {_path(page.url)}.", ""]
    for form in forms:
        names: str = ", ".join(field.name for field in form.fields) or "no named field"
        lines.append(f"  {_path(form.action)} ({form.method.upper()}): {names}")
    lines.append("")
    lines.append('No payload was sent: `depth = "forms"` lists what a page would take.')
    return "\n".join(lines)


def _verdict(planned: int, tally: _Tally) -> str:
    """What the answers say of the forms when they showed no sign: a clean result only for the answers that came."""
    if planned == 0:
        return "No form here could be tried, so nothing was sent."
    if tally.answered == 0:
        return f"0 of {planned} attempt(s) were answered, so this scan says nothing of these forms."
    if tally.answered < planned:
        return (
            "No sign of SQL injection, reflected XSS, a login bypass or default credentials in the "
            f"{tally.answered} answer(s) that came; the {planned - tally.answered} other attempt(s) say nothing."
        )
    return "No sign of SQL injection, reflected XSS, a login bypass or default credentials in these forms."


def _render(
    target: Target,
    page: FetchedDocument,
    forms: Sequence[_Form],
    planned: int,
    tally: _Tally,
    skipped: int,
) -> str:
    lines: list[str] = [
        f"Security scan of {target.host}: {len(forms)} form(s) on {_path(page.url)}, {tally.sent} attempt(s) sent, "
        f"{tally.answered} answered.",
        "",
    ]
    for form in forms:
        names: str = ", ".join(field.name for field in form.fields) or "no named field"
        lines.append(f"  {_path(form.action)} ({form.method.upper()}): {names}")
    lines.append("")
    if tally.findings:
        lines.append("Findings")
        order: dict[str, int] = {"high": 0, "medium": 1, "low": 2}
        for finding in sorted(tally.findings, key=lambda item: order.get(item.severity, 3)):
            lines.append(f"  [{finding.severity}] {finding.kind} — {finding.where}: {finding.evidence}")
    else:
        lines.append(_verdict(planned, tally))
    if tally.sent > tally.answered:
        lines.append("")
        lines.append(f"{tally.sent - tally.answered} attempt(s) got no answer; the first: {_one_line(tally.failure)}.")
    if tally.unsent:
        lines.append("")
        lines.append(f"{tally.unsent} attempt(s) were not sent: the scan's {_BUDGET_S:.0f} seconds ran out.")
    if skipped:
        lines.append("")
        lines.append(f"{skipped} form(s) posted to another host and were not tried.")
    lines.append("")
    lines.append(
        "Benign payloads that change no database on their own; a form that keeps what it is sent (a comment, a "
        "sign-up) keeps them. A quick check of a host you own or a registered scope allows, not a substitute for a "
        "full assessment."
    )
    return "\n".join(lines)


def _classify(args: SecurityArgs, ctx: ToolContext) -> ActionInfo:
    """The action of a call: a high-risk one when payloads go out, a read when the forms are only listed. Sending the
    payloads submits the forms, which keep what they are sent when that is their job, so a research run is refused it
    here, before any question, as the policy refuses a research run every act (item 2536)."""
    url, flags = checked_address(args.target, ctx.runtime.config)
    host: str = urlsplit(url).hostname or url
    active: bool = args.depth == "payloads"
    if active and ctx.mode == "research":
        raise PolicyDenied(
            'research runs only observe and keep notes; sending payloads submits the forms, so depth = "payloads" is '
            'not allowed: depth = "forms" lists them',
            {"tool": SECURITY_TOOL, "target": host, "mode": ctx.mode},
        )
    summary: str = (
        f"Security scan: try the forms of {host} with benign payloads"
        if active
        else f"Security scan: list the forms of {host}"
    )
    return ActionInfo(
        tool=SECURITY_TOOL,
        kind="network",
        risk="high" if active else "low",
        summary=summary[:200],
        target=host,
        flags=flags,
    )


async def _run(args: SecurityArgs, ctx: ToolContext) -> ToolResult:
    try:
        checked, _flags = checked_address(args.target, ctx.runtime.config)
    except ToolInputError as exc:
        return fail(exc.message)
    parsed: Target | str = parse_target(checked)
    if isinstance(parsed, str):
        return fail(parsed)
    target: Target = parsed
    try:
        authority: ReconAuthority | None = scopes.authorising(target.host, ctx.runtime.config.recon)
    except scopes.ScopesFileError as exc:
        return fail(f"{exc.message} No form of {target.host} is tested until the scopes can be read.")
    if authority is None:
        listed: str = ", ".join(ctx.runtime.config.recon.owned_hosts)
        return refuse(
            f"{target.host} is in neither [recon] owned_hosts nor a scope of any bug bounty program, so its forms are "
            "not tested. If a program you are in lists it, read its scope page with web_fetch and register the "
            f"program with scope_add (source_url = that page, hosts = {target.host}), then run it again; when the "
            "owner's own words name it, no page is needed; scope_list says what is registered; without scope_add, "
            "give the owner the one `dotx scope add` line instead."
            + (f" The owner listed {listed} instead." if listed else ""),
            clears_on="scope_add",
        )
    limit: int = min(ctx.runtime.config.web.fetch_max_bytes, _MAX_BODY_BYTES)
    try:
        page: FetchedDocument = await ctx.runtime.web.get(target.url, limit)
    except WebError as exc:
        return fail(exc.message)
    body: str = _answer_text(page)
    forms: tuple[_Form, ...] = forms_on(page.url, body)
    if not forms:
        return mark_untrusted(
            ok(
                truncate_tail(
                    f"Security scan of {target.host}: no form was found on {_path(page.url)}. Nothing was sent.",
                    ctx.output_chars,
                )
            )
        )
    if args.depth == "forms":
        return mark_untrusted(ok(_render_forms(target, page, forms)))
    attempts: tuple[_Attempt, ...] = _attempts(forms, args.max_attempts, target.host)
    skipped: int = sum(1 for form in forms if not _same_host(form.action, target.host))
    tally: _Tally = await _try(ctx, attempts, limit)
    report: str = _render(target, page, forms, len(attempts), tally, skipped)
    if authority.program is not None:
        report = f"{report}\nScope: {authority.program}{f' — {authority.note}' if authority.note else ''}"
    shown: str = truncate_tail(report, ctx.output_chars)
    # A scan none of whose attempts was answered tested nothing (item 2538): it fails, with what it sent and why.
    return mark_untrusted(fail(shown) if attempts and tally.answered == 0 else ok(shown))


async def _try(ctx: ToolContext, attempts: Sequence[_Attempt], limit: int) -> _Tally:
    """Send ``attempts`` one by one, a pause after each, until they are done or :data:`_BUDGET_S` is spent, and tell
    what came of them: an attempt that got no answer is counted with its reason, never taken for a clean one."""
    findings: list[_Finding] = []
    seen: set[tuple[str, str]] = set()
    sent: int = 0
    answered: int = 0
    failure: str = ""
    started: float = time.monotonic()
    for attempt in attempts:
        if time.monotonic() - started >= _BUDGET_S:
            break
        sent += 1
        answer: FetchedDocument | str = await _submit(ctx, attempt.form, attempt.data, limit)
        await asyncio.sleep(_SPACING_S)
        if isinstance(answer, str):
            failure = failure or answer
            continue
        answered += 1
        finding: _Finding | None = _judge(attempt, answer, _answer_text(answer))
        if finding is not None and (finding.kind, finding.where) not in seen:
            seen.add((finding.kind, finding.where))
            findings.append(finding)
    return _Tally(tuple(findings), sent, answered, failure, len(attempts) - sent)


def build_security_tool() -> RegisteredTool:
    """The security scan (item 781): the forms of a host the owner may test, tried with benign payloads."""
    return make_tool(
        name=SECURITY_TOOL,
        description=(
            "Test the forms of a page you may test for SQL injection, reflected XSS, a login bypass and default "
            "credentials. Only a host you own or that a registered bug bounty scope allows is touched — scope_add "
            "registers a program's scope from its page — and every form action must stay on that host. The payloads "
            "submit the forms, so a form that keeps what it is sent keeps them, and a research run may only list "
            'them: `depth = "forms"` lists the forms without sending anything.'
        ),
        args_model=SecurityArgs,
        modes=ALL_MODES,
        parallel_safe=False,
        timeout_s=180,
        classify=_classify,
        run=_run,
    )
