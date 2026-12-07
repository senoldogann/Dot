"""The two reads of a chat's helper runs (item 2738) and the one limit they answer to: the web's earlier turns read as
many as the helpers' route gives, Dot Next's view fewer, and neither more."""

import re
from pathlib import Path

from dotagent.server.thread_sync import MOST_HELPERS
from dotagent.server.views import MOST_HELPER_RUNS

_HISTORY_JS: Path = Path(__file__).resolve().parents[2] / "src" / "dotagent" / "server" / "static" / "js" / "history.js"


def _web_helper_runs() -> int:
    found: re.Match[str] | None = re.search(r"^const HELPER_RUNS = (\d+);$", _HISTORY_JS.read_text(), re.MULTILINE)
    assert found is not None, "history.js has no `const HELPER_RUNS = <n>;`"
    return int(found.group(1))


def test_the_web_reads_as_many_helper_runs_as_the_route_gives() -> None:
    assert _web_helper_runs() == MOST_HELPER_RUNS


def test_dot_nexts_view_reads_fewer_helper_runs_than_the_route_gives() -> None:
    assert 1 <= MOST_HELPERS < MOST_HELPER_RUNS
