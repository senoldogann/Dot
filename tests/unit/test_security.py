"""The security scan (item 781): the forms of a host of the owner's, the payloads it tries, and what a form's answer
shows. Every request goes to a site of this Mac on 127.0.0.1; no model is called and nothing leaves the machine."""

import json
import threading
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from urllib.parse import parse_qs, urlsplit

import pytest

from dotagent import scopes as dot_scopes
from dotagent.config import ReconScope, load_default_config
from dotagent.core.errors import PolicyDenied
from dotagent.phone.ports import DEFAULT_PHONE_PORTS
from dotagent.store.models import RunMode
from dotagent.tools import security
from dotagent.tools.context import ToolContext
from dotagent.tools.security import SecurityArgs, _run, build_security_tool, forms_on
from dotagent.web.client import WebClient
from dotagent.web.types import FetchedDocument

# The head of a search answer: longer than a quote, so a quote cut from the top of the page would hold nothing else.
_HEAD = "<html><head><title>Search</title>\n<style>" + "p { margin: 0 }\n" * 20 + "</style></head>\n"
_LOGIN = """<html><body>
<form action="/login" method="post">
  <input name="csrf" type="hidden" value="token">
  <input name="username" type="text">
  <input name="password" type="password">
  <button type="submit">Sign in</button>
</form></body></html>"""

_SEARCH = """<html><body>
<form action="/search" method="post">
  <input name="q" type="search">
  <input type="submit" value="Go">
</form></body></html>"""

_CROSS = """<html><body>
<form action="http://other.example/login" method="post"><input name="q" type="text"></form>
</body></html>"""

# A search form sent by GET whose answer redirects to another host (item 2535).
_GET_AWAY = """<html><body>
<form action="/go" method="get"><input name="q" type="search"></form>
</body></html>"""

# A login that sets a session cookie on every answer and refuses in words no list holds (item 2539).
_COOKIE_LOGIN = """<html><body>
<form action="/cookie-login" method="post">
  <input name="username" type="text">
  <input name="password" type="password">
</form></body></html>"""

# A form whose every submission is cut before any answer comes (item 2538).
_DROPPED = """<html><body>
<form action="/drop" method="post"><input name="q" type="search"></form>
</body></html>"""

# A login form whose every submission is cut before any answer comes (item 2539).
_DROPPED_LOGIN = """<html><body>
<form action="/drop" method="post">
  <input name="username" type="text">
  <input name="password" type="password">
</form></body></html>"""


_MIXED = """<html><body>
<form action="/admin/login" method="post">
  <input name="username" type="text">
  <input name="password" type="password">
</form>
<form action="/search" method="post"><input name="q" type="search"></form>
</body></html>"""


