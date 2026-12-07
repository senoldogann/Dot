"""The set of tools a run can use, filtered by run mode."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from dotagent.core.errors import ConfigError
from dotagent.llm.types import ToolSpec
from dotagent.store.models import RunMode
from dotagent.tools.base import RegisteredTool

# Tools that became a mode of another (items 2773 and 2775). A list of tools saved before (an agent's) still names the
# old one: it is read as the tool that has its work now. ``memory_search`` stays a tool of its own: an agent allowed to
# read the notes is not allowed to write them by that.
RENAMED_TOOLS: dict[str, str] = {
    "web_crawl": "web_fetch",
    "web_extract": "web_fetch",
    "memory_save": "memory",
    "memory_update": "memory",
    "memory_forget": "memory",
}


def current_tool_names(names: Iterable[str]) -> tuple[str, ...]:
    """``names`` with each renamed tool (:data:`RENAMED_TOOLS`) as the tool it is now, each name once."""
    return tuple(dict.fromkeys(RENAMED_TOOLS.get(name, name) for name in names))


@dataclass(frozen=True)
class ToolRegistry:
    tools: dict[str, RegisteredTool]


def build_registry(groups: Sequence[Sequence[RegisteredTool]]) -> ToolRegistry:
    """Merge tool groups; a name that appears twice is a configuration error."""
    merged: dict[str, RegisteredTool] = {}
    for group in groups:
        for tool in group:
            name: str = tool.spec.name
            if name in merged:
                raise ConfigError("two tools share a name", {"name": name})
            merged[name] = tool
    return ToolRegistry(tools=merged)


def tools_for_mode(registry: ToolRegistry, mode: RunMode) -> tuple[RegisteredTool, ...]:
    return tuple(tool for tool in registry.tools.values() if mode in tool.modes)


def specs_for_mode(registry: ToolRegistry, mode: RunMode) -> tuple[ToolSpec, ...]:
    return tuple(tool.spec for tool in tools_for_mode(registry, mode))
