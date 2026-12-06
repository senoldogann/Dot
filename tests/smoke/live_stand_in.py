"""Gemini Live's stand-in (item 2704): a local WebSocket server that speaks the part of the Live protocol Cadence
uses, so Talk's whole path (the page's client, the daemon's session and bridge, Cadence's conversation) runs with no
network and no key.

What it speaks, as Cadence's ``GeminiLiveConversation`` does: the first message is ``{"setup": ...}`` and is answered
``{"setupComplete": {}}``; then ``{"realtimeInput": {"audio": {"data": <base64 PCM16 16 kHz>, "mimeType": ...}}}``
chunks, and ``activityStart`` / ``activityEnd`` when the bridge decides the turns (Google's own detector disabled in
the setup). A turn is over at ``activityEnd``, or, when Google decides the turns, after ``QUIET_CHUNKS`` of silence
(the bridge sends zeros while its speech gate is closed) that follow speech. The answer is what Google sends back:
``inputTranscription``, ``modelTurn`` parts of ``inlineData`` audio (``audio/pcm;rate=24000``, a tone) and
``outputTranscription``, then ``turnComplete``. ``record`` keeps what arrived, to show where a path stops."""

import asyncio
import base64
import json
import math
import struct
from dataclasses import dataclass, field

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed

SPEAKER_RATE: int = 24_000
# 20 ms of the page's microphone is 640 bytes; this many all-zero chunks after speech end a turn Google decides.
QUIET_CHUNKS: int = 15
ANSWER_S: float = 1.5
# What the stand-in "heard" and "said" (the test only counts these; no word of an owner's is ever involved).
HEARD: str = "hello there"
SAID: str = "hi, this is the stand-in"


@dataclass
class LiveRecord:
    """What reached the stand-in from the daemon, and what it sent back."""

    key_headers: list[str] = field(default_factory=list)
    setups: list[dict[str, object]] = field(default_factory=list)
    audio_chunks: int = 0
    audio_bytes: int = 0
    # Chunks with sound in them (the gate sends zeros until it is sure a person talks).
    voiced_chunks: int = 0
    mime_types: set[str] = field(default_factory=set)
    activity_starts: int = 0
    activity_ends: int = 0
    answers: int = 0
    answer_bytes: int = 0
    closed: int = 0

    @property
    def own_turns(self) -> bool:
        """Whether the daemon decides the turns (Google's detector is disabled in its setup)."""
        for setup in self.setups:
            config: object = setup.get("realtimeInputConfig")
            if isinstance(config, dict) and config.get("automaticActivityDetection", {}).get("disabled"):
                return True
        return False


def tone(seconds: float, rate: int = SPEAKER_RATE, hertz: float = 330.0, level: float = 0.4) -> bytes:
    """A sine as PCM16 mono, what the stand-in "says"."""
    count: int = int(seconds * rate)
    return struct.pack(
        f"<{count}h", *(int(level * 32767 * math.sin(2 * math.pi * hertz * i / rate)) for i in range(count))
    )


async def _answer(socket: ServerConnection, record: LiveRecord) -> None:
    """One answer, as Google streams it: the words heard, audio in 40 ms pieces with the words said, then the end."""
    await socket.send(json.dumps({"serverContent": {"inputTranscription": {"text": HEARD}}}))
    pcm: bytes = tone(ANSWER_S)
    piece: int = SPEAKER_RATE * 2 // 25
    for offset in range(0, len(pcm), piece):
        part: dict[str, object] = {
            "inlineData": {
                "mimeType": f"audio/pcm;rate={SPEAKER_RATE}",
                "data": base64.b64encode(pcm[offset : offset + piece]).decode(),
            }
        }
        await socket.send(json.dumps({"serverContent": {"modelTurn": {"parts": [part]}}}))
        record.answer_bytes += len(pcm[offset : offset + piece])
        await asyncio.sleep(0.02)
    await socket.send(json.dumps({"serverContent": {"outputTranscription": {"text": SAID}}}))
    await socket.send(json.dumps({"serverContent": {"turnComplete": True}}))
    record.answers += 1


async def _serve(socket: ServerConnection, record: LiveRecord) -> None:
    record.key_headers.append(str(socket.request.headers.get("x-goog-api-key", "")))
    quiet: int = 0
    spoke: bool = False
    answering: asyncio.Task[None] | None = None
    try:
        async for raw in socket:
            message: dict[str, object] = json.loads(raw)
            if "setup" in message:
                setup: object = message["setup"]
                assert isinstance(setup, dict)
                record.setups.append(setup)
                await socket.send(json.dumps({"setupComplete": {}}))
                continue
            real: object = message.get("realtimeInput")
            if not isinstance(real, dict):
                continue
            if "activityStart" in real:
                record.activity_starts += 1
            if "activityEnd" in real:
                record.activity_ends += 1
                if answering is None or answering.done():
                    answering = asyncio.ensure_future(_answer(socket, record))
            audio: object = real.get("audio")
            if isinstance(audio, dict):
                data: bytes = base64.b64decode(str(audio["data"]))
                record.audio_chunks += 1
                record.audio_bytes += len(data)
                record.mime_types.add(str(audio.get("mimeType")))
                if any(data):
                    record.voiced_chunks += 1
                    spoke, quiet = True, 0
                elif spoke:
                    quiet += 1
                    if quiet >= QUIET_CHUNKS and not record.own_turns and (answering is None or answering.done()):
                        spoke, quiet = False, 0
                        answering = asyncio.ensure_future(_answer(socket, record))
    except ConnectionClosed:
        pass
    finally:
        record.closed += 1
        if answering is not None:
            answering.cancel()


async def start_live_stand_in(records: list[LiveRecord]) -> tuple[Server, str]:
    """Serve the stand-in on a free loopback port; the address Cadence's ``URL`` is pointed at. Each connection (each
    session Google would have, a reconnect too) is a record of its own, appended to ``records``."""

    async def handler(socket: ServerConnection) -> None:
        record: LiveRecord = LiveRecord()
        records.append(record)
        await _serve(socket, record)

    server: Server = await serve(handler, "127.0.0.1", 0)
    port: int = next(iter(server.sockets)).getsockname()[1]
    return server, f"ws://127.0.0.1:{port}/live"
