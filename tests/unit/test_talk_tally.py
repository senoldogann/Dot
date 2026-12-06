"""What a Talk session counts of itself (item 2704): the page's microphone frames in, the voice's audio out, the turns
heard and said with their seconds, and the one word that says where a silent session stopped. Counts and seconds only:
no word of what was said is held, so none can be logged."""

import logging

from structlog.testing import capture_logs

from dotagent.voice.talk_logs import LOGGER, CadenceLines, bridge_cadence_logs
from dotagent.voice.talk_tally import SPEAKER_BYTES_PER_S, Tally, Turn

FRAME: bytes = b"\x01\x00" * 320


def _gate(tally: Tally, is_open: bool, now: float) -> Turn | None:
    return tally.text({"type": "gate", "open": is_open}, now)


def _speech(tally: Tally, phase: str, now: float) -> Turn | None:
    return tally.text({"type": "speech", "phase": phase, "id": 1}, now)


def test_a_session_that_got_no_frame_from_the_page_says_so() -> None:
    tally: Tally = Tally(10.0)
    assert (tally.silence(), tally.verdict()) == ("no_frames", "page_sent_nothing")
    assert tally.line(15.0)["first_frame_s"] == -1.0


def test_frames_of_zeros_are_a_microphone_that_gives_nothing() -> None:
    tally: Tally = Tally(0.0)
    assert tally.mic(bytes(640), 1.0) is True
    assert tally.mic(bytes(640), 1.02) is False
    assert (tally.frames_in, tally.frames_zero, tally.bytes_in) == (2, 2, 1280)
    assert (tally.silence(), tally.verdict()) == ("mic_silent", "mic_silent")
    tally.mic(FRAME, 1.04)
    assert (tally.frames_zero, tally.silence()) == (2, None)


def test_the_verdict_names_the_first_hop_that_gave_nothing() -> None:
    tally: Tally = Tally(0.0)
    tally.mic(FRAME, 1.0)
    assert tally.verdict() == "nothing_heard"
    _gate(tally, True, 2.0)
    assert tally.verdict() == "no_answer"
    assert tally.audio(4800, 3.0) is True
    assert tally.audio(4800, 3.1) is False
    assert tally.verdict() == "talked"


def test_a_turn_heard_and_a_turn_said_end_with_their_seconds() -> None:
    tally: Tally = Tally(0.0)
    assert _gate(tally, True, 2.0) is None
    assert _gate(tally, True, 2.1) is None
    assert _gate(tally, False, 3.5) == Turn("heard", 1.5)
    assert _gate(tally, False, 3.6) is None
    assert _speech(tally, "start", 4.0) is None
    assert _speech(tally, "end", 6.0) == Turn("said", 2.0)
    assert (tally.heard_turns, tally.said_turns, tally.heard_s(10.0)) == (1, 1, 1.5)


def test_a_turn_still_open_counts_to_the_end_of_the_session() -> None:
    tally: Tally = Tally(0.0)
    _gate(tally, True, 2.0)
    assert tally.heard_s(5.0) == 3.0


def test_the_line_of_a_session_is_counts_and_seconds_and_no_words() -> None:
    tally: Tally = Tally(0.0)
    tally.mic(FRAME, 0.5)
    _gate(tally, True, 1.0)
    _gate(tally, False, 2.0)
    tally.audio(SPEAKER_BYTES_PER_S * 2, 3.0)
    tally.text({"type": "caption", "who": "user", "text": "private words", "final": True}, 3.5)
    tally.text({"type": "caption", "who": "agent", "text": "more private words", "final": False}, 3.6)
    tally.text({"type": "caption", "who": "agent", "text": "more private words", "final": True}, 3.7)
    line = tally.line(4.0)
    assert line == {
        "verdict": "talked",
        "frames_in": 1,
        "bytes_in": 640,
        "frames_zero": 0,
        "frames_out": 1,
        "bytes_out": SPEAKER_BYTES_PER_S * 2,
        "heard_turns": 1,
        "heard_s": 1.0,
        "said_turns": 0,
        "said_s": 2.0,
        "captions_user": 1,
        "captions_agent": 1,
        "first_frame_s": 0.5,
        "first_audio_s": 3.0,
    }
    assert "private" not in str(line)


def test_cadences_lines_reach_dots_log_at_their_own_level() -> None:
    """Cadence logs through the standard library, which nothing of Dot's read: its lines were lost below a warning."""
    logger: logging.Logger = logging.getLogger(LOGGER)
    before: list[logging.Handler] = list(logger.handlers)
    level: int = logger.level
    try:
        bridge_cadence_logs()
        bridge_cadence_logs()
        assert [handler for handler in logger.handlers if isinstance(handler, CadenceLines)] != []
        assert len([handler for handler in logger.handlers if isinstance(handler, CadenceLines)]) == 1
        with capture_logs() as logs:
            logging.getLogger("cadence.local").info("Gemini Live session ready %.0f ms", 412.0)
            logging.getLogger("cadence.local").warning("Gemini Live connection failed: %s", "ConnectionResetError")
            logging.getLogger("cadence.local").error("x" * 1000)
            logging.getLogger("cadence.local").debug("not kept")
    finally:
        logger.handlers[:] = before
        logger.setLevel(level)
    assert [(line["event"], line["log_level"], line["logger"]) for line in logs] == [
        ("cadence_voice", "info", "cadence.local"),
        ("cadence_voice", "warning", "cadence.local"),
        ("cadence_voice", "error", "cadence.local"),
    ]
    assert logs[0]["line"] == "Gemini Live session ready 412 ms"
    assert logs[1]["line"] == "Gemini Live connection failed: ConnectionResetError"
    assert len(logs[2]["line"]) == 300
