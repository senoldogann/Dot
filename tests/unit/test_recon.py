"""The recon tool (item 776): the target a call names, the host a port scan may ask, what the headers and the
certificate say, the ports that answer, and the site a real request reads."""

import asyncio
import json
import socket
import threading
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from urllib.parse import urlsplit

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from pydantic import ValidationError

from dotagent import scopes as dot_scopes
from dotagent.config import ReconAuthority, ReconConfig, ReconScope, load_default_config
from dotagent.core.errors import WebError
from dotagent.phone.ports import DEFAULT_PHONE_PORTS
from dotagent.tools import evidence
from dotagent.tools.context import ToolContext
from dotagent.tools.recon import (
    ReconArgs,
    Target,
    TlsInfo,
    _covers,
    _http,
    _read_certificate,
    _run,
    _tls,
    header_findings,
    open_ports,
    owned,
    parse_target,
    technology,
    tls_findings,
)
from dotagent.web.client import WebClient, checked_addresses
from dotagent.web.limits import Requests

_BODY: bytes = (
    b"<html><head><title>A test site</title>"
    b'<meta name="generator" content="WordPress 6.4"></head>'
    b'<body><script src="/wp-includes/js/jquery.js"></script></body></html>'
)


class _Handler(BaseHTTPRequestHandler):
    """A site that names its stack in its headers and its page, and answers every path."""

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("X-Powered-By", "PHP/7.4")
        self.end_headers()
        self.wfile.write(_BODY)

    def version_string(self) -> str:
        return "nginx/1.18.0"

    def log_message(self, format: str, *args: object) -> None:
        """Keep the test's output for the test."""


class _UnknownCharsetHandler(_Handler):
    """The same site, naming a character set Python does not know."""

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=x-unknown")
        self.send_header("X-Powered-By", "PHP/7.4")
        self.end_headers()
        self.wfile.write(_BODY)


