"""Dot's chart palette (item 2116) is one palette on the phone and the web (item 2028): DotNext's `ChartPalette.swift`
holds the same `--chart-*` tokens, light and dark, as the web's `themes.css`.

The web tokens arrive with item 2116 (pull request #1318). Until it merges, `themes.css` defines none and `_ITEM_2116`
(that pull request's values) is what both are held to; once it merges, `themes.css` is read and must match too."""

import re
from pathlib import Path

_ROOT: Path = Path(__file__).resolve().parents[2]
_SWIFT: Path = _ROOT / "ios" / "Next" / "Design" / "ChartPalette.swift"
_THEMES: Path = _ROOT / "src" / "dotagent" / "server" / "static" / "css" / "themes.css"
_SWIFT_TONE: re.Pattern[str] = re.compile(
    r'ChartTone\(token: "(--chart-[a-z0-9-]+)", light: 0x([0-9A-Fa-f]{6}), dark: 0x([0-9A-Fa-f]{6})\)'
)
_CSS_TOKEN: re.Pattern[str] = re.compile(
    r"^\s*(--chart-[a-z0-9-]+):\s*light-dark\(#([0-9a-fA-F]{6}),\s*#([0-9a-fA-F]{6})\);", re.MULTILINE
)

type Tones = dict[str, tuple[str, str]]

_ITEM_2116: Tones = {
    "--chart-1": ("2a78d6", "5195e5"),
    "--chart-2": ("c4511f", "e46c38"),
    "--chart-3": ("0f8c70", "1dac79"),
    "--chart-4": ("a86f00", "c98500"),
    "--chart-5": ("c2457a", "d96a9a"),
    "--chart-6": ("008300", "22b022"),
    "--chart-7": ("6250d6", "9085e9"),
    "--chart-8": ("d03b3b", "e66767"),
    "--chart-seq-1": ("cde2fb", "184f95"),
    "--chart-seq-2": ("86b6ef", "256abf"),
    "--chart-seq-3": ("3987e5", "3987e5"),
    "--chart-seq-4": ("1c5cab", "86b6ef"),
    "--chart-seq-5": ("0d366b", "cde2fb"),
    "--chart-div-neg": ("d03b3b", "e66767"),
    "--chart-div-mid": ("e6e4de", "3a3936"),
    "--chart-div-pos": ("2a78d6", "5195e5"),
    "--chart-pos": ("1b7349", "62cf98"),
    "--chart-neg": ("b8322f", "ff8f88"),
}


def _tones(pattern: re.Pattern[str], text: str) -> Tones:
    return {token: (light.lower(), dark.lower()) for token, light, dark in pattern.findall(text)}


def test_the_phones_chart_palette_is_item_2116s() -> None:
    assert _tones(_SWIFT_TONE, _SWIFT.read_text(encoding="utf-8")) == _ITEM_2116


def test_the_webs_chart_tokens_once_defined_are_the_phones() -> None:
    web: Tones = _tones(_CSS_TOKEN, _THEMES.read_text(encoding="utf-8"))
    assert web in ({}, _ITEM_2116), "themes.css's --chart-* tokens and ChartPalette.swift must stay identical"
