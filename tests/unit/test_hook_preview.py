"""The preview of a hook's setup (item 2869): a sample call is built from the named fields only, a secret in it is
shown masked as a real call's is, the answer starts no work and writes no file, and a phone's key may not ask for it."""

from pathlib import Path
from typing import cast

import httpx
import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from dotagent.core.errors import DotError, InvalidValueError
from dotagent.core.paths import hooks_path
from dotagent.core.types import JsonObject
from dotagent.hooks.model import field_value
from dotagent.hooks.preview import HookPreview, PreviewDraft, hook_preview, sample_body
from dotagent.server.context import ServerContext
from dotagent.server.guard import needs_main_token
from dotagent.server.routes_hooks import hooks_router


def _preview(fields: tuple[str, ...], template: str = "", binding: str = "schedule") -> HookPreview:
    return hook_preview(PreviewDraft.model_validate({"fields": fields, "template": template, "binding": binding}))


def test_the_sample_holds_each_named_field_at_its_path_and_nothing_else() -> None:
    body: JsonObject = sample_body(("title", "pull_request.title", "pull_request.user.email", "repository.id"))
    assert set(body) == {"title", "pull_request", "repository"}
    assert field_value(body, "pull_request.title") == "Sample title"
    assert field_value(body, "pull_request.user.email") == "alex@example.com"
    assert field_value(body, "repository.id") == 42
    assert sample_body(()) == {}


def test_a_field_inside_another_named_one_is_kept_whichever_comes_first() -> None:
    for fields in (("a", "a.b"), ("a.b", "a")):
        assert field_value(sample_body(fields), "a.b") == "Sample b"


def test_a_secret_in_a_field_is_masked_and_the_rest_is_kept_as_it_is() -> None:
    preview: HookPreview = _preview(("title", "deploy.token", "html_url"))
    states: dict[str, str] = {each.path: each.state for each in preview.fields}
    assert states == {"title": "kept", "deploy.token": "masked", "html_url": "kept"}
    assert preview.masks == 1
    token = next(each for each in preview.fields if each.path == "deploy.token")
    assert token.sent.startswith("sk-")
    assert token.sent not in token.shown and "***" in token.shown
    # What the run is given is the masked one, inside the fence, never the sample's secret.
    assert token.sent not in preview.words
    assert 'title: "Sample title"' in preview.words


def test_the_words_are_those_a_real_call_gives_with_the_template_in_brackets() -> None:
    preview: HookPreview = _preview(("title",), "Summarise {title}.")
    assert "[title]" in preview.words and "Summarise [title]." in preview.words
    assert "Sample title" in preview.words
    assert "Sample title" not in preview.words.split("What you asked for")[1]


def test_a_hook_that_names_no_field_says_so_and_a_bots_hook_needs_its_template() -> None:
    assert "this hook names no fields" in _preview(()).words
    with pytest.raises(InvalidValueError):
        _preview((), "", "agent")
    with pytest.raises(InvalidValueError):
        _preview(("title",), "Do {other}.")
    with pytest.raises(InvalidValueError):
        _preview(("bad path",))


class _Runtime:
    store: None = None


class _Context:
    runtime: _Runtime = _Runtime()
    manager: None = None
    scheduler: None = None


async def test_the_route_answers_a_preview_before_a_hooks_own_address_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DOT_HOME", str(tmp_path))
    app: FastAPI = FastAPI()
    app.include_router(hooks_router(cast(ServerContext, _Context()), lambda _error: 422))

    @app.exception_handler(DotError)
    async def refuse(_request: Request, error: DotError) -> JSONResponse:
        return JSONResponse({"message": str(error)}, status_code=422)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://dot") as client:
        sent: httpx.Response = await client.post(
            "/api/hooks/preview", json={"name": "CI", "fields": ["title", "token"], "template": "Look at {title}."}
        )
        refused: httpx.Response = await client.post("/api/hooks/preview", json={"fields": ["not a path"]})
    assert sent.status_code == 200
    answer: dict[str, object] = sent.json()
    assert [row["state"] for row in cast(list[dict[str, str]], answer["fields"])] == ["kept", "masked"]
    assert answer["masks"] == 1
    assert refused.status_code == 422
    assert not hooks_path().exists()


def test_the_preview_is_a_way_into_hooks_so_a_phones_key_is_refused() -> None:
    assert needs_main_token("/api/hooks/preview")
