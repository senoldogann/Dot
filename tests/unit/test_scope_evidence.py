"""The evidence bundle of a finished scan (item 2399): what it holds, what it never holds, and the digest a reader of it
can recompute. No model is called and nothing leaves this machine: the bundle is built here and written into a folder of
the test's own."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from dotagent import __version__
from dotagent.config import ReconScope
from dotagent.tools import evidence
from dotagent.tools.context import ToolContext

_START: datetime = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


class _Bus:
    """A bus that keeps what was published, so a test can count the events of one call."""

    def __init__(self) -> None:
        self.events: list[tuple[str, str, object]] = []

    async def emit(self, run_id: str, kind: str, data: object, persist: bool) -> None:
        self.events.append((run_id, kind, data))


def _read(path: Path) -> str:
    """The file's text, read out of the event loop so the test does what a tool does."""
    return path.read_text(encoding="utf-8")


def _context(workspace: Path, bus: _Bus) -> ToolContext:
    return cast(
        ToolContext,
        SimpleNamespace(runtime=SimpleNamespace(bus=bus), run_id="run_evidence", workspace=workspace),
    )


def _scope() -> ReconScope:
    return ReconScope(
        program="HackerOne · Acme",
        hosts=("acme.com", "www.acme.com"),
        url="https://hackerone.com/acme",
        note="no scanners",
        rate_limit_rps=2.0,
        exclude=("/admin",),
        expires="2027-03-31",
    )


def _finding() -> evidence.Finding:
    return evidence.Finding(
        kind="high SQL injection",
        method="POST",
        path="/search",
        status=200,
        quote="You have an error in your SQL syntax",
        at="2026-12-01T10:00:05+00:00",
    )


async def test_the_bundle_holds_the_allowance_the_requests_and_the_findings(tmp_path: Path) -> None:
    bus = _Bus()
    line = await evidence.leave(
        _context(tmp_path, bus),
        tool="security_scan",
        host="acme.com",
        scope=_scope(),
        started=_START,
        requests={"acme.com": 3},
        findings=(_finding(),),
    )
    written: Path = tmp_path / "evidence" / "acme.com-run_evidence.json"
    assert line.startswith("Evidence: evidence/acme.com-run_evidence.json — sha256 ")
    bundle = json.loads(_read(written))
    assert bundle["tool"] == "security_scan" and bundle["version"] == __version__
    assert bundle["host"] == "acme.com" and bundle["run_id"] == "run_evidence"
    assert bundle["started"] == "2026-12-01T10:00:00+00:00"
    assert bundle["ended"].startswith("20")
    assert bundle["scope"] == {
        "program": "HackerOne · Acme",
        "hosts": ["acme.com", "www.acme.com"],
        "note": "no scanners",
        "rate_limit_rps": 2.0,
        "exclude": ["/admin"],
        "expires": "2027-03-31",
        "source_url": "https://hackerone.com/acme",
    }
    assert bundle["requests"] == {"acme.com": 3}
    assert bundle["ports_probed"] is None
    assert bundle["findings"][0]["kind"] == "high SQL injection"
    assert bundle["findings"][0]["method"] == "POST"
    assert bundle["findings"][0]["path"] == "/search"
    assert bundle["findings"][0]["status"] == 200
    markdown = _read(tmp_path / "evidence" / "acme.com-run_evidence.md")
    assert "# Evidence — acme.com" in markdown
    assert "HackerOne · Acme" in markdown and "/search" in markdown
    assert bundle["sha256"][:12] in line
    assert [event[1] for event in bus.events] == [evidence.SCOPE_EVIDENCE_EVENT]


