"""No commit of a branch adds the owner's local files (item 2592).

`PLAN.md` (the working notes of a change), anything under `reports/` (what audits and measurements wrote) and the root's
`config.toml` (the owner's own configuration) stay on the Mac they were written on. `.gitignore` keeps them out of
`git add`, but `git add -f` gets past it, and a file one commit adds and the next deletes is still pushed, in the
first commit, for anyone who reads the branch. So this reads every commit of the branch, not only its last tree, a
merge against each of its parents too, and fails for one that adds any of them. The log is read whole and its paths
filtered here: a path filter on `git log` simplifies history and leaves out a merge's own changes. No file contents
are read, and even names that are not UTF-8 keep their original bytes for matching. The log is read with
`-z`, so each path comes as git holds it: without `-z` git quotes and escapes a name with a byte past ASCII, a tab, a
newline, `"` or `\\` (`"reports/\\303\\244.md"`), which no longer starts with `reports/`.
tests/unit/test_local_files_untracked.py holds the tree to the same list.

Stdlib only. Usage: ``local_files.py check --base <rev> --head <rev>``: the branch is read from where it leaves
``--base`` (their merge base). Exit 0: no commit adds one; 1: the commits that do, listed; 2: git failed.
"""

import argparse
import subprocess
import sys

# The owner's local files, as paths from the repository's root: two files and a folder.
LOCAL_ONLY: tuple[str, ...] = ("PLAN.md", "reports", "config.toml")
# What separates one commit's block from the next in `git log`'s output.
_SEPARATOR = "\x1e"


def _git(arguments: list[str]) -> str:
    # Bytes, decoded so that a name that is not UTF-8 keeps its bytes (as surrogates) rather than failing the decode.
    out: bytes = subprocess.run(["git", *arguments], check=True, capture_output=True).stdout
    return out.decode("utf-8", errors="surrogateescape")


def is_local(path: str) -> bool:
    """Whether ``path`` is one of the owner's local files: `PLAN.md`, `config.toml` at the root, or under `reports/`."""
    return path in ("PLAN.md", "config.toml") or path.startswith("reports/")


def added_local_files(log: str) -> list[str]:
    """One line per commit of ``log`` and local file it adds. ``log`` is ``git log -z -m --name-only
    --format=<separator>%h %s``: each commit's block is its line, a NUL, a newline, then every added path unquoted,
    each ended by a NUL. A merge's block comes once per parent, and a path it adds is named once."""
    found: list[str] = []
    for block in log.split(_SEPARATOR):
        if block == "":
            continue
        line, *paths = block.split("\0")
        if paths:
            paths[0] = paths[0].removeprefix("\n")
        found.extend(f"{line}\n adds {path}, the owner's local file" for path in paths if path != "" and is_local(path))
    return list(dict.fromkeys(found))


def branch_log(base: str, head: str) -> str:
    """Every commit of the branch with the paths it adds (renames count as adds), a merge against each parent."""
    fork = _git(["merge-base", base, head]).strip()
    listing = f"--format={_SEPARATOR}%h %s"
    return _git(["log", "-z", "-m", "--no-renames", "--diff-filter=A", listing, "--name-only", f"{fork}..{head}"])


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="fail for a commit of the branch that adds a local file")
    check.add_argument("--base", required=True, help="the branch the commits leave, e.g. origin/main")
    check.add_argument("--head", required=True, help="the branch's tip")
    args = parser.parse_args(argv)
    try:
        found = added_local_files(branch_log(args.base, args.head))
    except subprocess.CalledProcessError as error:
        said: str = error.stderr.decode("utf-8", errors="backslashreplace")
        print(f"local_files: git failed: {error.cmd} answered {error.returncode}: {said}", file=sys.stderr)
        return 2
    for line in found:
        # A name's bytes that are not UTF-8 are shown escaped (`reports/\\xff.md`); the match above read them whole.
        shown: str = line.encode("utf-8", errors="surrogateescape").decode("utf-8", errors="backslashreplace")
        print(f"local_files: {shown}", file=sys.stderr)
    if found:
        print(
            "local_files: drop those commits' adds (git rebase) before pushing; PLAN.md, reports/ and config.toml"
            " stay on this Mac",
            file=sys.stderr,
        )
        return 1
    print("local_files: no commit adds the owner's local files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
