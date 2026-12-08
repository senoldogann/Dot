"""``generate_image`` (item 1969): a picture the run makes and saves as a PNG in its workspace, shown in the chat.

Three ways, and no key of its own:

- **Drawn**: the run writes an SVG or a static HTML page and Dot's own browser draws it at the size asked
  (:meth:`dotagent.browser.session.BrowserSession.render_image`). It works for every model and needs nothing: logos,
  diagrams, social cards, covers, simple illustrations, charts.
- **Photo**: a picture model's, only through the key the owner already has: Gemini's picture model on
  ``GOOGLE_API_KEY`` (:meth:`dotagent.llm.google.GoogleProvider.generate_image`). With no key the tool says so and names
  the drawn way; it never draws instead by itself, and never asks for another key.
- **Edit** (item 2911): the photo path with ``image``, a picture the owner attached to a message. The same Gemini model
  and key are sent that picture with the words of ``photo`` as the change asked of it, and the answer is saved and shown
  like a photo. Only a picture stored in the attachment store (``<workspace>/attachments/<id>/``, its ``meta.json`` of
  kind ``image``) can be sent, never a file named by any other path. That folder is inside the run's workspace, so a run
  that writes an attachment's folder there itself can send that picture too: the check is where the file is kept, not
  who attached it (the store holds no list of a chat's own attachments to check an id against).

The page of a drawn picture is the run's own writing: its scripts are barred by a content security policy put first in
the page, and the browser refuses every request it makes, so a page loads what it holds inline only (``data:``
addresses for pictures and fonts). An SVG is drawn as a picture (``<img>``), which loads nothing and runs nothing.
"""

import asyncio
import base64
import os
import re
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Self

from pydantic import Field, StringConstraints, model_validator

from dotagent.core.errors import (
    MissingSecretError,
    NotFoundError,
    ProviderAccessError,
    ProviderAuthError,
    ProviderQuotaError,
    ToolExecutionError,
    ToolInputError,
)
from dotagent.core.held import open_regular, workspace_folder
from dotagent.core.images import EncodedImage, encode_image, png_of, png_size
from dotagent.llm.calls import CallOrigin
from dotagent.llm.google_image import ASPECT_RATIO_PATTERN, GeneratedImage, ImageRequest, SourceImage
from dotagent.llm.types import ImageData
from dotagent.policy.paths import expand_path
from dotagent.policy.types import ActionInfo
from dotagent.tools.base import ACTING_MODES, RegisteredTool, ToolArgs, ToolResult, fail, make_path_tool, ok_with_images
from dotagent.tools.context import ToolContext
from dotagent.tools.files import atomic_write_bytes, journal_for, write_action

if TYPE_CHECKING:
    from dotagent.agent.attachments import StoredAttachment

GENERATE_IMAGE_TOOL: str = "generate_image"
# The most a drawn picture is on a side, and the most characters of the drawing the run writes.
MAX_SIDE: int = 4096
MIN_SIDE: int = 64
DRAWING_MAX_CHARS: int = 400_000
PHOTO_PROMPT_MAX_CHARS: int = 4_000
# What the model that made the picture is shown of it: the longest side and the JPEG quality, so that a 4096-pixel card
# does not fill its window; the owner and the file keep the picture whole.
_MODEL_VIEW_EDGE: int = 1024
_MODEL_VIEW_QUALITY: int = 80
# An edit sends the attached picture as it is when it is a kind Gemini reads and no larger than this (a request holds
# the picture as base64, a third larger, and Google takes about 20 MB of one); else it is redrawn as a JPEG of at most
# ``_EDIT_EDGE`` pixels a side.
_EDIT_MAX_BYTES: int = 7 * 1024 * 1024
_EDIT_EDGE: int = 2048
_EDIT_QUALITY: int = 90
_EDIT_TYPES: frozenset[str] = frozenset({"image/png", "image/jpeg", "image/webp"})
_ATTACHMENT_ID: re.Pattern[str] = re.compile(r"att_[0-9a-z]+_[0-9a-f]+")
# A page may load nothing but what it holds: no script, no network, pictures and fonts only as data: addresses.
_POLICY: str = (
    "default-src 'none'; script-src 'none'; img-src data:; font-src data:; style-src 'unsafe-inline'; "
    "media-src 'none'; connect-src 'none'; object-src 'none'; frame-src 'none'; form-action 'none'"
)