@contextmanager
def _site(handler: type[BaseHTTPRequestHandler] = _Handler) -> Iterator[int]:
    """A site of this Mac on a port of its own, for as long as the block runs."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield int(server.server_address[1])
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_a_bare_name_is_read_over_https() -> None:
    target = parse_target("example.com")
    assert isinstance(target, Target)
    assert target.url == "https://example.com/"
    assert (target.host, target.port) == ("example.com", 443)


def test_a_url_keeps_its_path_its_scheme_and_its_port() -> None:
    target = parse_target("http://example.com:8080/about?x=1")
    assert isinstance(target, Target)
    assert target.url == "http://example.com:8080/about?x=1"
    assert target.port == 8080


@pytest.mark.parametrize(
    "text",
    ["", "ftp://example.com", "https://user:secret@example.com", "https://example.com:99999"],
)
def test_a_target_that_is_no_site_is_a_line_that_says_why(text: str) -> None:
    assert isinstance(parse_target(text), str)


def test_a_listed_host_covers_its_subdomains_and_no_lookalike() -> None:
    assert owned("example.com", ("example.com",))
    assert owned("www.example.com", ("example.com",))
    assert owned("a.b.example.com", ("example.com",))
    assert not owned("notexample.com", ("example.com",))
    assert not owned("example.com.evil.test", ("example.com",))
    assert owned("192.0.2.10", ("192.0.2.10",))


def test_the_technology_is_what_the_headers_and_the_page_name() -> None:
    headers = {"server": "nginx/1.18.0", "x-powered-by": "PHP/7.4"}
    tech = technology(headers, _BODY.decode())
    assert "nginx" in tech
    assert "PHP/7.4" in tech
    assert "WordPress 6.4" in tech
    assert "WordPress" in tech


def test_every_header_a_site_should_send_is_named_when_it_is_missing() -> None:
    findings = header_findings("https", {"server": "nginx/1.18.0", "x-powered-by": "PHP/7.4"})
    text = " ".join(findings)
    for name in (
        "Content-Security-Policy",
        "Strict-Transport-Security",
        "X-Content-Type-Options",
        "X-Frame-Options",
        "Referrer-Policy",
        "Permissions-Policy",
    ):
        assert name in text
    assert "Server header names its version" in text
    assert "X-Powered-By" in text


def test_a_site_that_sends_the_headers_gets_no_finding_from_them() -> None:
    headers = {
        "content-security-policy": "default-src 'self'; frame-ancestors 'none'",
        "strict-transport-security": "max-age=31536000",
        "x-content-type-options": "nosniff",
        "x-frame-options": "DENY",
        "referrer-policy": "strict-origin-when-cross-origin",
        "permissions-policy": "camera=(), microphone=()",
        "server": "nginx",
    }
    assert header_findings("https", headers) == ()


def test_a_wildcard_covers_one_label_and_not_the_bare_domain() -> None:
    assert _covers("*.example.com", "www.example.com")
    assert not _covers("*.example.com", "example.com")
    assert not _covers("*.example.com", "a.b.example.com")
    assert _covers("example.com", "EXAMPLE.com.")


def _certificate(names: tuple[str, ...]) -> bytes:
    """A self-signed certificate for ``names``, made for the test and kept in its DER form."""
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, names[0])])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Dot test")]))
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=90))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(name) for name in names]), critical=False)
        .sign(key, hashes.SHA256())
    )
    return certificate.public_bytes(serialization.Encoding.DER)


def test_a_certificate_is_read_with_its_names_its_issuer_and_what_it_covers() -> None:
    info = _read_certificate(_certificate(("example.com", "www.example.com")), "www.example.com", verified=True)
    assert info is not None
    assert info.subject == "example.com"
    assert info.issuer == "Dot test"
    assert info.names == ("example.com", "www.example.com")
    assert info.covers
    other = _read_certificate(_certificate(("example.com",)), "other.example", verified=True)
    assert other is not None
    assert not other.covers


def test_a_certificate_close_to_its_end_and_a_past_one_are_findings() -> None:
    now = datetime(2026, 10, 28, tzinfo=UTC)
    info = TlsInfo(
        subject="example.com",
        issuer="Let's Encrypt",
        not_after=now + timedelta(days=10),
        names=("example.com",),
        verified=True,
        covers=True,
    )
    assert "expires in 10 days" in tls_findings(info, now)[0]
    expired = TlsInfo(
        subject="example.com",
        issuer="Let's Encrypt",
        not_after=now - timedelta(days=3),
        names=("example.com",),
        verified=True,
        covers=True,
    )
    assert "expired 3 days ago" in tls_findings(expired, now)[0]


def test_a_certificate_that_does_not_verify_or_cover_the_host_is_two_findings() -> None:
    now = datetime(2026, 10, 28, tzinfo=UTC)
    info = TlsInfo(
        subject="other.test",
        issuer="self",
        not_after=now + timedelta(days=365),
        names=("other.test",),
        verified=False,
        covers=False,
    )
    findings = tls_findings(info, now)
    assert any("does not verify" in finding for finding in findings)
    assert any("does not name the host" in finding for finding in findings)


async def test_a_listening_port_answers_and_a_closed_one_does_not() -> None:
    server = await asyncio.start_server(lambda _reader, _writer: None, "127.0.0.1", 0)
    sockets = server.sockets or ()
    port = int(sockets[0].getsockname()[1])
    try:
        answers = await open_ports(("127.0.0.1",), (port, 1))
    finally:
        server.close()
        await server.wait_closed()
    assert answers == ((port, ""),)


def _read(path: Path) -> str:
    """The file's text, read out of the event loop so the test does what a tool does."""
    return path.read_text(encoding="utf-8")


class _Bus:
    """A bus that keeps what was published, so a test can count the events of one call."""

    def __init__(self) -> None:
        self.events: list[tuple[str, str, object]] = []

    async def emit(self, run_id: str, kind: str, data: object, persist: bool) -> None:
        self.events.append((run_id, kind, data))