def _site() -> tuple[ThreadingHTTPServer, threading.Thread, Counter[str]]:
    hits: Counter[str] = Counter()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: str, headers: dict[str, str] | None = None) -> None:
            data: bytes = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            hits["total"] += 1
            path: str = urlsplit(self.path).path
            hits[f"GET {path}"] += 1
            here: int = int(self.server.server_address[1])
            # A page that sends its reader into an excluded path, to a host outside the scope, or by way of a hop to
            # the login (item 2398).
            redirects: dict[str, str] = {
                "/to-admin": "/admin/login",
                "/to-localhost": f"http://localhost:{here}/login",
                "/to-login": "/via",
                "/via": f"http://127.0.0.1:{here}/login",
            }
            if path in redirects:
                self._send(302, "", {"Location": redirects[path]})
            elif path in {"/login", "/admin/login"}:
                self._send(200, _LOGIN)
            elif path == "/search":
                self._send(200, _SEARCH)
            elif path == "/cross":
                self._send(200, _CROSS)
            elif path == "/mixed":
                self._send(200, _MIXED)
            elif path == "/no-forms":
                self._send(200, "<html><body>no form here</body></html>")
            elif path == "/get-away":
                self._send(200, _GET_AWAY)
            elif path == "/go":
                hits["go"] += 1
                port: int = int(self.server.server_address[1])
                self._send(302, "", {"Location": f"http://localhost:{port}/elsewhere"})
            elif path == "/elsewhere":
                hits["elsewhere"] += 1
                self._send(200, "<html><body>another host</body></html>")
            elif path == "/cookie-login":
                self._send(200, _COOKIE_LOGIN)
            elif path == "/dropped":
                self._send(200, _DROPPED)
            elif path == "/dropped-login":
                self._send(200, _DROPPED_LOGIN)
            else:
                self._send(404, "not found")

        def do_POST(self) -> None:
            hits["total"] += 1
            hits["post"] += 1
            path: str = urlsplit(self.path).path
            hits[f"POST {path}"] += 1
            length: int = int(self.headers.get("Content-Length", "0"))
            data: dict[str, list[str]] = parse_qs(self.rfile.read(length).decode("utf-8"))
            if path == "/login":
                name: str = (data.get("username") or [""])[0]
                secret: str = (data.get("password") or [""])[0]
                if "' OR" in name or (name == "admin" and secret == "admin"):
                    self._send(302, "", {"Location": "/dashboard", "Set-Cookie": "sid=1; Path=/"})
                else:
                    self._send(200, "<html><body>Invalid username or password</body></html>")
            elif path == "/cookie-login":
                self._send(
                    200,
                    "<html><body>Bad credentials. Welcome back, please sign in.</body></html>",
                    {"Set-Cookie": f"sid={hits['post']}; Path=/"},
                )
            elif path == "/drop":
                self.close_connection = True
            elif path == "/search":
                query: str = (data.get("q") or [""])[0]
                if "'" in query:
                    self._send(
                        200,
                        f"{_HEAD}<body>You have an error in your SQL syntax; check the manual</body></html>",
                    )
                elif "<script>" in query:
                    self._send(200, f"{_HEAD}<body>Results for {query}</body></html>")
                else:
                    self._send(200, "<html><body>No results</body></html>")
            else:
                self._send(404, "not found")

        def log_message(self, format: str, *args: object) -> None:
            """Keep the test's output for the test."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, hits


@contextmanager
def _running_site() -> Iterator[tuple[int, Counter[str]]]:
    server, thread, hits = _site()
    try:
        yield int(server.server_address[1]), hits
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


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
    owned: tuple[str, ...] = ("127.0.0.1",),
    scopes: tuple[ReconScope, ...] = (),
    mode: RunMode = "task",
    *,
    workspace: Path,
    bus: _Bus | None = None,
) -> ToolContext:
    base = load_default_config()
    config = base.model_copy(
        update={
            "recon": base.recon.model_copy(update={"owned_hosts": owned, "scopes": scopes}),
            "web": base.web.model_copy(update={"allow_private_hosts": True}),
        }
    )
    web = WebClient(config.web, config.browser.allowed_hosts, config.browser.blocked_hosts, DEFAULT_PHONE_PORTS)
    return cast(
        ToolContext,
        SimpleNamespace(
            runtime=SimpleNamespace(config=config, web=web, bus=bus or _Bus()),
            run_id="run_test",
            # Every finished scan leaves its evidence in the run's folder (item 2399): a test's own, unless it reads it.
            workspace=workspace,
            output_chars=40_000,
            mode=mode,
        ),
    )


async def test_a_host_that_is_not_the_owners_is_refused(tmp_path: Path) -> None:
    result = await _run(SecurityArgs(target="https://example.com/login"), _context(owned=(), workspace=tmp_path))
    assert result.is_error
    assert "[recon] owned_hosts" in result.text
    assert "scope_add" in result.text
    assert "type the one `dotx scope add` line in their own terminal" in result.text
    assert "do not run it from this run" in result.text


async def test_a_host_in_a_scope_of_a_program_is_tested_and_the_program_is_named(tmp_path: Path) -> None:
    scope = ReconScope(program="HackerOne · Local", hosts=("127.0.0.1",), note="5 req/s")
    with _running_site() as (port, _hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/login", depth="forms"),
            _context(owned=(), scopes=(scope,), workspace=tmp_path),
        )
    assert not result.is_error
    assert "username" in result.text


async def test_listing_forms_sends_no_payload(tmp_path: Path) -> None:
    with _running_site() as (port, hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/login", depth="forms"), _context(workspace=tmp_path)
        )
    assert not result.is_error
    assert "username" in result.text
    assert hits["post"] == 0


async def test_a_login_bypass_and_default_credentials_are_found(tmp_path: Path) -> None:
    with _running_site() as (port, _hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/login", max_attempts=20), _context(workspace=tmp_path)
        )
    assert not result.is_error
    assert "[high] Login bypass" in result.text
    assert "[high] Default credentials" in result.text


async def test_a_sql_error_and_reflected_xss_are_found(tmp_path: Path) -> None:
    with _running_site() as (port, _hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/search", max_attempts=20), _context(workspace=tmp_path)
        )
    assert not result.is_error
    assert "SQL injection" in result.text
    assert "Reflected XSS" in result.text


async def test_a_form_that_posts_to_another_host_is_not_tried(tmp_path: Path) -> None:
    with _running_site() as (port, hits):
        result = await _run(SecurityArgs(target=f"http://127.0.0.1:{port}/cross"), _context(workspace=tmp_path))
    assert not result.is_error
    assert "another host" in result.text
    assert hits["post"] == 0


async def test_the_attempts_are_capped(tmp_path: Path) -> None:
    with _running_site() as (port, hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/search", max_attempts=2), _context(workspace=tmp_path)
        )
    assert not result.is_error
    assert "2 attempt(s)" in result.text
    assert hits["post"] == 2
    assert "7 attempt(s) were left out by max_attempts" in result.text


async def test_a_login_form_capped_at_its_first_attempt_is_not_reported_clean(tmp_path: Path) -> None:
    """Item 2539: the cap that leaves only a login nobody has sent leaves the form's logins untried, and the report
    says so rather than calling the form clean."""
    with _running_site() as (port, hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/login", max_attempts=1), _context(workspace=tmp_path)
        )
    assert hits["post"] == 1
    assert "in these forms" not in result.text
    assert "11 attempt(s) were left out by max_attempts" in result.text


async def test_a_get_form_whose_answer_redirects_to_another_host_sends_nothing_there(tmp_path: Path) -> None:
    """Item 2535: a GET form's answer is not followed, so no payload reaches a host the scan was not allowed on."""
    with _running_site() as (port, hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/get-away", max_attempts=4), _context(workspace=tmp_path)
        )
    assert not result.is_error
    assert hits["go"] == 4
    assert hits["elsewhere"] == 0


