"""Every tool of Dot's own has its words on the web, in both languages (item 2276): a step's row and a helper's line
call a tool by what it does ("Read page requests", "Sayfanın isteklerini oku"), never by the name a model calls it
by. Before, 52 of the 126 tools had none and showed as "Browser requests", "Code run", "Recon", whatever the
interface's language."""

import json
import re
from pathlib import Path

_ROOT: Path = Path(__file__).resolve().parents[2]
_JS: Path = _ROOT / "src" / "dotagent" / "server" / "static" / "js"
# The tools as the registry offers them, which ``test_prompt_surface.py`` holds to the registry.
_TOOLS: Path = _ROOT / "tests" / "fixtures" / "prompt_surface" / "tools.json"


def _tool_words() -> dict[str, str]:
    """``TOOL_WORDS`` of ``tools.js``: each tool's name and the key of its words."""
    text: str = (_JS / "tools.js").read_text()
    block: str = text[text.index("const TOOL_WORDS = {") :]
    return dict(re.findall(r'^\s+([a-z_0-9]+): "([\w.]+)",$', block[: block.index("};")], re.MULTILINE))


def _catalogue(name: str) -> dict[str, str]:
    """The words of the tools in a language's catalogue, by key."""
    return dict(re.findall(r'^\s+"(tools\.\w+)": "(.+)",$', (_JS / "lang" / name).read_text(), re.MULTILINE))


def test_every_registered_tool_has_its_words_in_english_and_in_turkish() -> None:
    words: dict[str, str] = _tool_words()
    registered: list[str] = [tool["name"] for tool in json.loads(_TOOLS.read_text())]
    assert len(registered) > 100
    assert [name for name in registered if name not in words] == []
    english: dict[str, str] = _catalogue("en.js")
    turkish: dict[str, str] = _catalogue("tr.js")
    for tool, key in words.items():
        assert english.get(key, "") != "", (tool, key)
        assert turkish.get(key, "") != "", (tool, key)
