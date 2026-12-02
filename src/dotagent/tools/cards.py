"""Validated conversation cards and the tool that adds them to a run's event stream."""

import asyncio
import base64
import io
import os
import re
import unicodedata
from pathlib import Path
from typing import Annotated, Literal, Self
from urllib.parse import SplitResult, urlsplit

from PIL import Image
from pydantic import AfterValidator, Field, StringConstraints, WithJsonSchema, model_validator

from dotagent.agent.held_secrets import all_held_values
from dotagent.core.errors import StoreError, ToolInputError
from dotagent.core.held import held_folder, open_regular
from dotagent.core.logs import get_logger
from dotagent.core.text import redact_json
from dotagent.core.types import FrozenModel, JsonObject
from dotagent.llm.types import ImageData
from dotagent.policy.paths import classify_path, expand_path
from dotagent.policy.types import ActionInfo
from dotagent.posts.shares import PLATFORMS, accounts_by_platform
from dotagent.proactive.mentions import MentionsBook, handle_of, read_book
from dotagent.secrets import known_secrets
from dotagent.store.models import PostPlatform
from dotagent.tools.base import ALL_MODES, RegisteredTool, ToolArgs, ToolResult, make_tool, ok
from dotagent.tools.context import ToolContext
from dotagent.tools.third_party import holds_third_party

_log = get_logger(__name__)
SHOW_CARDS_TOOL: str = "show_cards"
CARDS_EVENT: str = "cards_shown"
MAX_IMAGE_BYTES: int = 2_000_000
MAX_IMAGE_PIXELS: int = 8_000_000
# What the images of one card may weigh together: a products card holds up to 24 (a photo and a store icon each).
MAX_CARD_IMAGE_BYTES: int = 12_000_000
_MAX_MARKS: int = 60
_MEDIA: dict[str, str] = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp", "GIF": "image/gif"}

# The model reads the schema with every request of every run that has the tool, so the bounds of a text and of a number
# are checked here and left out of it (`WithJsonSchema`): the description of the tool says the sizes that matter.
type Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120), WithJsonSchema({"type": "string"})
]
type PostText = Annotated[
    str, StringConstraints(min_length=1, max_length=5000, pattern=r"\S"), WithJsonSchema({"type": "string"})
]
type Cell = Annotated[str, StringConstraints(max_length=240), WithJsonSchema({"type": "string"})]
type Row = Annotated[tuple[Cell, ...], Field(min_length=1, max_length=8)]
type Number = Annotated[
    float, Field(strict=True, ge=-1e12, le=1e12, allow_inf_nan=False), WithJsonSchema({"type": "number"})
]
type ChoiceText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240), WithJsonSchema({"type": "string"})
]
type Note = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80), WithJsonSchema({"type": "string"})
]
type Price = Annotated[
    float, Field(strict=True, ge=0, le=1e12, allow_inf_nan=False), WithJsonSchema({"type": "number"})
]
type Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$"), WithJsonSchema({"type": "string"})]
type ProductLink = Annotated[str, StringConstraints(max_length=2000), WithJsonSchema({"type": "string"})]
type ImagePath = Annotated[str, StringConstraints(min_length=1, max_length=500), WithJsonSchema({"type": "string"})]
type Handle = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=101),
    AfterValidator(lambda handle: handle.removeprefix("@")),
    WithJsonSchema({"type": "string"}),
]
# A handle as each platform allows one, and the hosts of its posts' pages (item 2357): ``posts.shares.PLATFORMS``, which
# the web's `posts.js` mirrors. A Mastodon post's host is its author's instance, any https host here.
_HANDLES: dict[str, re.Pattern[str]] = {platform: spec.handle for platform, spec in PLATFORMS.items()}
_POST_HOSTS: dict[str, tuple[str, ...]] = {
    platform: tuple(host for host in spec.hosts if "{instance}" not in host) for platform, spec in PLATFORMS.items()
}


class WorkspaceImage(FrozenModel):
    path: Annotated[str, StringConstraints(min_length=1, max_length=500), WithJsonSchema({"type": "string"})] = Field(
        description="Raster file in the workspace."
    )
    alt: Label


