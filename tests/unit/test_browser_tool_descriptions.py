"""Model-facing guidance for making fewer calls while working in the browser."""

import json
from pathlib import Path

from dotagent.tools.browser import build_browser_tools


def test_browser_act_starts_with_guidance_to_batch_a_predictable_form() -> None:
    tools = {tool.spec.name: tool.spec.description for tool in build_browser_tools()}
    opening = tools["browser_act"].split(". ", 1)[0].lower()
    assert "every predictable step" in opening
    assert "one batch" in opening
    assert "fills, selects and submit" in opening
    assert "10 by default" in opening
    assert "new look" in tools["browser_act"]


def test_both_data_tools_tell_the_model_to_read_background_json_first() -> None:
    tools = {tool.spec.name: tool.spec.description for tool in build_browser_tools()}
    assert tools["browser_eval"].startswith("For page data, try browser_requests before writing a script.")
    assert tools["browser_requests"].startswith("For page data, use this before browser_eval")
    assert "read one by number for its JSON" in tools["browser_requests"]


def test_the_prompt_snapshot_matches_the_three_browser_description_strings() -> None:
    tools = {tool.spec.name: tool.spec.description for tool in build_browser_tools()}
    path = Path(__file__).resolve().parents[1] / "fixtures" / "prompt_surface" / "tools.json"
    frozen = {tool["name"]: tool["description"] for tool in json.loads(path.read_text(encoding="utf-8"))}
    for name in ("browser_act", "browser_eval", "browser_requests"):
        assert frozen[name] == tools[name]
