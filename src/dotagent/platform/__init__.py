"""Host platform capability discovery (item 2933)."""

from dotagent.platform.capabilities import (
    PORTABLE_TOOL_GROUPS,
    HostCapabilities,
    HostPlatform,
    detect_capabilities,
    supported_tool_groups,
)

__all__ = [
    "PORTABLE_TOOL_GROUPS",
    "HostCapabilities",
    "HostPlatform",
    "detect_capabilities",
    "supported_tool_groups",
]
