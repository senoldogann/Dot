"""The tools that load, list and remove unpacked Chrome extensions in Dot's own browser (item 2322).

A loaded extension is code that sees every page and every signed-in session of that browser, and Dot loads it again at
each start of it: its load is a high-risk install that lasts (``install`` and ``persistence``), asked about as the
policy asks about any install, and waived in yolo and free mode as every other question but a payment is.
"""

from pathlib import Path

from pydantic import Field

from dotagent.browser.extensions import LoadedExtension
from dotagent.policy.paths import PathClass, classify_path, expand_path
from dotagent.policy.types import ActionInfo, Flag
from dotagent.tools.base import (
    ACTING_MODES,
    ALL_MODES,
    RegisteredTool,
    ToolArgs,
    ToolResult,
    make_path_tool,
    make_tool,
    mark_untrusted,
    ok,
)
from dotagent.tools.context import ToolContext

EXTENSION_LOAD_TOOL: str = "browser_extension_load"
LIST_TOOL: str = "browser_extension_list"
REMOVE_TOOL: str = "browser_extension_remove"
# Copying a folder and Chrome's load of it, Chrome started first when it is not running.
_LOAD_TIMEOUT_S: float = 120.0
_QUICK_TIMEOUT_S: float = 45.0
_EXTENSION_ID_PATTERN: str = "^[a-p]{32}$"


def load_flags(path_class: PathClass) -> tuple[Flag, ...]:
    """What loading an extension from a folder of ``path_class`` is: an install that lasts (Dot loads it at each start
    of its Chrome), and a read of a protected location when the folder is one (``secret_access``, refused outside
    yolo: Dot copies the folder from its own process)."""
    flags: tuple[Flag, ...] = ("install", "persistence")
    return ("secret_access", *flags) if path_class == "protected" else flags


def describe_loaded(loaded: LoadedExtension) -> str:
    """One line of an extension a run loaded: its name and version as its manifest gives them, its id, where from."""
    return f"{loaded.name} {loaded.version} (id {loaded.id}), from {loaded.source}"


def listed_line(loaded: LoadedExtension, missed: dict[str, str]) -> str:
    """The list's line of an extension, saying why when the last start of Dot's browser did not load it again."""
    line: str = f"- {describe_loaded(loaded)}"
    if loaded.id in missed:
        line += f"; NOT loaded at this start of the browser: {missed[loaded.id]}"
    return line


class ExtensionLoadArgs(ToolArgs):
    path: str = Field(description="The extension's folder, holding its manifest.json; relative to the workspace.")


class ExtensionRemoveArgs(ToolArgs):
    extension_id: str = Field(pattern=_EXTENSION_ID_PATTERN, description="Its id (browser_extension_list).")


class ExtensionListArgs(ToolArgs):
    pass


def _load_tool() -> RegisteredTool:
    def classify(args: ExtensionLoadArgs, ctx: ToolContext) -> ActionInfo:
        folder: Path = expand_path(args.path, ctx.workspace)
        path_class: PathClass = classify_path(folder, ctx.workspace, ctx.runtime.protected, ctx.runtime.dot_paths)
        # Dot's own process copies the folder: named as read, so that a run nobody started loads nothing its sandbox
        # seals (item 2026).
        return ActionInfo(
            tool=EXTENSION_LOAD_TOOL,
            kind="app_control",
            risk="high",
            summary=f"Load the Chrome extension in {folder} into Dot's browser, where it sees every page and sign-in",
            target=str(folder),
            flags=load_flags(path_class),
            reads=(str(folder),),
        )

    async def run(args: ExtensionLoadArgs, ctx: ToolContext, authorized: ActionInfo) -> ToolResult:
        # The folder as it was resolved when the call was allowed, not resolved again.
        loaded: LoadedExtension = await ctx.browser.load_extension(Path(authorized.reads[0]))
        # The name and version are the extension author's words.
        return mark_untrusted(
            ok(
                f"Loaded {describe_loaded(loaded)} into Dot's browser. It runs in every tab from now on, and Dot loads "
                "it again each time its browser starts, until browser_extension_remove removes it. Chrome runs a "
                "copy of the folder: after changing the folder, load it again."
            )
        )

    return make_path_tool(
        name=EXTENSION_LOAD_TOOL,
        description="Load an unpacked Chrome extension into Dot's browser, kept across restarts until removed.",
        args_model=ExtensionLoadArgs,
        modes=ACTING_MODES,
        parallel_safe=False,
        timeout_s=_LOAD_TIMEOUT_S,
        classify=classify,
        run=run,
    )


def _list_tool() -> RegisteredTool:
    def classify(args: ExtensionListArgs, ctx: ToolContext) -> ActionInfo:
        return ActionInfo(
            tool=LIST_TOOL,
            kind="browser_read",
            risk="safe",
            summary="List the extensions loaded into Dot's browser",
            target="",
            flags=(),
        )

    async def run(args: ExtensionListArgs, ctx: ToolContext) -> ToolResult:
        loaded: tuple[LoadedExtension, ...] = await ctx.browser.list_extensions()
        damaged: str | None = ctx.browser.extension_record_damaged()
        if damaged is not None and not loaded:
            return ok(f"No extension is loaded into Dot's browser: at its start, {damaged}")
        if not loaded:
            return ok("No extension was loaded into Dot's browser.")
        missed: dict[str, str] = ctx.browser.extensions_missed()
        lines: str = "\n".join(listed_line(extension, missed) for extension in loaded)
        return mark_untrusted(ok(f"Extensions loaded into Dot's browser, loaded again at each of its starts:\n{lines}"))

    return make_tool(
        name=LIST_TOOL,
        description="The extensions browser_extension_load loaded. Read only.",
        args_model=ExtensionListArgs,
        modes=ALL_MODES,
        parallel_safe=True,
        timeout_s=_QUICK_TIMEOUT_S,
        classify=classify,
        run=run,
    )


def _remove_tool() -> RegisteredTool:
    def classify(args: ExtensionRemoveArgs, ctx: ToolContext) -> ActionInfo:
        return ActionInfo(
            tool=REMOVE_TOOL,
            kind="app_control",
            risk="medium",
            summary=f"Remove the extension {args.extension_id} from Dot's browser",
            target=args.extension_id,
            flags=(),
        )

    async def run(args: ExtensionRemoveArgs, ctx: ToolContext) -> ToolResult:
        removed: LoadedExtension = await ctx.browser.remove_extension(args.extension_id)
        return mark_untrusted(
            ok(f"Removed {describe_loaded(removed)} from Dot's browser; it is not loaded at its next start.")
        )

    return make_tool(
        name=REMOVE_TOOL,
        description="Remove an extension browser_extension_load loaded.",
        args_model=ExtensionRemoveArgs,
        modes=ACTING_MODES,
        parallel_safe=False,
        timeout_s=_QUICK_TIMEOUT_S,
        classify=classify,
        run=run,
    )


def build_extension_tools() -> tuple[RegisteredTool, ...]:
    """The three extension tools, in the browser group by their names."""
    return (_load_tool(), _list_tool(), _remove_tool())
