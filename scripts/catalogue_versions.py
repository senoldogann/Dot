"""The versions of the packages Dot's catalogue starts on this Mac (item 695), for the owner who bumps them: for each
service started with ``npx`` or ``uvx`` (and Firecrawl Local's npm package, which it starts with ``npx`` itself, item
1244), the version the catalogue pins and the newest one its registry has, with the
ones that differ marked. It asks npm's registry and PyPI (:mod:`dotagent.updates.registries`, which the daemon's daily
check of item 2488 reads them with too), so it needs the network and no test runs it.

A service's version is pinned in ``src/dotagent/mcp/catalogue.py`` (``@x.y.z`` after an npm package, ``==x.y.z`` after a
PyPI one): read what a release changed, try the server, then change the number there.

Usage: uv run python scripts/catalogue_versions.py
"""

import asyncio
import sys

import httpx

from dotagent.core.errors import UpdateError
from dotagent.mcp.catalogue import MCP_SERVICES, StartedPackage, package_of
from dotagent.updates.registries import npm_tag, pypi_newest, registry_client


async def newest_version(client: httpx.AsyncClient, package: StartedPackage) -> str:
    """The newest release of ``package`` its registry lists; raises :class:`UpdateError` when the registry does not
    answer or answers with something else."""
    if package.registry == "npm":
        return await npm_tag(client, package.name, "latest")
    return await pypi_newest(client, package.name)


async def rows() -> tuple[list[tuple[str, str, str, str, str]], int]:
    """One row for each package (the service, the package, the pinned version, the newest and a note) and how many
    registries could not be asked."""
    found: list[tuple[str, str, str, str, str]] = []
    failed: int = 0
    async with registry_client() as client:
        for service in MCP_SERVICES:
            package: StartedPackage | None = package_of(service)
            if package is None:
                continue
            try:
                newest: str = await newest_version(client, package)
            except UpdateError as error:
                newest = f"? ({error})"
                failed += 1
            pinned: str = package.version or "(none)"
            note: str = (
                "not pinned"
                if not package.pinned
                else "newest not known"
                if newest.startswith("?")
                else ""
                if pinned == newest
                else "newer is out"
            )
            found.append((service.id, f"{package.registry}:{package.name}", pinned, newest, note))
    return found, failed


def main() -> int:
    """Print one line for each package: the service, the package, the pinned version and the newest; the status is 1
    when a registry could not be asked."""
    found, failed = asyncio.run(rows())
    widths: list[int] = [max(len(row[column]) for row in found) for column in range(4)]
    print(
        "  ".join(
            label.ljust(widths[column]) for column, label in enumerate(("service", "package", "pinned", "newest"))
        )
    )
    for row in found:
        print("  ".join(row[column].ljust(widths[column]) for column in range(4)) + (f"  {row[4]}" if row[4] else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
