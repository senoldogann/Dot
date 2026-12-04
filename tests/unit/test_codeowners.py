"""Item 2429: `.github/CODEOWNERS` covers every path REVIEW.md lists under "Always needs a human", the high tier of its
"Risk tiers", so that GitHub asks the owner for each of them; and every path it names exists, so a renamed file cannot
leave a line that guards nothing. Two kinds of line guard what is not there yet (item 2597): a `**/<name>` pattern for
an agent's instruction file at any depth, and a file named in `ABSENT_ON_PURPOSE`, which a change that adds it must
bring to the owner; each is held to what the review's own matcher does with it."""

from pathlib import Path

from dotagent.code_review import human_paths, matches_human_path, touches_human_path

ROOT: Path = Path(__file__).resolve().parents[2]
OWNER: str = "@senoldogann"
# Files the repository does not hold on purpose whose addition still needs the owner: CONTRIBUTING.md was deleted by
# item 2597, and an agent would read one a change brought back.
ABSENT_ON_PURPOSE: frozenset[str] = frozenset({"CONTRIBUTING.md"})


def _owned() -> dict[str, list[str]]:
    lines: list[str] = (ROOT / ".github" / "CODEOWNERS").read_text(encoding="utf-8").splitlines()
    rules: list[list[str]] = [line.split() for line in lines if line.strip() and not line.lstrip().startswith("#")]
    return {rule[0]: rule[1:] for rule in rules}


def _key(path: str) -> str:
    """The CODEOWNERS pattern for a path REVIEW.md lists: anchored at the root, but for a `**/<name>` pattern."""
    return path if path.startswith("**/") else f"/{path}"


def test_every_path_that_always_needs_a_human_has_the_owner_as_code_owner() -> None:
    owned: dict[str, list[str]] = _owned()
    listed: tuple[str, ...] = human_paths((ROOT / "REVIEW.md").read_text(encoding="utf-8"))
    assert len(listed) >= 20
    missing: list[str] = [path for path in listed if owned.get(_key(path)) != [OWNER]]
    assert missing == [], f"add these to .github/CODEOWNERS with {OWNER}: {missing}"


def test_every_code_owners_path_exists_and_is_in_reviews_list() -> None:
    """A line with an owner is a path REVIEW.md lists; a line with none takes a path inside one back out (the issue and
    pull request templates under `.github/`), and must sit inside a listed folder. A path that does not exist is a
    `**/<name>` pattern or a file of `ABSENT_ON_PURPOSE`, and the review's matcher takes it as needing the owner."""
    listed: set[str] = set(human_paths((ROOT / "REVIEW.md").read_text(encoding="utf-8")))
    for pattern, owners in _owned().items():
        path: str = pattern.removeprefix("/")
        if path.startswith("**/"):
            name: str = path.removeprefix("**/")
            assert "*" not in name and "/" not in name, f"CODEOWNERS pattern {pattern} is not **/<name>"
            assert touches_human_path([name, f"docs/{name}", f"src/dotagent/{name}"], [path]), pattern
        elif not (ROOT / path).exists():
            assert path in ABSENT_ON_PURPOSE, f"CODEOWNERS names {pattern}, which does not exist"
            assert touches_human_path([path], sorted(listed)), pattern
        if owners:
            assert path in listed, f"CODEOWNERS names {pattern}, which REVIEW.md's 'Always needs a human' does not list"
        else:
            assert any(path.startswith(folder) for folder in listed if folder.endswith("/")), pattern


def test_a_pattern_for_any_depth_matches_the_name_alone_and_nothing_longer() -> None:
    assert matches_human_path("CLAUDE.md", "**/CLAUDE.md")
    assert matches_human_path("docs/deep/CLAUDE.md", "**/CLAUDE.md")
    assert not matches_human_path("docs/NOTCLAUDE.md", "**/CLAUDE.md")
    assert not matches_human_path("docs/CLAUDE.md.bak", "**/CLAUDE.md")
    assert not matches_human_path("docs/CLAUDE.md", "CLAUDE.md")