_DESCRIPTION: str = (
    "Make a PNG in the workspace; it shows in the chat. DRAW by default: svg (with a viewBox) or html "
    "(static, no scripts, no web addresses) for a logo, diagram, card, icon or chart; you see it and can "
    "redraw. photo (words) is for a photo-like image only: needs the owner's GOOGLE_API_KEY on a billed "
    "project, never draws instead; with image (an attachment's path or id) it edits that one. Give "
    "exactly one of svg, html, photo."
)


class GenerateImageArgs(ToolArgs):
    path: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = Field(
        description="Where to save it: a .png path."
    )
    svg: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=DRAWING_MAX_CHARS)] | None = (
        Field(default=None, description="An SVG document.")
    )
    html: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=DRAWING_MAX_CHARS)] | None
    ) = Field(default=None, description="A static HTML page.")
    photo: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=PHOTO_PROMPT_MAX_CHARS)] | None
    ) = Field(default=None, description="The photo, described.")
    image: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1_000)] | None = Field(
        default=None,
        description="With photo: the owner's attached picture to change, by its path as shown or its id (att_...).",
    )
    width: int = Field(default=1024, ge=MIN_SIDE, le=MAX_SIDE, description="Pixels, for svg or html.")
    height: int = Field(default=1024, ge=MIN_SIDE, le=MAX_SIDE, description="Pixels, for svg or html.")
    aspect_ratio: Annotated[str, StringConstraints(pattern=ASPECT_RATIO_PATTERN)] | None = Field(
        default=None, description="A photo's shape: 1:1, 16:9, 9:16, 4:3, 3:2."
    )

    @model_validator(mode="after")
    def one_source(self) -> Self:
        given: int = sum(source is not None for source in (self.svg, self.html, self.photo))
        if given != 1:
            raise ValueError("give exactly one of svg, html or photo")
        if not self.path.lower().endswith(".png"):
            raise ValueError("path must end in .png: pictures are saved as PNG")
        sized: bool = bool({"width", "height"} & self.model_fields_set)
        if self.photo is not None and sized:
            raise ValueError("width and height are for a drawn picture; a photo takes aspect_ratio")
        if self.image is not None and self.photo is None:
            raise ValueError("image is the picture to change: give the change asked of it as photo")
        if self.photo is None and self.aspect_ratio is not None:
            raise ValueError("aspect_ratio is for a photo; a drawn picture takes width and height")
        return self


def _svg_page(svg: str, width: int, height: int) -> str:
    """The SVG as a picture of the page's size: an ``<img>``, which neither loads nor runs anything the SVG names."""
    if "<svg" not in svg[:2000].lower():
        raise ToolInputError("svg is not an SVG document: it must hold an <svg> element", {"start": svg[:80]})
    encoded: str = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f'<img src="data:image/svg+xml;base64,{encoded}" width="{width}" height="{height}" alt="">'


def drawn_page(svg: str | None, html: str | None, width: int, height: int) -> str:
    """The page the browser draws for a drawn picture: the policy that bars scripts and requests first, a white
    ground of the picture's size, then the run's SVG (as an image) or its HTML as it wrote it. A policy of the run's own
    can only narrow this one: every policy of a page applies."""
    if (svg is None) == (html is None):
        raise ToolInputError("give the drawing as svg or as html, one of the two", {})
    body: str = _svg_page(svg, width, height) if svg is not None else (html or "")
    return (
        f'<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{_POLICY}">'
        f"<style>html,body{{margin:0;padding:0;background:#fff}}"
        f"body{{width:{width}px;height:{height}px;overflow:hidden}}img{{display:block}}</style>"
        f"{body}"
    )


