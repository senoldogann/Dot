"""``dotx import``: bring skills, MCP servers and notes from Claude Code, OpenClaw or Hermes into Dot.

Without ``--apply`` it only prints what it would import. The other app's files are read and not changed. A server
that runs a command is saved switched off.
"""

import sys
from pathlib import Path

from dotagent.cli_commands import Command, ImportCommand
from dotagent.config import AppConfig, load_user_config
from dotagent.core.errors import InvalidValueError
from dotagent.core.paths import (
    added_servers_path,
    connected_servers_path,
    db_path,
    env_file_path,
    screenshots_dir,
    skills_dir,
)
from dotagent.help.added import read_added_servers
from dotagent.help.elsewhere import dot_server_name
from dotagent.importers import ImportInto, apply_import, inspect_import, render_import
from dotagent.plugins.catalog import load_plugins


def source_home() -> Path:
    """The home whose Claude Code, OpenClaw or Hermes files are read."""
    return Path.home()


def taken_server_names(config: AppConfig) -> frozenset[str]:
    """The names Dot's MCP servers have before the Connectors record: ``[[mcp]]``, the plugins' and those added from
    other agents. The daemon leaves out a Connectors server under one of them, so the import does not add one."""
    plugins = load_plugins(config.plugins, config.mcp)
    added = read_added_servers(added_servers_path())
    named: list[str | None] = [dot_server_name(server.name) for server in added.servers]
    return frozenset(
        [
            *(server.name for server in config.mcp),
            *(server.name for server in plugins.servers()),
            *(name for name in named if name is not None),
        ]
    )


async def cmd_import(command: ImportCommand) -> int:
    config = load_user_config()
    dest = ImportInto(
        skills_dir=skills_dir(),
        connected_path=connected_servers_path(),
        env_path=env_file_path(),
        taken_servers=taken_server_names(config),
        note_chars=config.memory.max_chars,
    )
    home: Path = source_home()
    if command.apply:
        outcome = await apply_import(command.source, home, dest, db=db_path(), images=screenshots_dir())
    else:
        outcome = inspect_import(command.source, home, dest)
    sys.stdout.write(render_import(outcome))
    return 0


async def dispatch(command: Command) -> int:
    """Carry out one of this module's commands."""
    match command:
        case ImportCommand():
            return await cmd_import(command)
        case _:
            raise InvalidValueError("not a command of this module", {"name": command.name})