def _context(
    owned_hosts: tuple[str, ...] = (),
    *,
    scopes: tuple[ReconScope, ...] = (),
    blocked: tuple[str, ...] = (),
    allow_private: bool = True,
    workspace: Path,
    bus: _Bus | None = None,
) -> ToolContext:
    """A context with a real configuration, narrowed to what the recon tool reads before it refuses a scan, and a
    folder of its own for the evidence a finished scan leaves."""
    base = load_default_config()
    config = base.model_copy(
        update={
            "recon": base.recon.model_copy(update={"owned_hosts": owned_hosts, "scopes": scopes}),
            "web": base.web.model_copy(update={"allow_private_hosts": allow_private}),
            "browser": base.browser.model_copy(update={"blocked_hosts": blocked}),
        }
    )
    web = WebClient(config.web, config.browser.allowed_hosts, config.browser.blocked_hosts, DEFAULT_PHONE_PORTS)
    return cast(
        ToolContext,
        SimpleNamespace(
            runtime=SimpleNamespace(config=config, web=web, bus=bus or _Bus()),
            run_id="run_test",
            workspace=workspace,
            output_chars=8000,
        ),
    )


async def test_a_port_scan_of_a_host_that_is_not_the_owners_is_refused(tmp_path: Path) -> None:
    result = await _run(ReconArgs(target="example.com", depth="ports"), _context(workspace=tmp_path))
    assert result.is_error
    assert "[recon] owned_hosts" in result.text
    assert "scope_add" in result.text
    assert "type the one `dotx scope add` line in their own terminal" in result.text
    assert "do not run it from this run" in result.text


def test_a_scope_authorises_its_hosts_and_names_the_program() -> None:
    config = ReconConfig(scopes=(ReconScope(program="HackerOne · Acme", hosts=("acme.com",), note="5 req/s"),))
    assert config.authorising("acme.com") == ReconAuthority(program="HackerOne · Acme", note="5 req/s")
    assert config.authorising("api.acme.com") == ReconAuthority(program="HackerOne · Acme", note="5 req/s")
    assert config.authorising("notacme.com") is None
    assert config.authorising("acme.com.evil.test") is None
    assert config.authorising("elsewhere.test") is None


def test_the_owners_own_list_answers_owned_and_comes_first() -> None:
    config = ReconConfig(
        owned_hosts=("acme.com",),
        scopes=(ReconScope(program="HackerOne · Acme", hosts=("acme.com",)),),
    )
    assert config.authorising("acme.com") == ReconAuthority(program=None, note="")


def test_a_scope_holds_bare_host_names() -> None:
    with pytest.raises(ValidationError):
        ReconScope(program="Acme", hosts=("https://acme.com",))
    with pytest.raises(ValidationError):
        ReconScope(program="Acme", hosts=("*.acme.com",))