def _model_view(png: bytes) -> ImageData:
    encoded: EncodedImage = encode_image(png, _MODEL_VIEW_EDGE, _MODEL_VIEW_QUALITY)
    return encoded.image


def _png_image(png: bytes) -> ImageData:
    return ImageData(media_type="image/png", data_b64=base64.b64encode(png).decode("ascii"))


def _no_key_words(env_name: str) -> str:
    return (
        f"No photo was made: {env_name} is not set, and a photo comes only from Google's picture model on that key "
        f"(`dotx auth set {env_name}`, from aistudio.google.com; the project needs billing, since pictures are not on "
        "the free tier). Nothing else was tried. Draw the picture instead with svg or html if a drawing will do, or "
        "tell the user a photo needs the key."
    )


def _attachment_id(ref: str, ctx: ToolContext) -> str:
    """The id of the attachment ``ref`` names: the id itself, or the path the attachment was shown with
    (``<workspace>/attachments/<id>/<name>``). Any other path is refused: the picture goes to Google."""
    if _ATTACHMENT_ID.fullmatch(ref):
        return ref
    path: Path = expand_path(ref, ctx.workspace)
    # Imported here: the attachments module imports the runtime, which builds this tool.
    from dotagent.agent.attachments import attachments_root

    root: Path = expand_path(str(attachments_root(ctx.workspace)), ctx.workspace)
    if path.parent.parent != root or _ATTACHMENT_ID.fullmatch(path.parent.name) is None:
        raise ToolInputError(
            "image must name a picture the owner attached to a message: its id (att_...) or the path shown with it",
            {"image": ref[:200]},
        )
    return path.parent.name


def _read_attachment(workspace: Path, attachment_id: str) -> "tuple[StoredAttachment, bytes]":
    """The stored image and its bytes, read from the attachment's own folder with no link followed (item 681). Blocking
    file work."""
    # Imported here: the attachments module imports the runtime, which builds this tool.
    from dotagent.agent.attachments import ATTACHMENTS_DIR, MAX_ATTACHMENT_BYTES, load_attachment

    stored: StoredAttachment = load_attachment(workspace, attachment_id)
    if stored.kind != "image":
        raise ToolInputError(
            f"the attachment {stored.name} is no image ({stored.kind}); only a picture can be edited",
            {"attachment_id": attachment_id, "kind": stored.kind},
        )
    if stored.size > MAX_ATTACHMENT_BYTES:
        raise ToolInputError(
            "the attached picture is too large to edit",
            {"attachment_id": attachment_id, "bytes": stored.size, "limit": MAX_ATTACHMENT_BYTES},
        )
    folder: int = workspace_folder(workspace, (ATTACHMENTS_DIR, attachment_id), make=False)
    try:
        descriptor: int = open_regular(folder, Path(stored.path).name)
    finally:
        os.close(folder)
    with os.fdopen(descriptor, "rb") as handle:
        data: bytes = handle.read(MAX_ATTACHMENT_BYTES + 1)
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise ToolInputError(
            "the attached picture is too large to edit", {"attachment_id": attachment_id, "limit": MAX_ATTACHMENT_BYTES}
        )
    return stored, data


def _source_of(stored: "StoredAttachment", data: bytes) -> SourceImage:
    """The attached picture as Gemini takes it: as it is when it is a PNG, JPEG or WebP of a size a request holds, else
    redrawn as a JPEG (a GIF, or a picture too large). Raises when the bytes are no picture."""
    png_size(data)
    if stored.media_type in _EDIT_TYPES and len(data) <= _EDIT_MAX_BYTES:
        return SourceImage(media_type=stored.media_type, data=data)
    redrawn: EncodedImage = encode_image(data, _EDIT_EDGE, _EDIT_QUALITY)
    return SourceImage(media_type=redrawn.image.media_type, data=base64.b64decode(redrawn.image.data_b64))


