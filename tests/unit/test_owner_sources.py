"""A message the owner speaks in a Talk session is theirs as a typed one is (item 2652): every list of the sources of
runs that names the app's typed message (``UI_SOURCE``, ``"ui"``) names the spoken one too (``VOICE_SOURCE``,
``"voice"``, or ``APP_MESSAGE_SOURCES`` for both), and every comparison of a run's source with the app's alone is listed
here with why. The pre-push review of item 2652 found such lists twice, one after another (the started note, the
owner's words, the outcome check, then a schedule's wait on the owner, the note after a stop and the nightly
reflection)."""

import ast
from pathlib import Path

from dotagent.server import APP_MESSAGE_SOURCES, UI_SOURCE, VOICE_SOURCE

ROOT: Path = Path(__file__).resolve().parents[2] / "src" / "dotagent"
_TYPED: frozenset[str] = frozenset({"UI_SOURCE"})
_SPOKEN: frozenset[str] = frozenset({"VOICE_SOURCE", "APP_MESSAGE_SOURCES"})

# The lists that name the typed message and not the spoken one, on purpose.
LISTS_WITHOUT_VOICE: dict[tuple[str, str], str] = {
    ("agent/declined.py", "OWNER_DECIDERS"): "who answered an approval: a voice never answers one (item 2652)",
    ("store/provenance.py", "MAIN_CHAT_RUNS"): "a spoken request is posted in a chat already there and makes none",
}
# The comparisons of a run's source with the typed message alone, on purpose, by file and function.
COMPARISONS_WITHOUT_VOICE: dict[tuple[str, str], str] = {}


def test_app_message_sources_names_typed_and_spoken_messages() -> None:
    assert frozenset({UI_SOURCE, VOICE_SOURCE}) == APP_MESSAGE_SOURCES


def _names_typed(node: ast.expr) -> bool:
    return (isinstance(node, ast.Name) and node.id in _TYPED) or (isinstance(node, ast.Constant) and node.value == "ui")


def _names_spoken(node: ast.expr) -> bool:
    inner: ast.expr = node.value if isinstance(node, ast.Starred) else node
    return (isinstance(inner, ast.Name) and inner.id in _SPOKEN) or (
        isinstance(inner, ast.Constant) and inner.value == "voice"
    )


def _elements(value: ast.expr | None) -> list[ast.expr]:
    """The elements of a set, tuple or list literal, or of one given to ``frozenset``; none for anything else."""
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "frozenset" and value.args:
        value = value.args[0]
    if isinstance(value, ast.Set | ast.Tuple | ast.List):
        return list(value.elts)
    return []


def _source_lists() -> dict[tuple[str, str], bool]:
    """Each module-level list of sources that names the typed message: whether it names the spoken one too."""
    found: dict[tuple[str, str], bool] = {}
    for path in sorted(ROOT.rglob("*.py")):
        tree: ast.Module = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            target: ast.expr | None = (
                node.targets[0]
                if isinstance(node, ast.Assign) and len(node.targets) == 1
                else node.target
                if isinstance(node, ast.AnnAssign)
                else None
            )
            if not isinstance(target, ast.Name):
                continue
            elements: list[ast.expr] = _elements(node.value)
            if any(_names_typed(element) for element in elements):
                found[(str(path.relative_to(ROOT)), target.id)] = any(_names_spoken(e) for e in elements)
    return found


def _source_comparisons() -> set[tuple[str, str]]:
    """Each function that compares a run's ``source`` with the typed message alone (``==`` or ``!=``)."""
    found: set[tuple[str, str]] = set()
    for path in sorted(ROOT.rglob("*.py")):
        tree: ast.Module = ast.parse(path.read_text(encoding="utf-8"))
        for function in ast.walk(tree):
            if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            for node in ast.walk(function):
                if not isinstance(node, ast.Compare) or not all(isinstance(op, ast.Eq | ast.NotEq) for op in node.ops):
                    continue
                sides: list[ast.expr] = [node.left, *node.comparators]
                if any(_names_typed(side) for side in sides) and any(
                    isinstance(side, ast.Attribute) and side.attr == "source" for side in sides
                ):
                    found.add((str(path.relative_to(ROOT)), function.name))
    return found


def test_every_list_of_the_owners_sources_names_the_spoken_message_beside_the_typed_one() -> None:
    lists: dict[tuple[str, str], bool] = _source_lists()
    assert ("agent/prompt.py", "OWNER_SOURCES") in lists, "the scan found none of the lists it is for"
    missing: set[tuple[str, str]] = {where for where, spoken in lists.items() if not spoken}
    assert missing == set(LISTS_WITHOUT_VOICE), sorted(missing ^ set(LISTS_WITHOUT_VOICE))


def test_no_source_is_compared_with_the_typed_message_alone_but_where_this_test_says_why() -> None:
    assert _source_comparisons() == set(COMPARISONS_WITHOUT_VOICE)