async def test_a_research_run_lists_forms_and_sends_no_payload(tmp_path: Path) -> None:
    """Item 2536: sending a form's fields changes what the site keeps, so a research run, which only observes, is
    refused before anything is sent; listing the forms stays open to it."""
    tool = build_security_tool()
    with _running_site() as (port, hits):
        research: ToolContext = _context(mode="research", workspace=tmp_path)
        listed = await tool.prepare({"target": f"http://127.0.0.1:{port}/search", "depth": "forms"}, research)
        assert listed.action.kind == "network"
        assert not (await listed.run(research)).is_error
        with pytest.raises(PolicyDenied, match="research runs only observe"):
            await tool.prepare({"target": f"http://127.0.0.1:{port}/search", "depth": "payloads"}, research)
        task: ToolContext = _context(mode="task", workspace=tmp_path)
        sent = await tool.prepare({"target": f"http://127.0.0.1:{port}/search", "max_attempts": 1}, task)
        assert not (await sent.run(task)).is_error
    assert hits["post"] == 1


async def test_attempts_that_got_no_answer_leave_no_clean_result(tmp_path: Path) -> None:
    """Item 2538: when no attempt is answered, the scan fails with the reason and says nothing of the forms' safety."""
    with _running_site() as (port, hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/dropped", max_attempts=3), _context(workspace=tmp_path)
        )
    assert hits["post"] == 3
    assert result.is_error
    assert "No sign of" not in result.text
    assert "3 attempt(s) sent, 0 answered" in result.text
    assert "No attempt was answered" in result.text
    assert "request failed in transit" in result.text


async def test_attempts_left_unsent_when_the_time_runs_out_are_said(tmp_path: Path) -> None:
    """Item 2538: the scan stops sending once its time is spent, and says how many attempts it left."""
    with _running_site() as (port, hits), pytest.MonkeyPatch.context() as patch:
        patch.setattr(security, "_BUDGET_S", 0.0)
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/search", max_attempts=3), _context(workspace=tmp_path)
        )
    assert hits["post"] == 0
    assert result.is_error
    assert "3 attempt(s) were not sent" in result.text


async def test_a_failed_login_that_sets_a_cookie_and_greets_is_no_finding(tmp_path: Path) -> None:
    """Item 2539: an answer is a sign of a login only where it differs from the answer to a login nobody has; a
    session cookie and a greeting that a refused login gets too are no sign."""
    with _running_site() as (port, _hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/cookie-login", max_attempts=20), _context(workspace=tmp_path)
        )
    assert not result.is_error
    assert "Default credentials" not in result.text
    assert "Login bypass" not in result.text
    assert "No sign of" in result.text


async def test_logins_whose_form_did_not_answer_a_login_nobody_has_are_not_sent(tmp_path: Path) -> None:
    """Item 2539: without the form's answer to a login nobody has, no login attempt can be judged, so none is sent."""
    with _running_site() as (port, hits):
        result = await _run(SecurityArgs(target=f"http://127.0.0.1:{port}/dropped-login"), _context(workspace=tmp_path))
    assert hits["post"] == 1
    assert result.is_error
    assert "11 login attempt(s) were not sent: their form did not answer a login nobody has" in result.text


