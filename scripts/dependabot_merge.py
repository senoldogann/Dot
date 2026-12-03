"""Which files Dependabot's pull request may change and still merge by itself (dependabot-merge.yml, item 2554).

A version bump writes the locks and manifests of its ecosystems and the workflows of the actions it raises. Two of those
workflows are not a bump's to change:

- `release.yml`, which publishes a release with an identity token;
- `dependabot-merge.yml`, which merges with a token that writes main and is the check itself.

So does a shared action under `.github/actions/`: every job that names one runs it with that job's permissions, the gate
a release calls included, so a person reads a change to one before it runs there. Everything beyond the locks and
manifests waits too: `pyproject.toml` first, whose dependencies are under "Always needs a human" in REVIEW.md, and a
security update can move a requirement there.

Reads the pull request's changed paths on stdin, one per line. Prints nothing and exits 0 when every one may merge by
itself; otherwise prints the reason the pull request waits for a person, for the comment it is given, and exits 1.
Stdlib only, so the job that asks it needs no ``uv sync``.
"""

import re
import sys

# The locks, manifests and toolchain file a version bump writes.
_MANIFESTS: frozenset[str] = frozenset(
    {
        "uv.lock",
        "package.json",
        "package-lock.json",
        "desktop/package.json",
        "desktop/package-lock.json",
        "desktop/src-tauri/Cargo.toml",
        "desktop/src-tauri/Cargo.lock",
        "desktop/src-tauri/rust-toolchain.toml",
    }
)
# An action's workflow: a bump of an action rewrites the workflows that name it.
_WORKFLOW: re.Pattern[str] = re.compile(r"^\.github/workflows/[^/]+\.yml$")
# The workflows a bump may not touch: one publishes with an identity token, the other merges with a token that writes
# main and is the check that reads this list.
_PRIVILEGED_WORKFLOWS: frozenset[str] = frozenset(
    {".github/workflows/release.yml", ".github/workflows/dependabot-merge.yml"}
)
# A shared action runs with the permissions of every job that names it, a release's and the merge's included.
_SHARED_ACTIONS: str = ".github/actions/"


def is_privileged(path: str) -> bool:
    """Whether ``path`` is a workflow or a shared action that a person reads before it merges."""
    return path in _PRIVILEGED_WORKFLOWS or path.startswith(_SHARED_ACTIONS)


def eligible(path: str) -> bool:
    """Whether Dependabot's pull request may change ``path`` and still merge without a person."""
    if is_privileged(path):
        return False
    return path in _MANIFESTS or _WORKFLOW.fullmatch(path) is not None


def ineligible(paths: list[str]) -> list[str]:
    """The changed paths that make the pull request wait for a person, in the order given."""
    return [path for path in paths if not eligible(path)]


def reason(paths: list[str]) -> str:
    """The line the pull request is commented with; empty when every path may merge by itself."""
    waiting: list[str] = ineligible(paths)
    if not waiting:
        return ""
    if all(is_privileged(path) for path in waiting):
        return f"it changes {', '.join(waiting)}, which a person reads before it merges."
    verb: str = "is" if len(waiting) == 1 else "are"
    return f"it changes {', '.join(waiting)}, which {verb} not among the locks and manifests it merges."


def main() -> int:
    paths: list[str] = [line for line in sys.stdin.read().splitlines() if line.strip()]
    waiting: list[str] = ineligible(paths)
    if not waiting:
        print(f"{len(paths)} files, all of them a bump's own", file=sys.stderr)
        return 0
    print(reason(paths))
    print(f"{len(paths)} files, {len(waiting)} wait for a person", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