async def test_a_scope_opens_the_port_scan_that_owned_hosts_refused(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    async def fake(self: object, host: str, port: int, **kwargs: object) -> list[tuple[object, ...]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]

    monkeypatch.setattr(type(asyncio.get_running_loop()), "getaddrinfo", fake)
    scope = ReconScope(program="Bugcrowd · Acme", hosts=("acme.com",))
    result = await _run(
        ReconArgs(target="api.acme.com", depth="ports"),
        _context(scopes=(scope,), allow_private=False, workspace=tmp_path),
    )
    assert result.is_error
    assert "private or local" in result.text
    assert "scope_add" not in result.text


async def test_a_host_on_the_blocked_list_is_refused_before_it_is_read(tmp_path: Path) -> None:
    result = await _run(ReconArgs(target="blocked.test"), _context(blocked=("blocked.test",), workspace=tmp_path))
    assert result.is_error
    assert "blocked list" in result.text


async def test_a_name_with_one_private_address_is_not_connected_to(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake(self: object, host: str, port: int, **kwargs: object) -> list[tuple[object, ...]]:
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", port)),
        ]

    monkeypatch.setattr(type(asyncio.get_running_loop()), "getaddrinfo", fake)
    with pytest.raises(WebError):
        await checked_addresses("dual.test", 443, allow_private_hosts=False, phone_ports=DEFAULT_PHONE_PORTS)
    found = await checked_addresses("dual.test", 443, allow_private_hosts=True, phone_ports=DEFAULT_PHONE_PORTS)
    assert set(found) == {"93.184.216.34", "10.0.0.5"}


async def test_a_port_scan_of_a_name_that_resolves_to_a_private_address_is_refused(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    async def fake(self: object, host: str, port: int, **kwargs: object) -> list[tuple[object, ...]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]

    monkeypatch.setattr(type(asyncio.get_running_loop()), "getaddrinfo", fake)
    result = await _run(
        ReconArgs(target="dev.example.com", depth="ports"),
        _context(("dev.example.com",), allow_private=False, workspace=tmp_path),
    )
    assert result.is_error
    assert "private or local" in result.text


def test_an_owned_host_may_be_an_ipv6_address_but_not_a_port() -> None:
    assert ReconConfig(owned_hosts=("2001:db8::1",)).owned_hosts == ("2001:db8::1",)
    with pytest.raises(ValidationError):
        ReconConfig(owned_hosts=("example.com:443",))


def test_an_address_in_the_certificate_covers_the_host() -> None:
    assert _covers("2001:0DB8::1", "2001:db8::1")
    assert _covers("93.184.216.34", "93.184.216.34")
    assert not _covers("93.184.216.34", "93.184.216.35")


async def test_a_site_with_an_unknown_charset_still_gives_its_headers(tmp_path: Path) -> None:
    with _site(_UnknownCharsetHandler) as port:
        result = await _run(ReconArgs(target=f"http://127.0.0.1:{port}"), _context(workspace=tmp_path))
    assert not result.is_error
    assert "Content-Security-Policy" in result.text


async def test_the_tls_handshake_goes_to_the_address_the_check_read(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, str | None]] = []

    async def fake_open(
        host: str, port: int, *, ssl: object = None, server_hostname: str | None = None
    ) -> tuple[object, object]:
        seen.append((host, server_hostname))
        raise OSError("the test refuses the connection")

    monkeypatch.setattr("dotagent.tools.recon.asyncio.open_connection", fake_open)
    result = await _tls(("93.184.216.34",), "example.com", 443)
    assert result.info is None
    assert seen[0] == ("93.184.216.34", "example.com")


async def test_the_audit_reads_a_site_over_a_real_request() -> None:
    config = load_default_config().web.model_copy(update={"allow_private_hosts": True})
    client = WebClient(config, (), (), DEFAULT_PHONE_PORTS)
    try:
        with _site() as port:
            pacer = Requests(0.0)
            answer = await _http(
                client,
                Target(url=f"http://127.0.0.1:{port}/", host="127.0.0.1", port=port),
                pacer,
                dot_scopes.scoped_hops(None, ReconConfig(), pacer),
            )
    finally:
        await client.aclose()
    assert not isinstance(answer, str)
    assert answer.document.status == 200
    headers = {name.lower(): value for name, value in answer.document.headers}
    assert headers["server"] == "nginx/1.18.0"
    assert "WordPress" in technology(headers, answer.document.body.decode())


def _broken_scopes(folder: Path, content: bytes) -> Path:
    """A ``scopes.toml`` in ``folder`` holding ``content``, written before the async test reads it."""
    path: Path = folder / "scopes.toml"
    path.write_bytes(content)
    return path


async def test_a_broken_scopes_file_stops_the_port_scan_and_leaves_the_passive_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A ``scopes.toml`` that cannot be read is named: the port scan of a host the owner does not list waits for it,
    and the passive audit, which reads any public site, still answers, its Scope line saying the scope is unknown."""
    broken: Path = _broken_scopes(tmp_path, b"[[scopes]\nprogram = ")
    monkeypatch.setattr(dot_scopes, "scopes_path", lambda: broken)
    ports = await _run(ReconArgs(target="example.com", depth="ports"), _context(workspace=tmp_path))
    assert ports.is_error
    assert str(broken) in ports.text
    assert "passive audit still runs" in ports.text
    with _site() as port:
        passive = await _run(ReconArgs(target=f"http://127.0.0.1:{port}/"), _context(workspace=tmp_path))
    assert not passive.is_error
    assert "Scope: unknown" in passive.text
    assert str(broken) in passive.text


async def test_a_scope_whose_last_day_passed_refuses_the_scan_with_the_date(tmp_path: Path) -> None:
    """A program's allowance that has ended covers nothing (item 2398): the refusal says the day, so the owner is asked
    whether the program was extended instead of the host being called unscoped."""
    last: str = (datetime.now(UTC).date() - timedelta(days=1)).isoformat()
    scope = ReconScope(program="HackerOne · Acme", hosts=("acme.com",), expires=last)
    result = await _run(ReconArgs(target="acme.com", depth="ports"), _context(scopes=(scope,), workspace=tmp_path))
    assert result.is_error
    assert f"ended on {last}" in result.text
    assert "only the owner extends it" in result.text and "--expires" in result.text


def test_a_host_the_program_excludes_is_out_of_bounds() -> None:
    scope = ReconScope(program="HackerOne · Acme", hosts=("acme.com",), exclude=("admin.acme.com",))
    assert scope.exclude == ("admin.acme.com",)
    assert dot_scopes.excluded_by("api.admin.acme.com", "/", scope.exclude) == "admin.acme.com"


async def test_a_host_the_program_excludes_is_refused_with_the_rule_named(tmp_path: Path) -> None:
    scope = ReconScope(program="HackerOne · Acme", hosts=("acme.com",), exclude=("admin.acme.com",))
    result = await _run(
        ReconArgs(target="admin.acme.com", depth="ports"), _context(scopes=(scope,), workspace=tmp_path)
    )
    assert result.is_error
    assert "'admin.acme.com'" in result.text
    assert "excluded" in result.text


async def test_a_path_the_program_excludes_is_refused_before_anything_is_sent(tmp_path: Path) -> None:
    scope = ReconScope(program="HackerOne · Acme", hosts=("127.0.0.1",), exclude=("/admin",))
    with _site() as port:
        result = await _run(
            ReconArgs(target=f"http://127.0.0.1:{port}/admin/users"), _context(scopes=(scope,), workspace=tmp_path)
        )
    assert result.is_error
    assert "'/admin'" in result.text


async def test_the_scopes_rate_limit_paces_the_request_and_the_scope_line_quotes_it(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """The pacer of a call is built from the scope's own limit, and one token is taken before the one request (item
    2398); the report's Scope line says what the program allows."""
    waits: list[str] = []

    class _Recorder:
        def __init__(self, rps: float) -> None:
            self.rps: float = rps

        async def wait(self, host: str) -> None:
            waits.append(f"{host} at {self.rps} rps")

        def answered(self, host: str, status: int) -> None:
            if status in {403, 429}:
                waits.append(f"slow {host}")

        def counts(self) -> dict[str, int]:
            return {}

    monkeypatch.setattr("dotagent.tools.recon.Requests", _Recorder)
    # The last day is a year from today, so the scope holds whenever the test runs.
    last: str = (datetime.now(UTC).date() + timedelta(days=365)).isoformat()
    scope = ReconScope(program="HackerOne · Acme", hosts=("127.0.0.1",), rate_limit_rps=2.0, expires=last)
    with _site() as port:
        result = await _run(
            ReconArgs(target=f"http://127.0.0.1:{port}/"), _context(scopes=(scope,), workspace=tmp_path)
        )
    assert not result.is_error, result.text
    assert waits == ["127.0.0.1 at 2.0 rps"]
    assert f"Scope: HackerOne · Acme — 2 req/s; until {last}" in result.text


