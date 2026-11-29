"""A stand-in Ollama server on this Mac (item 2203): a real HTTP server on 127.0.0.1 that lists models, describes them
and pulls one with Ollama's progress lines; its registry refuses one name, as ollama.com's did on 2026-11-29. No
network beyond this Mac."""

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

EMBEDDER: str = "bge-m3:latest"
# A name whose pull the stand-in's registry refuses, and its words.
REFUSED: str = "refused:cloud"
REFUSAL: str = "pull model manifest: 503 Service Unavailable"


class OllamaState:
    """What the stand-in server holds: the models it lists, and the pulls it was asked for."""

    def __init__(self) -> None:
        self.installed: list[str] = [EMBEDDER]
        self.pulled: list[str] = []
        self.lock: threading.Lock = threading.Lock()


def _handler(state: OllamaState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def _json(self, status: int, body: object) -> None:
            data: bytes = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            with state.lock:
                listed: list[str] = list(state.installed)
            self._json(200, {"models": [{"name": name} for name in listed]})

        def do_POST(self) -> None:
            asked: dict[str, str] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            model: str = asked["model"]
            if self.path not in ("/api/show", "/api/pull"):
                self._json(404, {"error": f"the stand-in does not serve {self.path}"})
                return
            if self.path == "/api/show":
                caps: list[str] = ["embedding"] if model == EMBEDDER else ["completion", "tools"]
                self._json(200, {"capabilities": caps, "model_info": {"x.context_length": 32768}})
                return
            with state.lock:
                state.pulled.append(model)
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            lines: list[dict[str, object]] = [{"status": "pulling manifest"}]
            if model == REFUSED:
                lines.append({"error": REFUSAL})
            else:
                lines += [
                    {"status": "pulling 9f1c", "digest": "9f1c", "total": 2048, "completed": 1024},
                    {"status": "pulling 9f1c", "digest": "9f1c", "total": 2048, "completed": 2048},
                    {"status": "verifying sha256 digest"},
                    {"status": "writing manifest"},
                    {"status": "success"},
                ]
                with state.lock:
                    state.installed.append(model)
            for line in lines:
                self.wfile.write(json.dumps(line).encode() + b"\n")
                self.wfile.flush()

    return Handler


@contextmanager
def ollama_stand_in() -> Iterator[tuple[OllamaState, str]]:
    """The stand-in's state and its address, while it serves."""
    state: OllamaState = OllamaState()
    server: ThreadingHTTPServer = ThreadingHTTPServer(("127.0.0.1", 0), _handler(state))
    thread: threading.Thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield state, f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
