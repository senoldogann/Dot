"""Item 2429: `.github/CODEOWNERS` covers every path REVIEW.md lists under "Always needs a human", the high tier of its
"Risk tiers", so that GitHub asks the owner for each of them; and every path it names exists, so a renamed file cannot
leave a line that guards nothing."""

from pathlib import Path

from dotagent.code_review import human_paths

ROOT: Path = Path(__file__).resolve().parents[2]
OWNER: str = "@senoldogann"


def _owned() -> dict[str, list[str]]:
    lines: list[str] = (ROOT / ".github" / "CODEOWNERS").read_text(encoding="utf-8").splitlines()
    rules: list[list[str]] = [line.split() for line in lines if line.strip() and not line.lstrip().startswith("#")]
    return {rule[0]: rule[1:] for rule in rules}


def test_every_path_that_always_needs_a_human_has_the_owner_as_code_owner() -> None:
    owned: dict[str, list[str]] = _owned()
    listed: tuple[str, ...] = human_paths((ROOT / "REVIEW.md").read_text(encoding="utf-8"))
    assert len(listed) >= 20
    missing: list[str] = [path for path in listed if owned.get(f"/{path}") != [OWNER]]
    assert missing == [], f"add these to .github/CODEOWNERS with {OWNER}: {missing}"


def test_every_code_owners_path_exists_and_is_in_reviews_list() -> None:
    """A line with an owner is a path REVIEW.md lists; a line with none takes a path inside one back out (the issue and
    pull request templates under `.github/`), and must sit inside a listed folder."""
    listed: set[str] = set(human_paths((ROOT / "REVIEW.md").read_text(encoding="utf-8")))
    for pattern, owners in _owned().items():
        path: str = pattern.removeprefix("/")
        assert (ROOT / path).exists(), f"CODEOWNERS names {pattern}, which does not exist"
        if owners:
            assert path in listed, f"CODEOWNERS names {pattern}, which REVIEW.md's 'Always needs a human' does not list"
        else:
            assert any(path.startswith(folder) for folder in listed if folder.endswith("/")), pattern