class StoredImage(FrozenModel):
    name: str
    alt: Label


class PostAuthor[Avatar](FrozenModel):
    name: Label | None = Field(default=None, description="Display name.")
    handle: Handle = Field(description="Without @.")
    verified: bool = False
    avatar: Avatar | None = Field(default=None, description="Workspace raster.")


class RepliedPost[Avatar](FrozenModel):
    author: PostAuthor[Avatar]
    text: PostText
    url: ProductLink | None = None


class Post[Avatar, Media](FrozenModel):
    """A social post as its platform shows it (item 2188): the owner's own, posted or a draft, and when it answers
    someone the post it answers, drawn above it as a thread."""

    kind: Literal["post"]
    platform: PostPlatform
    state: Literal["draft", "posted"]
    text: PostText
    author: PostAuthor[Avatar] | None = Field(default=None, description="The owner's account; left out: their handle.")
    url: ProductLink | None = Field(default=None, description="The post's address, once posted.")
    in_reply_to: RepliedPost[Avatar] | None = None
    note: Note | None = Field(default=None, description="A quiet aside.")
    media: tuple[Media, ...] = Field(default=(), max_length=4)

    @model_validator(mode="after")
    def _platform(self) -> Self:
        if self.url is not None and self.state != "posted":
            raise ValueError("only a posted post has a url")
        for url in (self.url, None if self.in_reply_to is None else self.in_reply_to.url):
            if url is not None:
                post_link(url, self.platform)
        for author in (self.author, None if self.in_reply_to is None else self.in_reply_to.author):
            if author is not None and author.handle != "" and _HANDLES[self.platform].fullmatch(author.handle) is None:
                raise ValueError(f"{author.handle!r} is not a {self.platform} handle")
        if self.in_reply_to is not None and self.in_reply_to.author.handle == "":
            raise ValueError("the post answered needs its author's handle")
        return self


class Series(FrozenModel):
    name: Label
    values: tuple[Number, ...] = Field(min_length=1, max_length=_MAX_MARKS)


class Chart(FrozenModel):
    kind: Literal["chart"]
    title: Label
    chart_type: Literal["line", "bar", "area", "pie", "scatter"]
    x: tuple[Label | Number, ...] = Field(
        min_length=1, max_length=_MAX_MARKS, description="Shared x labels, or numeric coordinates for scatter."
    )
    series: tuple[Series, ...] = Field(min_length=1, max_length=6)
    x_label: Label | None = None
    y_label: Label | None = None
    unit: Label | None = None

    @model_validator(mode="after")
    def _matches_axes(self) -> Self:
        if any(len(series.values) != len(self.x) for series in self.series):
            raise ValueError("every series needs one value per x entry")
        if len({series.name for series in self.series}) != len(self.series):
            raise ValueError("series names must be distinct")
        if self.chart_type == "scatter" and any(isinstance(x, str) for x in self.x):
            raise ValueError("scatter needs numeric x coordinates")
        if self.chart_type == "pie":
            if len(self.series) != 1:
                raise ValueError("pie needs exactly one series")
            values: tuple[Number, ...] = self.series[0].values
            if min(values) < 0 or sum(values) <= 0:
                raise ValueError("pie needs nonnegative values with a positive total")
        return self


class Table(FrozenModel):
    kind: Literal["table"]
    title: Label
    columns: tuple[Label, ...] = Field(min_length=1, max_length=8)
    rows: tuple[Row, ...] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def _rectangular(self) -> Self:
        if any(len(row) != len(self.columns) for row in self.rows):
            raise ValueError("every row needs one cell per column")
        return self


class Choice(FrozenModel):
    kind: Literal["choice"]
    prompt: Label
    options: tuple[ChoiceText, ...] = Field(
        min_length=2,
        max_length=6,
        description="Visible answers; a tap writes one into the owner's message box for them to send.",
    )

    @model_validator(mode="after")
    def _distinct(self) -> Self:
        if len(set(self.options)) != len(self.options):
            raise ValueError("choice answers must be distinct")
        return self