async def test_the_digest_is_recomputable_from_the_file(tmp_path: Path) -> None:
    await evidence.leave(
        _context(tmp_path, _Bus()),
        tool="recon",
        host="acme.com",
        scope=_scope(),
        started=_START,
        requests={"acme.com": 1},
        findings=(_finding(),),
    )
    bundle = json.loads(_read(tmp_path / "evidence" / "acme.com-run_evidence.json"))
    claimed: str = bundle["sha256"]
    bundle["sha256"] = ""
    canonical = json.dumps(bundle, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    assert hashlib.sha256(canonical.encode("utf-8")).hexdigest() == claimed
    # The digest is of the fields, not of this machine: the same bundle on another one digests the same.
    assert evidence.digest(evidence.Evidence.model_validate(bundle)) == claimed


async def test_a_bundle_written_twice_is_the_same_digest(tmp_path: Path) -> None:
    def build() -> evidence.Evidence:
        return evidence.Evidence(
            tool="recon",
            version="0.1.0",
            run_id="run_evidence",
            host="acme.com",
            started="2026-12-01T10:00:00+00:00",
            ended="2026-12-01T10:00:09+00:00",
            scope=evidence.snapshot_of(_scope()),
            requests={"acme.com": 1},
            findings=(_finding(),),
        )

    assert evidence.digest(build()) == evidence.digest(build())


def test_a_value_beside_a_password_a_token_or_a_cookie_is_replaced_before_a_quote_is_cut() -> None:
    text: str = (
        "Set-Cookie: sid=abc123; Path=/\n"
        'password=hunter2 {"api_key": "k-1", "csrf_token": "t-9"} Authorization: Bearer eyJhbGciOi\n'
        "You have an error in your SQL syntax"
    )
    quote: str = evidence.quote_of(text)
    for secret in ("abc123", "hunter2", "k-1", "t-9", "eyJhbGciOi"):
        assert secret not in quote
    assert "<hidden>" in quote
    assert "You have an error in your SQL syntax" in quote
    assert len(quote) <= 200


@pytest.mark.parametrize(
    "text",
    [
        '{"access_token":"s3cr3t-v4l","token_type":"bearer"}',
        "refresh_token=s3cr3t-v4l&next=/",
        "id_token: s3cr3t-v4l",
        "user_password=s3cr3t-v4l",
        "Set-Cookie: PHPSESSID=s3cr3t-v4l; path=/",
        "JSESSIONID=s3cr3t-v4l",
        "sessionid=s3cr3t-v4l",
        "sid=s3cr3t-v4l",
        "user_sid=s3cr3t-v4l",
        "ASP.NET_SessionId=s3cr3t-v4l",
        '{"sessionKey":"s3cr3t-v4l"}',
        "userSession=s3cr3t-v4l",
        "mysession=s3cr3t-v4l",
        "welcome eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.s3cr3t-v4l back",
        '<input type="hidden" name="csrf_token" value="s3cr3t-v4l">',
        "<input value='s3cr3t-v4l' type=hidden name=authenticity_token>",
        '<input name="password" type="password" value="s3cr3t-v4l">',
    ],
)
def test_a_name_that_holds_a_secret_word_anywhere_is_hidden_and_so_is_a_jwt(text: str) -> None:
    # The pre-push review: a name that only ends in a secret word, a session cookie's own name and a bare JWT passed.
    assert "s3cr3t-v4l" not in evidence.quote_of(text)


@pytest.mark.parametrize(
    "text", ["inside: plain-words", "assessment=plain-words", "sidebar=plain-words", "sidebarToggle=plain-words"]
)
def test_a_session_word_inside_an_ordinary_word_hides_nothing(text: str) -> None:
    # The pre-push review: ``sid`` and ``sess`` hid the values of ``inside`` and ``assessment``.
    assert "plain-words" in evidence.quote_of(text)


async def test_a_token_in_a_findings_path_does_not_reach_the_bundle(tmp_path: Path) -> None:
    ctx = _context(tmp_path, _Bus())
    found = evidence.Finding(kind="high Login bypass", method="POST", path="/login?token=s3cr3t-v4l", status=302)
    await evidence.leave(
        ctx,
        tool="security_scan",
        host="acme.com",
        scope=None,
        started=datetime(2026, 12, 1, 9, 0, tzinfo=UTC),
        requests={"acme.com": 1},
        findings=[found],
    )
    written: str = _read(tmp_path / "evidence" / "acme.com-run_evidence.json")
    assert "s3cr3t-v4l" not in written and "/login?token=<hidden>" in written


def test_a_quote_is_one_line_of_an_answer_and_cut() -> None:
    quote: str = evidence.quote_of("first line\n\n  second\tline  " + "x" * 400)
    assert quote.startswith("first line second line ")
    assert "\n" not in quote and "\t" not in quote
    assert len(quote) == 200


async def test_a_folder_that_cannot_be_written_costs_the_evidence_and_not_the_report(tmp_path: Path) -> None:
    (tmp_path / "evidence").write_text("not a folder", encoding="utf-8")
    bus = _Bus()
    line = await evidence.leave(
        _context(tmp_path, bus),
        tool="recon",
        host="acme.com",
        scope=_scope(),
        started=_START,
        requests={},
        findings=(),
    )
    assert line.startswith("Evidence not written:")
    assert bus.events == []


def test_a_host_of_the_owners_own_list_is_a_bundle_with_no_program() -> None:
    assert evidence.snapshot_of(None) == evidence.ScopeSnapshot()
