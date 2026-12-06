"""What a Talk session heard and said, as counts and durations, never words (item 2704).

A session that ended with nothing to show for it used to look like one that went well: ``voice_session_started``, then
``voice_session_ended`` with no error. The tally is what the daemon saw of each hop, so the end of a session says where
a silent one stopped: the page's microphone frames in, the model's audio frames out, the turns the speech gate heard
and the turns the model said, and the one word of :func:`verdict` that sums them up.
"""

from dataclasses import dataclass
from typing import Literal

# 16 kHz mono 16-bit, what the page's microphone sends; 24 kHz mono 16-bit, what Gemini Live's voice sends back.
MIC_BYTES_PER_S: int = 32_000
SPEAKER_BYTES_PER_S: int = 48_000

type Verdict = Literal["talked", "page_sent_nothing", "mic_silent", "nothing_heard", "no_answer"]
type Silence = Literal["no_frames", "mic_silent"]


@dataclass(frozen=True)
class Turn:
    """A stretch of speech that just ended: ``heard`` (the gate heard the owner) or ``said`` (the voice spoke)."""

    kind: Literal["heard", "said"]
    seconds: float


class Tally:
    """The counts of one session; ``now`` is the session loop's clock, in seconds."""

    def __init__(self, now: float) -> None:
        self.opened: float = now
        self.frames_in: int = 0
        self.bytes_in: int = 0
        # Frames of nothing but zeros: a muted or denied microphone, or the page's own silence under the voice.
        self.frames_zero: int = 0
        self.first_frame: float | None = None
        self.frames_out: int = 0
        self.bytes_out: int = 0
        self.first_audio: float | None = None
        self.heard_turns: int = 0
        self.said_turns: int = 0
        self.captions_user: int = 0
        self.captions_agent: int = 0
        self._heard_s: float = 0.0
        self._heard_from: float | None = None
        self._said_from: float | None = None

    def mic(self, data: bytes, now: float) -> bool:
        """Count a microphone frame; true for the session's first."""
        first: bool = self.first_frame is None
        if first:
            self.first_frame = now
        self.frames_in += 1
        self.bytes_in += len(data)
        if data.count(0) == len(data):
            self.frames_zero += 1
        return first

    def audio(self, size: int, now: float) -> bool:
        """Count a piece of the voice's audio sent to the page; true for the session's first."""
        first: bool = self.first_audio is None
        if first:
            self.first_audio = now
        self.frames_out += 1
        self.bytes_out += size
        return first

    def text(self, message: dict[str, object], now: float) -> Turn | None:
        """Read a control message the session sends the page: when the gate opens or closes on the owner's voice, and
        when the voice starts or stops speaking. The turn that ended, if one did."""
        kind: object = message.get("type")
        if kind == "gate":
            if message.get("open") is True and self._heard_from is None:
                self.heard_turns += 1
                self._heard_from = now
            elif message.get("open") is False and self._heard_from is not None:
                seconds: float = now - self._heard_from
                self._heard_from = None
                self._heard_s += seconds
                return Turn("heard", seconds)
        elif kind == "speech":
            if message.get("phase") == "start" and self._said_from is None:
                self.said_turns += 1
                self._said_from = now
            elif message.get("phase") == "end" and self._said_from is not None:
                seconds = now - self._said_from
                self._said_from = None
                return Turn("said", seconds)
        elif kind == "caption" and message.get("final") is True:
            if message.get("who") == "user":
                self.captions_user += 1
            else:
                self.captions_agent += 1
        return None

    def silence(self) -> Silence | None:
        """Why the page's microphone gave the session nothing to hear, so far: no frame at all, or only zeros."""
        if self.frames_in == 0:
            return "no_frames"
        if self.frames_zero == self.frames_in:
            return "mic_silent"
        return None

    def heard_s(self, now: float) -> float:
        return self._heard_s + (0.0 if self._heard_from is None else now - self._heard_from)

    def verdict(self) -> Verdict:
        """The session in one word, from the first hop that gave nothing."""
        silence: Silence | None = self.silence()
        if silence == "no_frames":
            return "page_sent_nothing"
        if silence == "mic_silent":
            return "mic_silent"
        if self.heard_turns == 0:
            return "nothing_heard"
        if self.frames_out == 0:
            return "no_answer"
        return "talked"

    def line(self, now: float) -> dict[str, int | float | str]:
        """The fields of ``voice_session_ended``: counts and seconds, never a word of the owner's or of the voice's."""
        return {
            "verdict": self.verdict(),
            "frames_in": self.frames_in,
            "bytes_in": self.bytes_in,
            "frames_zero": self.frames_zero,
            "frames_out": self.frames_out,
            "bytes_out": self.bytes_out,
            "heard_turns": self.heard_turns,
            "heard_s": round(self.heard_s(now), 1),
            "said_turns": self.said_turns,
            "said_s": round(self.bytes_out / SPEAKER_BYTES_PER_S, 1),
            "captions_user": self.captions_user,
            "captions_agent": self.captions_agent,
            "first_frame_s": -1.0 if self.first_frame is None else round(self.first_frame - self.opened, 1),
            "first_audio_s": -1.0 if self.first_audio is None else round(self.first_audio - self.opened, 1),
        }