def _redirecting() -> tuple[type[BaseHTTPRequestHandler], Counter[str]]:
    """A site whose ``/`` sends its reader to ``/admin``, ``/away`` to another host, and ``/hop`` to ``/end`` by way of
    ``/next``, counting each GET by its path."""
    hits: Counter[str] = Counter()

    class Handler(_Handler):
        def do_GET(self) -> None:
            path: str = urlsplit(self.path).path
            hits[f"GET {path}"] += 1
            port: int = int(self.server.server_address[1])
            places: dict[str, str] = {
                "/": "/admin",
                "/away": f"http://localhost:{port}/landing",
                "/hop": "/next",
                "/next": f"http://127.0.0.1:{port}/end",
            }
            if path in places:
                self.send_response(302)
                self.send_header("Location", places[path])
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            super().do_GET()

    return Handler, hits


async def test_a_redirect_into_an_excluded_path_is_refused_before_it_is_requested(tmp_path: Path) -> None:
    """The program excludes ``/admin`` and ``/`` redirects there (item 2398): the hop is refused by the scope's check
    before anything is sent to it, and the report names the hop and the rule."""
    scope = ReconScope(program="HackerOne · Acme", hosts=("127.0.0.1",), exclude=("/admin",))
    handler, hits = _redirecting()
    with _site(handler) as port:
        result = await _run(
            ReconArgs(target=f"http://127.0.0.1:{port}/"), _context(scopes=(scope,), workspace=tmp_path)
        )
    assert hits["GET /"] == 1
    assert hits["GET /admin"] == 0
    assert f"to http://127.0.0.1:{port}/admin was not followed" in result.text
    assert "'/admin'" in result.text