class ImageGallery[Media](FrozenModel):
    kind: Literal["image_gallery"]
    title: Label
    images: tuple[Media, ...] = Field(min_length=1, max_length=4)


def product_link(url: str) -> str:
    """``url`` when it is an absolute https address of a named host with no user or password in it, which the owner's
    browser opens on a tap; anything else (another scheme, a relative or a blank address) is refused."""
    if any(character.isspace() or unicodedata.category(character) == "Cc" for character in url):
        raise ValueError("a product link has no spaces or control characters")
    parts: SplitResult = urlsplit(url)
    try:
        _port: int | None = parts.port
    except ValueError as exc:
        raise ValueError("a product link's port must be a number from 0 to 65535") from exc
    if parts.scheme != "https" or not parts.hostname or parts.username is not None or parts.password is not None:
        raise ValueError("a product link must be an https address with a host and no user or password")
    return url


def post_link(url: str, platform: str) -> str:
    """``url`` when it is a plain https address (:func:`product_link`) of a page of ``platform``'s own site."""
    host: str = (urlsplit(product_link(url)).hostname or "").removeprefix("www.")
    if not _POST_HOSTS[platform]:
        return url
    if not any(host == domain or host.endswith(f".{domain}") for domain in _POST_HOSTS[platform]):
        raise ValueError(f"a {platform} post's link is an address on {' or '.join(_POST_HOSTS[platform])}")
    return url


class Product(FrozenModel):
    title: Label
    price: Price
    currency: Currency = Field(description="ISO 4217, as EUR.")
    store: Label
    url: ProductLink
    image: ImagePath | None = Field(default=None, description="Workspace raster.")
    store_icon: ImagePath | None = Field(default=None, description="Workspace raster.")
    note: Note | None = Field(default=None, description="As In stock, -20%.")

    @model_validator(mode="after")
    def _links(self) -> Self:
        product_link(self.url)
        return self


class ShownProduct(FrozenModel):
    title: Label
    price: Price
    currency: Currency
    store: Label
    url: ProductLink
    image: str | None
    store_icon: str | None
    note: Note | None


class Products[Item](FrozenModel):
    kind: Literal["products"]
    title: Label
    items: tuple[Item, ...] = Field(min_length=1, max_length=12)


# Literal kinds make the alternatives exclusive while keeping the exported tool schema on anyOf.
type Card = Post[ImagePath, WorkspaceImage] | Chart | Table | Choice | ImageGallery[WorkspaceImage] | Products[Product]
type ShownCard = Post[str, StoredImage] | Chart | Table | Choice | ImageGallery[StoredImage] | Products[ShownProduct]


class ShowCardsArgs(ToolArgs):
    cards: tuple[Card, ...] = Field(min_length=1, max_length=6, description="Cards in display order.")


class CardsShown(FrozenModel):
    version: Literal[1]
    cards: tuple[ShownCard, ...]


def _image_data(
    source: WorkspaceImage, workspace: Path, protected: tuple[Path, ...], dot_paths: tuple[Path, ...]
) -> ImageData:
    """Read a bounded raster through a held path. Reject formats that can carry active markup."""
    path: Path = expand_path(source.path, workspace)
    if (
        Path(source.path).is_absolute()
        or classify_path(path, workspace, protected, dot_paths) != "workspace"
        or holds_third_party(path, workspace)
    ):
        raise ToolInputError(
            "card images must be raster files you made in the workspace, named by a path relative to it",
            {"path": source.path},
        )

    folder: int = held_folder(path.parent)
    try:
        descriptor: int = open_regular(folder, path.name)
    finally:
        os.close(folder)
    with os.fdopen(descriptor, "rb") as handle:
        data: bytes = handle.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError(f"image exceeds {MAX_IMAGE_BYTES:,} bytes")
    with Image.open(io.BytesIO(data), formats=tuple(_MEDIA)) as image:
        if image.format is None or image.width * image.height > MAX_IMAGE_PIXELS:
            raise ValueError(f"image must have a supported format and at most {MAX_IMAGE_PIXELS:,} pixels")
        media: str = _MEDIA[image.format]
        image.verify()
    return ImageData(media_type=media, data_b64=base64.b64encode(data).decode("ascii"))