async def _edited_source(ref: str, ctx: ToolContext) -> "tuple[StoredAttachment, SourceImage]":
    attachment_id: str = _attachment_id(ref, ctx)
    try:
        stored, data = await asyncio.to_thread(_read_attachment, ctx.workspace, attachment_id)
    except (NotFoundError, OSError) as error:
        raise ToolInputError(
            "no picture attached to a message has this id or path", {"image": ref[:200], "error": str(error)[:200]}
        ) from error
    return stored, await asyncio.to_thread(_source_of, stored, data)


async def _photo(args: GenerateImageArgs, ctx: ToolContext) -> tuple[bytes, str]:
    """The PNG of a photo from Google's picture model, and the words that say how it was made. Raises
    :class:`MissingSecretError` with no key."""
    if args.photo is None:
        raise ToolInputError("no photo prompt was given", {})
    google = ctx.runtime.config.providers.google
    attached: StoredAttachment | None = None
    source: SourceImage | None = None
    if args.image is not None:
        attached, source = await _edited_source(args.image, ctx)
    request: ImageRequest = ImageRequest(
        model=google.image_model, prompt=args.photo, aspect_ratio=args.aspect_ratio, source=source
    )
    try:
        made: GeneratedImage = await ctx.runtime.router.generate_image(
            request, CallOrigin(run_id=ctx.run_id, purpose="image")
        )
    except (ProviderAccessError, ProviderQuotaError, ProviderAuthError) as error:
        raise ToolExecutionError(
            f"Google would not make the picture with {google.image_model}: {error.message}. A picture model is not on "
            "the free tier: the key's project needs billing (aistudio.google.com), or its key is wrong. Nothing else "
            "was tried; draw it with svg or html if a drawing will do.",
            {"model": google.image_model, **error.context},
        ) from error
    png, width, height = await asyncio.to_thread(png_of, made.data)
    said: str = f" The model also wrote: {made.note[:300]}" if made.note else ""
    kind: str = "a photo" if attached is None else f"an edit of {attached.name}"
    return (
        png,
        f"{kind} from google:{google.image_model} ({width}x{height}px, {made.usage.output_tokens} tokens).{said}",
    )


async def _drawing(args: GenerateImageArgs, ctx: ToolContext) -> tuple[bytes, str]:
    """The PNG of the drawing, and the words that say how it was made."""
    page: str = drawn_page(args.svg, args.html, args.width, args.height)
    png: bytes = await ctx.browser.render_image(page, args.width, args.height)
    width, height = await asyncio.to_thread(png_size, png)
    return png, f"a drawing of {width}x{height}px, drawn by Dot's browser."


def _generate_image_tool() -> RegisteredTool:
    def classify(args: GenerateImageArgs, ctx: ToolContext) -> ActionInfo:
        path: Path = expand_path(args.path, ctx.workspace)
        action: ActionInfo = write_action(
            GENERATE_IMAGE_TOOL, path, ctx.workspace, ctx.runtime.protected, ctx.runtime.dot_paths, "Make a picture at"
        )
        return action

    async def run(args: GenerateImageArgs, ctx: ToolContext, authorized: ActionInfo) -> ToolResult:
        path: Path = Path(authorized.target)
        try:
            png, how = await (_photo(args, ctx) if args.photo is not None else _drawing(args, ctx))
        except MissingSecretError as error:
            return fail(_no_key_words(str(error.context.get("name", "GOOGLE_API_KEY"))))
        written: int = await asyncio.to_thread(atomic_write_bytes, path, png, journal_for(ctx, GENERATE_IMAGE_TOOL))
        text: str = f"Saved {path} ({written:,} bytes): {how} It is shown in the conversation."
        view, whole = await asyncio.to_thread(lambda: (_model_view(png), _png_image(png)))
        return ok_with_images(text, (view,), (whole,))

    return make_path_tool(
        name=GENERATE_IMAGE_TOOL,
        description=_DESCRIPTION,
        args_model=GenerateImageArgs,
        modes=ACTING_MODES,
        parallel_safe=False,
        timeout_s=180.0,
        classify=classify,
        run=run,
    )


def build_image_tools() -> tuple[RegisteredTool, ...]:
    return (_generate_image_tool(),)
