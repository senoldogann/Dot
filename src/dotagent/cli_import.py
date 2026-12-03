"""``dotx import``: bring skills, MCP servers and notes from Claude Code, OpenClaw or Hermes into Dot.

Without ``--apply`` it only prints what it would import. The other app's files are read and not changed. A server
that runs a command is saved switched off.
"""

import sys
from pathlib import Path

from dotagent.cli_commands import Command, ImportCommand
from dotagent.config import load_user_config
from dotagent.core.errors import InvalidValueError
from dotagent.core.paths import connected_servers_path, db_path, env_file_path, screenshots_dir, skills_dir
from dotagent.importers import ImportInto, apply_import, inspect_import, render_import


def source_home() -> Path:
    """The home whose Claude Code, OpenClaw or Hermes files are read."""
    return Path.home()


async def cmd_import(command: ImportCommand) -> int:
    config = load_user_config()
    dest = ImportInto(
        skills_dir=skills_dir(),
        connected_path=connected_servers_path(),
        env_path=env_file_path(),
        taken_servers=frozenset(server.name for server in config.mcp),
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
