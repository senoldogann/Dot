"""Read a proved gallery or Saved asset, keeping the checked file open until its bytes are served."""

import base64
import os
import threading
from collections import OrderedDict
from collections.abc import Iterator
from io import BufferedReader
from pathlib import Path
from urllib.parse import quote

from fastapi.responses import Response, StreamingResponse
from starlette.background import BackgroundTask

from dotagent.agent.attachments import MAX_ATTACHMENT_BYTES
from dotagent.core.errors import InvalidValueError, NotFoundError, ToolExecutionError
from dotagent.core.held import held_folder, open_regular
from dotagent.core.images import encode_image
from dotagent.previews.paths import HEAD_BYTES, image_type, located_file, playable_type
from dotagent.store.models import GalleryAsset, GalleryKind

_CHUNK = 64 * 1024
_THUMBNAILS = 128
_THUMB_EDGE = 320
# An unchanged file shares its thumbnail between the gallery and Saved. Retain at most the last 128 files,
# and serialize generation so two concurrent views of the same photo do not both generate it.
_ThumbnailKey = tuple[int, int, int, int, int, int]
_thumbs: OrderedDict[_ThumbnailKey, bytes] = OrderedDict()
_thumb_lock = threading.Lock()


def _open_file(path: Path, workspace: Path, image_dir: Path, *, generated: bool) -> BufferedReader:
    if generated:
        if path.parent != image_dir.resolve():
            raise NotFoundError("This picture is no longer available.", {})
    elif located_file(str(path), Path.home(), workspace) != path:
        # The approved path must still name that file, not a symlink to another file.
        raise NotFoundError("This file has moved.", {})
    try:
        folder = held_folder(path.parent)
        try:
            descriptor = open_regular(folder, path.name)
        finally:
            os.close(folder)
        if os.fstat(descriptor).st_nlink != 1:
            os.close(descriptor)
            raise NotFoundError("This file is no longer available.", {})
        return os.fdopen(descriptor, "rb")
    except OSError as error:
        raise NotFoundError("This file is no longer available.", {}) from error


def describe_asset(
    path: Path, workspace: Path, image_dir: Path, name: str, generated: bool
) -> tuple[GalleryAsset, int]:
    with _open_file(path, workspace, image_dir, generated=generated) as file:
        head, size = file.read(HEAD_BYTES), os.fstat(file.fileno()).st_size
    media = playable_type(head) or ""
    kind: GalleryKind = "image" if image_type(head) else "video" if media.startswith("video/") else "file"
    return GalleryAsset(path=str(path), name=name or path.name, kind=kind, generated=generated), size


def download_name(name: str) -> dict[str, str]:
    return {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}"}


def serve_asset(asset: GalleryAsset, workspace: Path, image_dir: Path, *, inline: bool = False) -> StreamingResponse:
    file = _open_file(Path(asset.path), workspace, image_dir, generated=asset.generated)
    media = "application/octet-stream"
    if inline:
        found = image_type(file.read(HEAD_BYTES))
        if found is None:
            file.close()
            raise NotFoundError("This item has no photo.", {})
        file.seek(0)
        media = found
    headers = {"Content-Length": str(os.fstat(file.fileno()).st_size)}
    if not inline:
        headers.update(download_name(asset.name))

    def chunks() -> Iterator[bytes]:
        with file:
            yield from iter(lambda: file.read(_CHUNK), b"")

    return StreamingResponse(chunks(), media_type=media, headers=headers, background=BackgroundTask(file.close))


def _thumbnail_bytes(file: BufferedReader) -> bytes:
    facts = os.fstat(file.fileno())
    key: _ThumbnailKey = (
        facts.st_dev,
        facts.st_ino,
        facts.st_size,
        facts.st_mtime_ns,
        facts.st_ctime_ns,
        _THUMB_EDGE,
    )
    with _thumb_lock:
        if (cached := _thumbs.get(key)) is not None:
            _thumbs.move_to_end(key)
            return cached
        data = file.read(MAX_ATTACHMENT_BYTES + 1)
        if len(data) > MAX_ATTACHMENT_BYTES:
            raise InvalidValueError("This photo is too large for a thumbnail.", {})
        try:
            encoded = base64.b64decode(encode_image(data, _THUMB_EDGE, 75).image.data_b64)
        except ToolExecutionError as error:
            raise InvalidValueError("This photo could not be opened.", {}) from error
        _thumbs[key] = encoded
        if len(_thumbs) > _THUMBNAILS:
            _thumbs.popitem(last=False)
        return encoded


def serve_thumbnail(asset: GalleryAsset, workspace: Path, image_dir: Path) -> Response:
    if asset.kind != "image":
        raise NotFoundError("This item has no photo.", {})
    with _open_file(Path(asset.path), workspace, image_dir, generated=asset.generated) as file:
        return Response(_thumbnail_bytes(file), media_type="image/jpeg")