async def _store_images(images: tuple[WorkspaceImage, ...], ctx: ToolContext) -> tuple[StoredImage, ...]:
    """Each image read from the workspace and saved with the screenshots, which the clients load by name. All are read,
    and their weight together bounded, before any is saved, so a call refused for a later image leaves nothing."""
    loaded: list[ImageData] = []
    for source in images:
        try:
            loaded.append(
                await asyncio.to_thread(
                    _image_data, source, ctx.workspace, ctx.runtime.protected, ctx.runtime.dot_paths
                )
            )
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
            raise ToolInputError(
                "card image could not be read as a bounded PNG, JPEG, WebP or GIF",
                {"path": source.path, "error": str(exc)},
            ) from exc
    weight: int = sum(len(image.data_b64) * 3 // 4 for image in loaded)
    if weight > MAX_CARD_IMAGE_BYTES:
        raise ToolInputError(
            f"the images of one card weigh more than {MAX_CARD_IMAGE_BYTES:,} bytes together; use smaller images",
            {"images": len(loaded), "bytes": weight},
        )
    names: list[str] = await ctx.runtime.store.save_images(loaded)
    return tuple(StoredImage(name=name, alt=source.alt) for name, source in zip(names, images, strict=True))


async def _shown(card: Card, ctx: ToolContext) -> ShownCard:
    match card:
        case Post():
            return await _shown_post(card, ctx)
        case ImageGallery():
            return ImageGallery[StoredImage](
                kind=card.kind, title=card.title, images=await _store_images(card.images, ctx)
            )
        case Products():
            return Products[ShownProduct](
                kind=card.kind, title=card.title, items=await _shown_products(card.items, ctx)
            )
        case _:
            return card


def owner_handle(kept: str, platform: str) -> str:
    """The owner's handle of Settings as a card draws it: empty when they set none, or one the card would refuse."""
    handle: str = kept.strip().removeprefix("@")
    return handle if _HANDLES[platform].fullmatch(handle) is not None else ""


async def _owner_handle_of(platform: PostPlatform, ctx: ToolContext) -> str:
    """The owner's handle of Settings › Mentions for ``platform`` (X and LinkedIn), of ``[posts.accounts]`` for the
    others (item 2357); none when the settings cannot be read, which is logged: a post card needs the handle only to
    name its author, so a fault there does not stop the card (the review of item 2188)."""
    if platform not in ("x", "linkedin"):
        return owner_handle(accounts_by_platform(ctx.runtime.config.posts.accounts)[platform], platform)
    try:
        book: MentionsBook = await read_book(ctx.runtime.store)
    except StoreError as error:
        _log.warning("post_card_owner_handle_unread", run_id=ctx.run_id, platform=platform, error=str(error))
        return ""
    return owner_handle(handle_of(book.settings, platform), platform)


async def _shown_post(card: Post[ImagePath, WorkspaceImage], ctx: ToolContext) -> Post[str, StoredImage]:
    """``card`` with its avatars and media saved by name, all in one bounded save; the owner's account, when the run
    left it out, is their handle of Settings › Mentions (no handle there: none is drawn)."""
    author: PostAuthor[ImagePath] = card.author or PostAuthor[ImagePath](
        handle=await _owner_handle_of(card.platform, ctx)
    )
    replied: RepliedPost[ImagePath] | None = card.in_reply_to
    faces: list[WorkspaceImage] = [
        WorkspaceImage(path=face.avatar, alt=face.name or face.handle or card.platform)
        for face in (author, None if replied is None else replied.author)
        if face is not None and face.avatar is not None
    ]
    names: list[str] = [image.name for image in await _store_images((*faces, *card.media), ctx)]
    stored: list[str] = names[: len(faces)]

    def shown_author(face: PostAuthor[ImagePath]) -> PostAuthor[str]:
        return PostAuthor[str](
            name=face.name,
            handle=face.handle,
            verified=face.verified,
            avatar=None if face.avatar is None else stored.pop(0),
        )

    return Post[str, StoredImage](
        kind=card.kind,
        platform=card.platform,
        state=card.state,
        text=card.text,
        author=shown_author(author),
        url=card.url,
        in_reply_to=None
        if replied is None
        else RepliedPost[str](author=shown_author(replied.author), text=replied.text, url=replied.url),
        note=card.note,
        media=tuple(
            StoredImage(name=name, alt=source.alt) for name, source in zip(names[len(faces) :], card.media, strict=True)
        ),
    )


async def _shown_products(items: tuple[Product, ...], ctx: ToolContext) -> tuple[ShownProduct, ...]:
    """``items`` with their workspace photos and store icons saved by name, all in one bounded save, as a gallery's
    images are: the page never loads a store's own address under Dot's content policy."""
    wanted: list[WorkspaceImage] = [
        WorkspaceImage(path=path, alt=alt)
        for item in items
        for path, alt in ((item.image, item.title), (item.store_icon, item.store))
        if path is not None
    ]
    names: list[str] = [image.name for image in await _store_images(tuple(wanted), ctx)]
    shown: list[ShownProduct] = []
    for item in items:
        photo: str | None = names.pop(0) if item.image is not None else None
        icon: str | None = names.pop(0) if item.store_icon is not None else None
        shown.append(
            ShownProduct(
                title=item.title,
                price=item.price,
                currency=item.currency,
                store=item.store,
                url=item.url,
                image=photo,
                store_icon=icon,
                note=item.note,
            )
        )
    return tuple(shown)


async def emit_cards(cards: tuple[ShownCard, ...], ctx: ToolContext) -> None:
    """Keep validated cards on the run, masking any held values before they reach either client."""
    shown: CardsShown = CardsShown(version=1, cards=cards)
    known: tuple[str, ...] = (
        *await asyncio.to_thread(known_secrets, filled=True),
        *await asyncio.to_thread(all_held_values),
    )
    data: JsonObject = shown.model_dump(mode="json")
    masked: JsonObject = {field: redact_json(value, known) for field, value in data.items()}
    await ctx.runtime.bus.emit(ctx.run_id, CARDS_EVENT, masked, True)


def build_cards_tool() -> RegisteredTool:
    def classify(args: ShowCardsArgs, ctx: ToolContext) -> ActionInfo:
        return ActionInfo(
            tool=SHOW_CARDS_TOOL,
            kind="meta",
            risk="safe",
            summary="Show cards in the conversation",
            target="",
            flags=(),
        )

    async def run(args: ShowCardsArgs, ctx: ToolContext) -> ToolResult:
        cards: list[ShownCard] = [await _shown(card, ctx) for card in args.cards]
        await emit_cards(tuple(cards), ctx)
        return ok("The cards are shown in the conversation. Nothing was sent or published.")

    return make_tool(
        name=SHOW_CARDS_TOOL,
        description=(
            "Draw a chart, table, choice or image gallery, or show social posts in the conversation. "
            "Show social posts, drafts and replies (x, linkedin, facebook, threads, bluesky, mastodon with a "
            "user@instance handle, instagram) as post cards, never a page: the owner's own post, posted "
            "(its url) or a draft, as the platform shows it; a reply carries the post it answers in in_reply_to. Post "
            "cards next to each other form one row to swipe: one call per row (the posts, then the replies), each "
            "after a short line that names what follows, accounts as links to their pages (https://x.com/handle). "
            "A card shows and posts nothing: posting goes through the posting tools; mark a post posted only when "
            "it is, with its url. "
            "Use draft_message for sendable email and iMessage drafts. "
            "Compare products to buy in one products card (https links, a downloaded photo each). "
            "Images and avatars must be raster files in the workspace. "
            "Titles and labels take up to 120 characters, a post 5,000, a note 80, a table cell 240. "
            "The web UI draws every card, the phone's app charts, posts and products, the channels none: say what "
            "matters in your answer."
        ),
        args_model=ShowCardsArgs,
        modes=ALL_MODES,
        parallel_safe=False,
        timeout_s=30.0,
        classify=classify,
        run=run,
    )
