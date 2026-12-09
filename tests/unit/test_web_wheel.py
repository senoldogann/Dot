"""Packaging must include scripts opened later, not just those the startup HTML links."""

import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path
from zipfile import ZipFile

import pytest

_CHECK = Path(__file__).resolve().parents[2] / "scripts/check_web_wheel.py"
_BUNDLE = "dotagent/server/static/bundle/"
_FILES = {
    "index.html": b'<script type="module" src="/bundle/app-A.js"></script>',
    "app-A.js": b'import("./settings-B.js");',
    "settings-B.js": b"export {};",
}


def _manifest(files: dict[str, bytes]) -> bytes:
    return json.dumps({k: hashlib.sha256(v).hexdigest() for k, v in files.items()}).encode()


def _archive(path: Path, members: dict[str, bytes]) -> None:
    if path.suffix == ".whl":
        with ZipFile(path, "w") as wheel:
            for name, body in members.items():
                wheel.writestr(_BUNDLE + name, body)
    else:
        with tarfile.open(path, "w:gz") as source:
            for name, body in members.items():
                entry = tarfile.TarInfo(f"dot-test/src/{_BUNDLE}{name}")
                entry.size = len(body)
                source.addfile(entry, io.BytesIO(body))


@pytest.mark.parametrize("suffix", [".whl", ".tar.gz"])
def test_a_release_archive_must_match_the_checkout_bundle(tmp_path: Path, suffix: str) -> None:
    archive = tmp_path / f"dot{suffix}"
    manifest = tmp_path / "assets.json"
    manifest.write_bytes(_manifest(_FILES))
    args = [sys.executable, str(_CHECK), "--manifest", str(manifest), str(archive)]
    intact = {**_FILES, "assets.json": manifest.read_bytes()}

    _archive(archive, intact)
    assert subprocess.run(args, check=False).returncode == 0

    missing = {name: body for name, body in intact.items() if name != "settings-B.js"}
    truncated = {name: body for name, body in _FILES.items() if name != "settings-B.js"}
    for members, reason in [
        (missing, b"missing ['settings-B.js']"),
        ({**truncated, "assets.json": _manifest(truncated)}, b"manifest differs"),
        ({**intact, "unlisted-C.js": b"export {};"}, b"extra ['unlisted-C.js']"),
        ({**intact, "settings-B.js": b"// tampered"}, b"settings-B.js: web asset checksum differs"),
    ]:
        _archive(archive, members)
        red = subprocess.run(args, capture_output=True, check=False)
        assert red.returncode != 0 and reason in red.stderr
