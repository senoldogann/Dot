"""The pytest side of the quarantine of flaky tests (tests/quarantine.toml, scripts/quarantine.py).

tests/conftest.py registers :class:`QuarantinePlugin` with the list's entries. Each collected test the list names is
marked ``xfail(strict=False)``: it still runs, a failure (or an error in its setup) is an xfail that does not fail the
run, and a pass is an xpass that counts as one. The run's summary then lists the quarantined tests that failed and
those that passed, and on GitHub Actions each failure is also a warning, so a quarantined failure is reported, never
hidden.
"""

import importlib.util
import os
from pathlib import Path
from types import ModuleType
from typing import Protocol

import pytest

# What a quarantined test's xfail reason starts with: the summary finds them by it.
REASON_PREFIX: str = "quarantined (tests/quarantine.toml)"


def _load_quarantine() -> ModuleType:
    """scripts/quarantine.py, loaded by its path (scripts/ is no package)."""
    path: Path = Path(__file__).resolve().parents[1] / "scripts" / "quarantine.py"
    spec = importlib.util.spec_from_file_location("quarantine", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"{path} cannot be loaded")
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


quarantine: ModuleType = _load_quarantine()


class Entry(Protocol):
    """What the plugin reads of a list entry (scripts/quarantine.py's ``Entry``)."""

    @property
    def reason(self) -> str: ...


class QuarantinePlugin:
    """Marks the quarantined tests ``xfail(strict=False)`` and reports how each ended."""

    def __init__(self, entries: tuple[Entry, ...]) -> None:
        self._entries: tuple[Entry, ...] = entries

    def pytest_collection_modifyitems(self, items: list[pytest.Item]) -> None:
        for item in items:
            entry: Entry | None = quarantine.pytest_entry(self._entries, item.nodeid)
            if entry is not None:
                item.add_marker(pytest.mark.xfail(reason=f"{REASON_PREFIX}: {entry.reason}", strict=False))

    def pytest_terminal_summary(self, terminalreporter: pytest.TerminalReporter) -> None:
        def quarantined(kind: str) -> list[str]:
            return sorted(
                {
                    str(report.nodeid)
                    for report in terminalreporter.stats.get(kind, [])
                    if str(getattr(report, "wasxfail", "")).startswith(REASON_PREFIX)
                }
            )

        failed: list[str] = quarantined("xfailed")
        passed: list[str] = quarantined("xpassed")
        if not failed and not passed:
            return
        terminalreporter.section("quarantined tests (tests/quarantine.toml)")
        for nodeid in failed:
            terminalreporter.write_line(f"quarantined, failed (does not fail the run): {nodeid}")
        for nodeid in passed:
            terminalreporter.write_line(f"quarantined, passed: {nodeid}")
        if os.environ.get("GITHUB_ACTIONS") == "true":
            for nodeid in failed:
                terminalreporter.write_line(f"::warning title=quarantined::{nodeid} failed; it is quarantined")
