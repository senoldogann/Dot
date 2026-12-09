"""Reject a Python release archive missing any built web asset, including lazy chunks."""

import argparse
import hashlib
import json
import re
import sys
import tarfile
from collections.abc import Callable
from pathlib import Path
from zipfile import ZipFile

BUNDLE = "dotagent/server/static/bundle/"
MANIFEST = "assets.json"


def _check(read: Callable[[str], bytes], names: list[str], expected: bytes) -> None:
    if read(MANIFEST) != expected:
        raise ValueError("archive web manifest differs from the checkout build")
    manifest: object = json.loads(expected)
    page = read("index.html")
    entries = re.findall(rb'(?:src|href)="/bundle/([A-Za-z0-9.-]+\.js)"', page)
    if not isinstance(manifest, dict) or b'type="module" src="/bundle/' not in page or not entries:
        raise ValueError("missing bundled web entry")
    required = {"index.html", *(entry.decode("ascii") for entry in entries)}
    if not required <= manifest.keys():
        raise ValueError("the web manifest is missing an entry from the page")
    inventory = {MANIFEST, *manifest}
    missing = inventory - set(names)
    extra = set(names) - inventory
    if missing or extra:
        raise ValueError(f"web inventory differs: missing {sorted(missing)}, extra {sorted(extra)}")
    if len(names) != len(inventory):
        raise ValueError("duplicate web asset in archive")
    for name, digest in manifest.items():
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9-]+\.js|index\.html", name):
            raise ValueError("invalid web manifest path")
        if hashlib.sha256(read(name)).hexdigest() != digest:
            raise ValueError(f"{name}: web asset checksum differs")


def _source(archive: tarfile.TarFile, expected: bytes) -> None:
    suffix = f"/src/{BUNDLE}"
    manifests = [name for name in archive.getnames() if name.endswith(suffix + MANIFEST)]
    if len(manifests) != 1:
        raise ValueError("source archive does not have one bundled web manifest")
    prefix = manifests[0].removesuffix(MANIFEST)

    def read(name: str) -> bytes:
        path = prefix + name
        member = archive.getmember(path)
        if not member.isfile():
            raise ValueError(f"{name}: expected an ordinary web asset")
        file = archive.extractfile(member)
        if file is None:
            raise ValueError(f"{name}: missing web asset")
        with file:
            return file.read()

    names = [
        member.name.removeprefix(prefix)
        for member in archive.getmembers()
        if not member.isdir() and member.name.startswith(prefix)
    ]
    _check(read, names, expected)


def check(package: Path, expected: bytes) -> None:
    if package.suffix == ".whl":
        with ZipFile(package) as wheel:
            names = [
                member.filename.removeprefix(BUNDLE)
                for member in wheel.infolist()
                if not member.is_dir() and member.filename.startswith(BUNDLE)
            ]
            _check(lambda name: wheel.read(BUNDLE + name), names, expected)
    else:
        with tarfile.open(package, "r:gz") as source:
            _source(source, expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True, help="Manifest emitted by the checkout web build")
    parser.add_argument("packages", type=Path, nargs="+")
    args = parser.parse_args()
    expected = args.manifest.read_bytes()
    for path in args.packages:
        try:
            check(path, expected)
        except (KeyError, ValueError) as error:
            sys.exit(f"{path.name}: {error}")
