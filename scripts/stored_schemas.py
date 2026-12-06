"""Write the JSON schema of every model Dot stores as JSON into ``tests/fixtures/stored_schemas/`` (item 2698), the
models ``dotagent.store.stored_schemas`` lists. Run it after a change to one of them, and commit the files with the
change: ``tests/unit/test_stored_schemas.py`` fails until they match, and names a value a model no longer accepts, which
a stored row or file written before the change would need (accept the old value on read or migrate it, then write the
snapshot again).

With ``--check`` it writes nothing: it lists the files that are stale and exits 3 (any other failure exits 1 or 2 as
Python does).

Usage: uv run python scripts/stored_schemas.py [--check]
"""

import argparse
import sys
from pathlib import Path

from dotagent.store.stored_schemas import SNAPSHOT_DIR, render_stored_schemas, stale_files, write_schemas

FIX: str = "uv run python scripts/stored_schemas.py"
# The exit status of a check that found a stale fixture, which tells it from a script that failed.
STALE_EXIT: int = 3


def main() -> int:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="write nothing; exit 3 when a fixture is stale")
    check: bool = parser.parse_args().check
    folder: Path = Path(__file__).resolve().parent.parent / SNAPSHOT_DIR
    rendered: dict[str, str] = render_stored_schemas()
    changed: list[str] = stale_files(folder, rendered)
    if check:
        if not changed:
            print("stored schemas: up to date")
            return 0
        print(
            f"stored schemas: stale ({', '.join(changed)}). Run `{FIX}` and commit {SNAPSHOT_DIR} with the change.",
            file=sys.stderr,
        )
        return STALE_EXIT
    write_schemas(folder, rendered)
    print(f"changed: {', '.join(changed)}" if changed else "unchanged")
    print(f"{len(rendered)} stored models in {SNAPSHOT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
