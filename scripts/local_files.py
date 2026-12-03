"""No commit of a branch adds the owner's local files (item 2592).

`PLAN.md` (the working notes of a change), anything under `reports/` (what audits and measurements wrote) and the root's
`config.toml` (the owner's own configuration) stay on the Mac they were written on. `.gitignore` keeps them out of
`git add`, but `git add -f` gets past it, and a file one commit adds and the next deletes is still pushed, in the
first commit, for anyone who reads the branch. So this reads every commit of the branch, not only its last tree, and
fails for one that adds any of them. tests/unit/test_local_files_untracked.py holds the tree to the same list.

Stdlib only. Usage: ``local_files.py check --base <rev> --head <rev>``: the branch is read from where it leaves
``--base`` (their merge base). Exit 0: no commit adds one; 1: the commits that do, listed; 2: git failed.
"""

import argparse
import subprocess
import sys

# The owner's local files, as git pathspecs from the repository's root.
LOCAL_ONLY: tuple[str, ...] = ("PLAN.md", "reports", "config.toml")
# What separates one commit's block from the next in `git log`'s output.
_SEPARATOR = "\x1e"


def _git(arguments: list[str]) -> str:
    return subprocess.run(["git", *arguments], check=True, capture_output=True, text=True).stdout


def added_local_files(log: str) -> list[str]:
    """One line per commit of ``log`` (``git log --format=<separator>%h %s --name-only``) and local file it adds."""
    found: list[str] = []
    for block in log.split(_SEPARATOR):
        lines = [line for line in block.splitlines() if line.strip() != ""]
        if lines:
            found.extend(f"{lines[0]}\n adds {path}, the owner's local file" for path in lines[1:])
    return found


def branch_log(base: str, head: str) -> str:
    """The commits of the branch that add one of `LOCAL_ONLY`, each with the paths it adds (renames count as adds)."""
    fork = _git(["merge-base", base, head]).strip()
    return _git(
        [
            "log",
            "--no-renames",
            "--diff-filter=A",
            f"--format={_SEPARATOR}%h %s",
            "--name-only",
            f"{fork}..{head}",
            "--",
            *(f":(top){path}" for path in LOCAL_ONLY),
        ]
    )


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
        print(f"local_files: git failed: {error.cmd} answered {error.returncode}: {error.stderr}", file=sys.stderr)
        return 2
    for line in found:
        print(f"local_files: {line}", file=sys.stderr)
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