async def test_a_redirect_to_a_host_outside_the_scope_is_refused(tmp_path: Path) -> None:
    scope = ReconScope(program="HackerOne · Acme", hosts=("127.0.0.1",))
    handler, hits = _redirecting()
    with _site(handler) as port:
        result = await _run(
            ReconArgs(target=f"http://127.0.0.1:{port}/away"), _context(scopes=(scope,), workspace=tmp_path)
        )
    assert hits["GET /away"] == 1
    assert hits["GET /landing"] == 0
    assert "localhost is outside the scope of HackerOne · Acme" in result.text


async def test_a_redirect_chain_within_the_scope_is_followed_paced_and_counted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Every hop of a chain the scope allows is read, waits for its token and is counted in the evidence (item 2398):
    the pace and the count hold for the redirects too, not only the address the scan asked for."""
    waits: list[str] = []
    real: type[Requests] = Requests

    class _Recorder(real):
        async def wait(self, host: str) -> None:
            waits.append(f"{host} at {self.rps} rps")
            await super().wait(host)

    monkeypatch.setattr("dotagent.tools.recon.Requests", _Recorder)
    scope = ReconScope(program="HackerOne · Acme", hosts=("127.0.0.1",), rate_limit_rps=50.0)
    handler, hits = _redirecting()
    with _site(handler) as port:
        result = await _run(
            ReconArgs(target=f"http://127.0.0.1:{port}/hop", depth="ports"),
            _context(scopes=(scope,), workspace=tmp_path),
        )
    assert not result.is_error, result.text
    assert (hits["GET /hop"], hits["GET /next"], hits["GET /end"]) == (1, 1, 1)
    assert "2 redirects" in result.text
    assert waits == ["127.0.0.1 at 50.0 rps"] * 3
    bundle = json.loads(_read(tmp_path / "evidence" / "127.0.0.1-run_test.json"))
    assert bundle["requests"] == {"127.0.0.1": 3}


async def test_a_finished_port_scan_leaves_its_evidence_and_announces_it_once(tmp_path: Path) -> None:
    """A port scan of an allowed host writes the bundle into the run's folder and publishes one event (item 2399): the
    host, the requests that went out, the ports probed and the ports that answered, with a digest a reader checks."""
    bus = _Bus()
    with _site() as port:
        result = await _run(
            ReconArgs(target=f"http://127.0.0.1:{port}/", depth="ports"),
            _context(owned_hosts=("127.0.0.1",), workspace=tmp_path, bus=bus),
        )
    assert not result.is_error, result.text
    assert "Evidence: evidence/127.0.0.1-run_test.json" in result.text
    written: Path = tmp_path / "evidence" / "127.0.0.1-run_test.json"
    bundle = json.loads(_read(written))
    assert bundle["tool"] == "recon" and bundle["host"] == "127.0.0.1" and bundle["run_id"] == "run_test"
    assert bundle["requests"] == {"127.0.0.1": 1}
    assert bundle["ports_probed"] > 0
    assert bundle["findings"] and all(finding["method"] for finding in bundle["findings"])
    assert bundle["sha256"][:12] in result.text
    assert (tmp_path / "evidence" / "127.0.0.1-run_test.md").exists()
    published = [event for event in bus.events if event[1] == evidence.SCOPE_EVIDENCE_EVENT]
    assert len(published) == 1
    payload = published[0][2]
    assert isinstance(payload, dict)
    assert payload["path"] == "evidence/127.0.0.1-run_test.json" and payload["sha256"] == bundle["sha256"]


async def test_a_scan_that_is_refused_leaves_no_evidence(tmp_path: Path) -> None:
    result = await _run(ReconArgs(target="example.com", depth="ports"), _context(workspace=tmp_path))
    assert result.is_error
    assert not (tmp_path / "evidence").exists()
