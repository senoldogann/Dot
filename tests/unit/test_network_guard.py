"""The guard of tests/conftest.py keeps a test on this Mac unless it is marked to leave it (item 2593).

Each case runs in a pytest of its own, with tests/conftest.py as its conftest, so that the guard under test is the only
one: in this process the guard of this test is already in place, and a connection the inner test is allowed would
fail here instead.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

_ROOT: Path = Path(__file__).resolve().parents[2]
_COPIED: tuple[str, ...] = (
    "tests/conftest.py",
    "tests/quarantine_plugin.py",
    "tests/quarantine.toml",
    "scripts/quarantine.py",
)

_CASES = """
import _socket
import socket

import pytest


def test_off_this_mac_is_refused_and_fails_the_test():
    sock = socket.socket()
    try:
        with pytest.raises(OSError):
            sock.connect(("192.0.2.1", 9))
    finally:
        sock.close()


def test_a_name_is_refused_without_a_lookup():
    sock = socket.socket()
    try:
        assert sock.connect_ex(("example.com", 443)) != 0
    finally:
        sock.close()


def test_loopback_is_allowed():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    try:
        socket.create_connection(server.getsockname(), timeout=2).close()
        socket.create_connection(("localhost", server.getsockname()[1]), timeout=2).close()
    finally:
        server.close()


@pytest.mark.internet
def test_a_marked_test_is_not_guarded():
    assert socket.socket.connect is _socket.socket.connect
"""


def test_the_guard_fails_a_test_that_leaves_this_mac_and_lets_the_rest_be(tmp_path: Path) -> None:
    # The shared conftest loads the quarantine plugin and its list beside itself (tests/ and scripts/ under one root).
    for name in _COPIED:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(_ROOT / name, tmp_path / name)
    inner = tmp_path / "tests"
    (inner / "test_cases.py").write_text(_CASES, encoding="utf-8")
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-rA", "-p", "no:cacheprovider", "-p", "no:xdist", "-W", "ignore", "."],
        cwd=inner,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    out = run.stdout + run.stderr
    # The short summary of -rA: one "<OUTCOME> test_cases.py::<name>" line per outcome of each case.
    outcomes = {" ".join(line.split(" ")[:2]) for line in out.splitlines() if " test_cases.py::" in line}
    assert {
        "ERROR test_cases.py::test_off_this_mac_is_refused_and_fails_the_test",
        "ERROR test_cases.py::test_a_name_is_refused_without_a_lookup",
        "PASSED test_cases.py::test_loopback_is_allowed",
        "PASSED test_cases.py::test_a_marked_test_is_not_guarded",
    } <= outcomes, out
    assert not any(outcome.startswith("FAILED") for outcome in outcomes), out
    assert "('192.0.2.1', 9)" in out and "('example.com', 443)" in out, out
