"""Keep Ruff C901 scores in src from growing above the limit or the existing debt."""

import argparse
import ast
import json
import os
import re
import subprocess
import tokenize
from collections import Counter
from pathlib import Path

BASELINE = Path("scripts/complexity_baseline.tsv")
LIMIT = 10
_SCORE = re.compile(r"\((\d+) > \d+\)$")


class _Definitions(ast.NodeVisitor):
    """Match Ruff's line positions to qualified names independent of other line changes."""

    def __init__(self) -> None:
        self.lines: dict[int, str] = {}
        self.scope: tuple[str, ...] = ()
        self.names: Counter[tuple[str, ...]] = Counter()

    def _definition(self, node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        parent = self.scope
        name = (*parent, node.name)
        self.names[name] += 1
        occurrence = self.names[name]
        self.scope = (*parent, f"{node.name}#{occurrence}" if occurrence > 1 else node.name)
        if not isinstance(node, ast.ClassDef):
            self.lines[node.lineno] = ".".join(self.scope)
        self.generic_visit(node)
        self.scope = parent

    visit_ClassDef = visit_FunctionDef = visit_AsyncFunctionDef = _definition


def measure(root: Path, ruff: str) -> dict[str, int]:
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "src"], cwd=root)
    files = sorted({os.fsdecode(path) for path in tracked.split(b"\0") if path.endswith((b".py", b".pyi"))})
    if not files:
        return {}
    result = subprocess.run(
        [
            ruff,
            "check",
            "--isolated",
            "--ignore-noqa",
            "--no-cache",
            "--select",
            "C901",
            "--config",
            f"lint.mccabe.max-complexity={LIMIT}",
            "--output-format=json",
            "--",
            *files,
        ],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode not in (0, 1):
        raise ValueError(f"Ruff could not measure C901: {result.stderr.strip()}")
    definitions: dict[Path, dict[int, str]] = {}
    scores: dict[str, int] = {}
    for diagnostic in json.loads(result.stdout):
        path = Path(diagnostic["filename"])
        if diagnostic["code"] != "C901":
            raise ValueError(f"{path}: Ruff could not measure C901: {diagnostic['message']}")
        if path not in definitions:
            names = _Definitions()
            with tokenize.open(path) as source:
                names.visit(ast.parse(source.read(), filename=str(path)))
            definitions[path] = names.lines
        name = definitions[path].get(diagnostic["location"]["row"])
        score = _SCORE.search(diagnostic["message"])
        if name is None or score is None:
            raise ValueError(f"{path}: unrecognized Ruff C901 diagnostic: {diagnostic}")
        scores[f"{path.relative_to(root).as_posix()}::{name}"] = int(score[1])
    return scores


def baseline_text(scores: dict[str, int]) -> str:
    return "".join(f"{key}\t{score}\n" for key, score in sorted(scores.items()))


def read_baseline(snapshot: str) -> dict[str, int]:
    scores: dict[str, int] = {}
    for line in snapshot.splitlines():
        key, value = line.split("\t")
        scores[key] = int(value)
    if any(score <= LIMIT for score in scores.values()) or baseline_text(scores) != snapshot:
        raise ValueError(f"{BASELINE}: expected sorted unique keys and scores above {LIMIT}")
    return scores


def violations(actual: dict[str, int], recorded: dict[str, int], previous: dict[str, int]) -> list[str]:
    reasons: list[str] = []
    for key, score in sorted(actual.items()):
        if key not in previous:
            reasons.append(f"{key}: new C901 offender ({score} > {LIMIT}); simplify the function")
        elif score > previous[key]:
            reasons.append(f"{key}: C901 increased from {previous[key]} to {score}; simplify the function")
        elif score != recorded.get(key):
            reasons.append(f"{key}: record its current C901 score of {score} in {BASELINE}")
    for key, score in sorted(recorded.items()):
        if key not in actual:
            reasons.append(f"{key}: remove the stale entry from {BASELINE}")
        if key not in previous or score > previous[key]:
            reasons.append(f"{key}: {BASELINE} cannot add an entry or raise a score")
    return reasons


def worktree_baseline(root: Path) -> dict[str, int]:
    path = root / BASELINE
    fields = subprocess.check_output(
        ["git", "-C", str(root), "ls-files", "--stage", "--", str(BASELINE)], text=True
    ).split()
    if (
        len(fields) != 4
        or fields[0] not in {"100644", "100755"}
        or path.resolve() != root.resolve() / BASELINE
        or not path.is_file()
    ):
        raise ValueError(f"{BASELINE}: expected a tracked regular file")
    return read_baseline(path.read_text(encoding="utf-8"))


def previous_baseline(root: Path, base: str) -> dict[str, int]:
    git = ["git", "-C", str(root)]
    listing = subprocess.check_output([*git, "ls-tree", base, "--", str(BASELINE)], text=True)
    if listing:
        if listing.split()[0] not in {"100644", "100755"}:
            raise ValueError(f"{BASELINE}: expected a regular file in the base commit")
        return read_baseline(subprocess.check_output([*git, "show", f"{base}:{BASELINE}"], text=True))
    # The introduction of this check may seed the list, but may not change the source it measures.
    subprocess.run([*git, "diff", "--quiet", base, "--", "src"], check=True)
    return worktree_baseline(root)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="Compare the recorded scores against this git ref")
    parser.add_argument("--ruff", default="ruff")
    parser.add_argument("--snapshot", action="store_true", help="Print current scores without updating the baseline")
    args = parser.parse_args()
    root = Path.cwd()
    try:
        actual = measure(root, args.ruff)
        if args.snapshot:
            print(baseline_text(actual), end="")
            return 0
        recorded = worktree_baseline(root)
        previous = previous_baseline(root, args.base) if args.base else recorded
        problems = violations(actual, recorded, previous)
    except (OSError, subprocess.SubprocessError, SyntaxError, ValueError) as error:
        parser.exit(1, f"Complexity check failed: {error}\n")
    for problem in problems:
        print(problem)
    return int(bool(problems))


if __name__ == "__main__":
    raise SystemExit(main())