def test_forms_keep_hidden_fields_and_the_selected_option() -> None:
    forms = forms_on(
        "https://example.com/",
        """<form action="/x" method="post">
        <input name="csrf" type="hidden" value="t">
        <select name="role"><option value="user">User</option><option value="admin" selected>Admin</option></select>
        <textarea name="note"></textarea>
        </form>""",
    )
    assert len(forms) == 1
    assert forms[0].action == "https://example.com/x"
    assert [(field.name, field.kind, field.value) for field in forms[0].fields] == [
        ("csrf", "hidden", "t"),
        ("role", "select", "admin"),
        ("note", "textarea", ""),
    ]


def test_a_form_on_another_scheme_is_not_kept() -> None:
    assert forms_on("https://example.com/", '<form action="mailto:hello@example.com"></form>') == ()


def _broken_scopes(folder: Path, content: bytes) -> Path:
    """A ``scopes.toml`` in ``folder`` holding ``content``, written before the async test reads it."""
    path: Path = folder / "scopes.toml"
    path.write_bytes(content)
    return path


async def test_a_broken_scopes_file_stops_the_scan_with_the_file_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken: Path = _broken_scopes(tmp_path, b"\xff\xfe not text")
    monkeypatch.setattr(dot_scopes, "scopes_path", lambda: broken)
    result = await _run(SecurityArgs(target="https://example.com/login"), _context(owned=(), workspace=tmp_path))
    assert result.is_error
    assert str(broken) in result.text
    assert "cannot be read as UTF-8" in result.text
    assert "No form of example.com is tested" in result.text


def _answered(url: str, status: int, location: str) -> security._Answer:
    headers: tuple[tuple[str, str], ...] = (("location", location),) if location else ()
    page = FetchedDocument(
        url=url, status=status, media_type="text/html", charset="utf-8", headers=headers, body=b"", truncated=False,
        redirected_from=(),
    )  # fmt: skip
    return security._Answer(document=page, body="")


@pytest.mark.parametrize(
    ("form", "location"),
    [("https://login.example.com/session", "/dashboard"), ("https://shop.example.com/auth/login/check", "home")],
)
def test_a_way_in_is_high_where_the_login_lives_under_a_login_name(form: str, location: str) -> None:
    """Item 2539, the pre-push review: the refusal's words are read in what the redirect names, not in the host or the
    form's folder that joining it to the page adds; a way in from a login on login.example.com, or from a form under
    /auth/login/, is still high."""
    refused: security._Answer = _answered(form, 200, "")
    sign = security._signed_in(_answered(form, 302, location), refused)
    assert sign is not None and sign.severity == "high"
    assert security._signed_in(_answered(form, 302, "/login?error=1"), refused) is None


async def test_a_form_in_a_path_the_program_excludes_is_not_tried(tmp_path: Path) -> None:
    """A form whose action falls in an excluded path sends nothing, and the report names the rule it fell under (item
    2398); the form of the same page that the program does not exclude is still tried."""
    scope = ReconScope(program="HackerOne · Local", hosts=("127.0.0.1",), exclude=("/admin",))
    with _running_site() as (port, hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/mixed", max_attempts=20),
            _context(owned=(), scopes=(scope,), workspace=tmp_path),
        )
    assert not result.is_error, result.text
    assert "/admin/login ('/admin')" in result.text
    assert "POST /admin/login" not in hits
    assert hits["POST /search"] > 0


async def test_a_page_in_a_path_the_program_excludes_is_refused(tmp_path: Path) -> None:
    scope = ReconScope(program="HackerOne · Local", hosts=("127.0.0.1",), exclude=("*/login",))
    with _running_site() as (port, hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/login"),
            _context(owned=(), scopes=(scope,), workspace=tmp_path),
        )
    assert result.is_error
    assert "'*/login'" in result.text
    assert hits["total"] == 0


async def test_a_redirect_into_an_excluded_path_is_refused_before_it_is_requested(tmp_path: Path) -> None:
    """The page asked for is allowed, and it redirects into a path the program excludes (item 2398): the scope's check
    refuses the hop before it is sent, and no form is tested."""
    scope = ReconScope(program="HackerOne · Local", hosts=("127.0.0.1",), exclude=("/admin",))
    with _running_site() as (port, hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/to-admin"),
            _context(owned=(), scopes=(scope,), workspace=tmp_path),
        )
    assert result.is_error
    assert hits["GET /to-admin"] == 1
    assert hits["GET /admin/login"] == 0
    assert hits["post"] == 0
    assert f"to http://127.0.0.1:{port}/admin/login was not followed" in result.text
    assert "'/admin'" in result.text


