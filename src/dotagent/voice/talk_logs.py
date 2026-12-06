"""Cadence's own log lines in Dot's log (item 2704).

Cadence writes with the standard library's ``logging`` (``cadence.local``: "Gemini Live session ready", "turn over",
"first audio ... after the turn was handed over", "work called", "playback ran dry"), and Dot logs with structlog to its
own file. Nothing joined the two, so every line of Cadence's below a warning was dropped, and a session with no sound
back looked like one in which nothing had happened. A handler on the ``cadence`` logger puts each of its lines in Dot's
log as ``cadence_voice`` with the line as a field. Cadence's lines say counts, times and decisions, never the words
spoken, and its key goes in a header, never in an address, so none of them holds a secret.
"""

import logging

from dotagent.core.logs import get_logger

log = get_logger(__name__)

LOGGER: str = "cadence"
# The longest line of Cadence's kept: its own lines are short, an exception's text may not be.
_LINE_CHARS: int = 300


class CadenceLines(logging.Handler):
    """Hands each record of Cadence's to Dot's log, at its own level."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            line: str = record.getMessage()[:_LINE_CHARS]
            if record.levelno >= logging.ERROR:
                log.error("cadence_voice", logger=record.name, line=line)
            elif record.levelno >= logging.WARNING:
                log.warning("cadence_voice", logger=record.name, line=line)
            else:
                log.info("cadence_voice", logger=record.name, line=line)
        except Exception:  # noqa: BLE001 - a log line never breaks the session that wrote it
            self.handleError(record)


def bridge_cadence_logs() -> None:
    """Put Cadence's lines, from INFO up, in Dot's log; once, however many sessions start."""
    logger: logging.Logger = logging.getLogger(LOGGER)
    if any(isinstance(handler, CadenceLines) for handler in logger.handlers):
        return
    logger.addHandler(CadenceLines())
    logger.setLevel(logging.INFO)
