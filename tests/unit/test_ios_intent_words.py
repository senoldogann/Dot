"""App Store Connect refuses a build whose App Intent or App Shortcut words name Apple's products or Siri (error 90626,
"Invalid Siri Support": Dot Next's first TestFlight upload, 2026-12-05, said "this iPhone" in an intent's description).
The check reads the Swift of every App Intent and App Shortcut and fails on such a word before an upload does."""

import re
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parents[2]
# The intent's metadata App Store Connect reads: its title, its description, its shortcut's phrases and short title.
METADATA: re.Pattern[str] = re.compile(r"\b(title|IntentDescription|phrases|shortTitle)\b")
LITERAL: re.Pattern[str] = re.compile(r'"((?:[^"\\]|\\.)*)"')
REFUSED: re.Pattern[str] = re.compile(r"\b(iPhone|iPad|Siri|Apple)\b", re.IGNORECASE)


def _intent_sources() -> list[Path]:
    return sorted(
        path
        for path in (ROOT / "ios").rglob("*.swift")
        if re.search(r":\s*(AppIntent|AppShortcutsProvider)\b", path.read_text(encoding="utf-8"))
    )


def test_some_intents_are_read() -> None:
    assert _intent_sources(), "no App Intent found under ios/: the check below would pass on nothing"


def test_no_intent_metadata_names_apples_products_or_siri() -> None:
    found: set[str] = set()
    for path in _intent_sources():
        lines: list[str] = path.read_text(encoding="utf-8").splitlines()
        for index, line in enumerate(lines):
            if not METADATA.search(line):
                continue
            # A description's words often stand on the line after `IntentDescription(`.
            for number in range(index, min(index + 3, len(lines))):
                for literal in LITERAL.findall(lines[number]):
                    if REFUSED.search(literal):
                        found.add(f"{path.relative_to(ROOT)}:{number + 1}: {literal}")
    assert not found, "App Store Connect refuses these words in an intent's metadata (90626):\n" + "\n".join(
        sorted(found)
    )
