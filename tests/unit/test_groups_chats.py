"""The chat tools are in a group named for what they are (item 3049, issue #1959 finding F20): ``chats``, not
``office``, which also names the Word, Excel and PowerPoint files ``src/dotagent/office.py`` reads. The desktop
group's line names the deep-os skill, so a run doing a Mac task finds its command map (finding F16).
"""

from dotagent.tools.groups import _GROUP_OF_TOOL, _PURPOSES, group_lines, group_of

CHAT_TOOLS: tuple[str, ...] = (
    "agents_now",
    "read_agent_chat",
    "chats",
    "read_chat",
    "search_chats",
    "send_to_chat",
)


def test_the_chat_tools_are_in_the_chats_group_not_office() -> None:
    assert [group_of(tool) for tool in CHAT_TOOLS] == ["chats"] * len(CHAT_TOOLS)
    assert "office" not in _GROUP_OF_TOOL.values()
    assert "office" not in _PURPOSES
    assert group_lines(CHAT_TOOLS)[0].startswith("- chats: what the other agents do now")


def test_the_desktop_group_line_names_the_deep_os_skill() -> None:
    (line,) = group_lines(["desktop_act", "apple_script"])
    assert "deep-os" in line
