"""``generate_image`` editing an attached picture (item 2911) through the real router, connector and attachment store,
against a stand-in of the Gemini API on this machine that answers with the recorded shape of its answer: the request
carries the attached picture and the instruction, the edited PNG is saved and shown, the call is recorded as an
``image`` call, and a picture that is no attachment of the owner's, or an attachment that is no picture, is refused
before anything is sent. No live call is made."""

import base64
import io
import json
import threading
from collections.abc import AsyncIterator, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import pytest_asyncio
from PIL import Image
from test_browser_eval import _run_context

from dotagent.agent.attachments import StoredAttachment, store_attachment
from dotagent.config import load_config
from dotagent.core.errors import ToolInputError
from dotagent.core.types import JsonObject
from dotagent.llm.google import GoogleProvider
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.store.models import EventRecord
from dotagent.tools.base import PreparedCall, ToolResult
from dotagent.tools.context import ToolContext

pytestmark = pytest.mark.asyncio(loop_scope="module")

_ANSWER: bytes = (Path(__file__).parents[1] / "fixtures" / "gemini_image_answer.json").read_bytes()
_seen: list[tuple[str, dict[str, str], JsonObject]] = []


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        body: JsonObject = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _seen.append((self.path, {name.lower(): value for name, value in self.headers.items()}, body))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(_ANSWER)))
        self.end_headers()
        self.wfile.write(_ANSWER)

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture(scope="module")
def gemini() -> Iterator[str]:
    server: ThreadingHTTPServer = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread: threading.Thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/v1"
    server.shutdown()
    server.server_close()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory, gemini: str) -> AsyncIterator[Runtime]:
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(f'[providers.google]\nimage_base_url = "{gemini}"\n', encoding="utf-8")
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    patch.delenv("GOOGLE_API_KEY", raising=False)
    built: Runtime = await build_runtime(load_config(home / "config.toml"))
    await built.router.register("google", GoogleProvider(built.config.providers.google, "key-for-the-test"))
    try:
        yield built
    finally:
        await close_runtime(built)
        patch.undo()


def _attached(runtime: Runtime, name: str, media_type: str, data: bytes) -> StoredAttachment:
    return store_attachment(runtime.workspace, name, media_type, data)


def _png() -> bytes:
    buffer: io.BytesIO = io.BytesIO()
    Image.new("RGB", (20, 10), (10, 120, 200)).save(buffer, format="PNG")
    return buffer.getvalue()


def _written(path: Path) -> Path:
    path.write_bytes(_png())
    return path


async def test_an_attached_picture_is_sent_with_the_instruction_and_the_edit_is_saved_shown_and_recorded(
    runtime: Runtime,
) -> None:
    original: bytes = _png()
    attached: StoredAttachment = _attached(runtime, "him.png", "image/png", original)
    ctx: ToolContext = await _run_context(runtime)
    sent: int = len(_seen)
    prepared: PreparedCall = await runtime.registry.tools["generate_image"].prepare(
        {"path": "photos/him-hat.png", "photo": "put a hat on him", "image": attached.path}, ctx
    )
    assert (prepared.action.kind, prepared.action.risk) == ("write", "low")
    result: ToolResult = await prepared.run(ctx)
    assert not result.is_error, result.text
    assert len(_seen) == sent + 1
    path, headers, body = _seen[-1]
    assert path == "/v1/models/gemini-3.1-flash-lite-image:generateContent"
    assert headers["x-goog-api-key"] == "key-for-the-test"
    assert body == {
        "contents": [
            {
                "parts": [
                    {"text": "put a hat on him"},
                    {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(original).decode()}},
                ]
            }
        ],
        "generationConfig": {"responseModalities": ["IMAGE"]},
    }
    saved: Image.Image = Image.open(ctx.workspace / "photos" / "him-hat.png")
    assert saved.format == "PNG" and saved.size == (12, 8)
    assert len(result.shown_images) == 1
    assert "an edit of him.png from google:gemini-3.1-flash-lite-image" in result.text
    calls: list[EventRecord] = await runtime.store.events_of_kind(ctx.run_id, "model_call", 10)
    assert [(event.data["purpose"], event.data["model"]) for event in calls] == [
        ("image", "google:gemini-3.1-flash-lite-image")
    ]
    assert (await runtime.store.get_run(ctx.run_id)).output_tokens == 1120


async def test_the_attachments_id_names_it_as_well_as_its_path(runtime: Runtime) -> None:
    attached: StoredAttachment = _attached(runtime, "by-id.png", "image/png", _png())
    ctx: ToolContext = await _run_context(runtime)
    sent: int = len(_seen)
    prepared: PreparedCall = await runtime.registry.tools["generate_image"].prepare(
        {"path": "photos/by-id.png", "photo": "make it brighter", "image": attached.id}, ctx
    )
    result: ToolResult = await prepared.run(ctx)
    assert not result.is_error, result.text
    assert len(_seen) == sent + 1


async def test_a_file_that_is_no_attachment_of_the_owner_is_never_sent(runtime: Runtime, tmp_path: Path) -> None:
    elsewhere: Path = _written(tmp_path / "private.png")
    inside: Path = _written(runtime.workspace / "made.png")
    ctx: ToolContext = await _run_context(runtime)
    sent: int = len(_seen)
    for ref in (str(elsewhere), str(inside), "made.png", "att_nope_abcdef"):
        prepared: PreparedCall = await runtime.registry.tools["generate_image"].prepare(
            {"path": "photos/no.png", "photo": "brighter", "image": ref}, ctx
        )
        with pytest.raises(ToolInputError):
            await prepared.run(ctx)
    assert len(_seen) == sent
    assert not (ctx.workspace / "photos" / "no.png").exists()


async def test_an_attachment_that_is_no_picture_is_refused_and_nothing_is_sent(runtime: Runtime) -> None:
    note: StoredAttachment = _attached(runtime, "plan.txt", "text/plain", b"the plan")
    ctx: ToolContext = await _run_context(runtime)
    sent: int = len(_seen)
    prepared: PreparedCall = await runtime.registry.tools["generate_image"].prepare(
        {"path": "photos/plan.png", "photo": "brighter", "image": note.path}, ctx
    )
    with pytest.raises(ToolInputError, match="only a picture can be edited"):
        await prepared.run(ctx)
    assert len(_seen) == sent
