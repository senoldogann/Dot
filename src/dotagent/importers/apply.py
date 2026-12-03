"""Write an import into Dot's skills folder, the Connectors record and the memory.

The source is not changed. A skill is copied by the same path that adds a skill found on this Mac, and the marker
that path writes is removed: the copy is the owner's skill, not a live link back to the other app. An MCP server is
kept by the Connectors record. A secret value goes to the env file and the record holds ``${NAME}``.
"""

from pathlib import Path

from dotagent.config import load_default_config
from dotagent.core.errors import ConfigError, ElsewhereError, McpError
from dotagent.help.added import add_skill, remove_skill
from dotagent.help.elsewhere import ADDED_MARKER, SKILL_COPY_LIMIT
from dotagent.importers.read import Bundle, ServerWrite, bundle_of
from dotagent.importers.types import ImportInto, ImportOutcome
from dotagent.mcp.connected import keep_connected
from dotagent.memory.service import MemoryIndex, save_memory
from dotagent.secrets import remove_env_value, write_env_value
from dotagent.store.db import Store


def inspect_import(source: str, home: Path, dest: ImportInto) -> ImportOutcome:
    """What importing ``source`` from ``home`` into ``dest`` would do. Nothing is written."""
    bundle: Bundle = bundle_of(source, home, dest)
    return ImportOutcome(plan=bundle.plan, wrote=False, notes_saved=0, notes_already=0)


async def apply_import(source: str, home: Path, dest: ImportInto, *, db: Path, images: Path) -> ImportOutcome:
    """Import ``source`` from ``home`` into ``dest``, and save its notes in the store at ``db``."""
    bundle: Bundle = bundle_of(source, home, dest)
    _copy_skills(dest.skills_dir, bundle)
    _write_servers(dest, bundle.servers)
    saved, already = await _write_notes(dest, bundle.notes, db, images)
    return ImportOutcome(plan=bundle.plan, wrote=True, notes_saved=saved, notes_already=already)


def _copy_skills(folder: Path, bundle: Bundle) -> None:
    for skill in bundle.skills:
        try:
            add_skill(folder, skill, SKILL_COPY_LIMIT)
            marker: Path = folder / skill.name / ADDED_MARKER
            try:
                marker.unlink()
            except OSError:
                remove_skill(folder, skill.agent, skill.name)
                raise
        except ElsewhereError as error:
            raise ConfigError(error.message, {"skill": skill.name}) from error
        except OSError as error:
            raise ConfigError(
                f"the skill {skill.name} cannot be copied ({type(error).__name__})", {"skill": skill.name}
            ) from error


def _write_servers(dest: ImportInto, servers: tuple[ServerWrite, ...]) -> None:
    for server in servers:
        written: list[str] = []
        try:
            for held in server.held:
                write_env_value(dest.env_path, held.env_name, held.value)
                written.append(held.env_name)
            keep_connected(dest.connected_path, server.config)
        except (OSError, ConfigError, McpError) as error:
            for name in written:
                remove_env_value(dest.env_path, name)
            message: str = error.message if isinstance(error, ConfigError | McpError) else type(error).__name__
            raise ConfigError(
                f"the MCP server {server.config.name} was not kept ({message})", {"server": server.config.name}
            ) from error


async def _write_notes(
    dest: ImportInto, notes: tuple[tuple[str, tuple[str, ...]], ...], db: Path, images: Path
) -> tuple[int, int]:
    if not notes:
        return 0, 0
    memory = load_default_config().memory.model_copy(update={"max_chars": dest.note_chars})
    store: Store = await Store.open(db, images)
    try:
        index: MemoryIndex = MemoryIndex(store=store, embedder=None, config=memory)
        saved: int = 0
        already: int = 0
        for text, tags in notes:
            # Another app's notes may hold words its runs read on pages or in mail: each is saved as a note from
            # outside content, never handed to a run at its start, until the owner vouches for it on the Memory page.
            result = await save_memory(index, text, tags, None, None, None, True)
            if result.created:
                saved += 1
            else:
                already += 1
        return saved, already
    finally:
        await store.close()
