"""Dot: an always-on autonomous agent for macOS."""

import time

__version__ = "0.1.0"

# When Dot's code began in this process (monotonic seconds): the package is imported before any module of it, so the
# daemon's ``daemon_ready`` event (item 2303) counts from here, the interpreter's own start of a few milliseconds aside.
STARTED_AT: float = time.monotonic()
