"""A skill's example prompt (item 2863): the optional ``example`` of its frontmatter, kept as written (trimmed, cut to
:data:`EXAMPLE_CHARS`), left out when it is no text, and offered by the palette for the owner's Try."""

from pathlib import Path

from dotagent.server.palette import palette_view
from dotagent.skills.parse import parse_others_skill, parse_skill
from dotagent.skills.types import EXAMPLE_CHARS, Skill

_PATH: Path = Path("/tmp/skills/weekly-mail/SKILL.md")


def _text(extra: str) -> str:
    return f"---\nname: weekly-mail\ndescription: Send the weekly mail.\n{extra}---\nSend it.\n"


def test_a_skill_keeps_the_example_its_frontmatter_gives() -> None:
    skill: Skill = parse_skill(_PATH, _text("example: Send this week's mail to the team.\n"), "home")
    assert skill.example == "Send this week's mail to the team."
    block: Skill = parse_skill(_PATH, _text("example: |\n  Send the mail.\n  Then tell me.\n"), "home")
    assert block.example == "Send the mail.\nThen tell me."


def test_a_skill_without_a_usable_example_has_none() -> None:
    assert parse_skill(_PATH, _text(""), "home").example is None
    assert parse_skill(_PATH, _text("example: '   '\n"), "home").example is None
    # Another agent's skill may hold anything under the key: it still loads, with no example.
    assert parse_skill(_PATH, _text("example: {prompt: Send it}\n"), "home").example is None
    assert parse_skill(_PATH, _text("example: [a, b]\n"), "home").example is None
    assert parse_others_skill(_PATH, "Send the weekly mail.", "home").example is None


def test_a_long_example_is_cut_to_the_most() -> None:
    skill: Skill = parse_skill(_PATH, _text(f"example: {'word ' * 500}\n"), "home")
    assert skill.example is not None
    assert len(skill.example) <= EXAMPLE_CHARS
    assert skill.example.startswith("word word")


def test_the_palette_offers_the_example_and_none_for_a_skill_without() -> None:
    with_one: Skill = parse_skill(_PATH, _text("example: Send this week's mail.\n"), "home")
    without: Skill = parse_skill(Path("/tmp/skills/other/SKILL.md"), _text("").replace("weekly-mail", "other"), "home")
    view = palette_view([with_one, without], frozenset(), [], {}, [])
    assert {skill.name: skill.example for skill in view.skills} == {
        "other": None,
        "weekly-mail": "Send this week's mail.",
    }