async def test_a_redirect_to_a_host_outside_the_scope_is_refused(tmp_path: Path) -> None:
    scope = ReconScope(program="HackerOne · Local", hosts=("127.0.0.1",))
    with _running_site() as (port, hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/to-localhost"),
            _context(owned=(), scopes=(scope,), workspace=tmp_path),
        )
    assert result.is_error
    assert hits["GET /login"] == 0
    assert "localhost is outside the scope of HackerOne · Local" in result.text


async def test_a_redirect_chain_within_the_scope_reaches_the_form_and_counts_every_hop(tmp_path: Path) -> None:
    scope = ReconScope(program="HackerOne · Local", hosts=("127.0.0.1",), rate_limit_rps=50.0)
    with _running_site() as (port, hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/to-login", depth="forms"),
            _context(owned=(), scopes=(scope,), workspace=tmp_path),
        )
    assert not result.is_error, result.text
    assert (hits["GET /to-login"], hits["GET /via"], hits["GET /login"]) == (1, 1, 1)
    assert "/login (POST)" in result.text


async def test_a_findings_quote_is_the_line_that_shows_it(tmp_path: Path) -> None:
    """The bundle quotes the part of the answer that carries the sign — the database's error, the payload come back —
    not the head of the page (item 2399)."""
    with _running_site() as (port, _hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/search", max_attempts=20), _context(workspace=tmp_path)
        )
    assert not result.is_error, result.text
    bundle = json.loads(_read(tmp_path / "evidence" / "127.0.0.1-run_test.json"))
    quotes: dict[str, str] = {finding["kind"]: finding["quote"] for finding in bundle["findings"]}
    assert "error in your SQL syntax" in quotes["high SQL injection"]
    assert "<script>" in quotes["medium Reflected XSS"]
    assert not any("<head>" in quote for quote in quotes.values())


async def test_a_scope_whose_last_day_passed_refuses_the_scan(tmp_path: Path) -> None:
    scope = ReconScope(program="HackerOne · Local", hosts=("127.0.0.1",), expires="2026-01-31")
    result = await _run(
        SecurityArgs(target="http://127.0.0.1:9/login"), _context(owned=(), scopes=(scope,), workspace=tmp_path)
    )
    assert result.is_error
    assert "ended on 2026-01-31" in result.text
    # Only the owner extends an allowance (the pre-push review: a run's scope_add could not, or stretched it).
    assert "only the owner extends it" in result.text and "--expires" in result.text


async def test_the_scan_quotes_the_rules_of_the_program_and_paces_its_requests(tmp_path: Path) -> None:
    # The last day is a year from today, so the scope holds whenever the test runs.
    last: str = (datetime.now(UTC).date() + timedelta(days=365)).isoformat()
    scope = ReconScope(program="HackerOne · Local", hosts=("127.0.0.1",), rate_limit_rps=20.0, expires=last)
    with _running_site() as (port, _hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/search", max_attempts=2),
            _context(owned=(), scopes=(scope,), workspace=tmp_path),
        )
    assert not result.is_error, result.text
    assert f"Scope: HackerOne · Local — 20 req/s; until {last}" in result.text
    assert "2 attempt(s)" in result.text


async def test_a_finished_scan_leaves_its_findings_and_never_the_cookie(tmp_path: Path) -> None:
    """The bundle of a scan holds each finding as a class, the request that brought it, its status and a short quote —
    and no cookie, token or whole body, even when the answer set one (item 2399)."""
    bus = _Bus()
    with _running_site() as (port, _hits):
        result = await _run(
            SecurityArgs(target=f"http://127.0.0.1:{port}/login", max_attempts=20),
            _context(workspace=tmp_path, bus=bus),
        )
    assert not result.is_error, result.text
    assert "Evidence: evidence/127.0.0.1-run_test.json" in result.text
    written: Path = tmp_path / "evidence" / "127.0.0.1-run_test.json"
    text: str = _read(written)
    bundle = json.loads(text)
    assert bundle["tool"] == "security_scan"
    assert [finding["kind"] for finding in bundle["findings"]] == ["high Login bypass", "high Default credentials"]
    assert bundle["findings"][0]["method"] == "POST" and bundle["findings"][0]["path"] == "/login"
    assert bundle["findings"][0]["status"] == 302
    assert "sid=1" not in text and "set-cookie" not in text.lower()
    published = [event for event in bus.events if event[1] == "scope_evidence"]
    assert len(published) == 1
