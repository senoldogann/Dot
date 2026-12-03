"""What ``dotx import`` would bring in, with no secret value in it.

A secret from an MCP server's environment or headers is named (the ``.env`` entry it would take, and whether the
value is a single line the import can write) and is not kept on the plan. The words of a note are written only when
the import is applied, into Dot's memory, and are not part of the plan that a dry run prints.
"""

from pathlib import Path
from typing import Literal

from pydantic import Field

from dotagent.core.types import FrozenModel

type ImportSource = Literal["claude-code", "openclaw", "hermes"]


class ImportInto(FrozenModel):
    """Where an import writes: Dot's skills folder, the Connectors record and the env file, and the names of MCP
    servers Dot already has. ``note_chars`` is the memory's limit for one note."""

    skills_dir: Path
    connected_path: Path
    env_path: Path
    taken_servers: frozenset[str] = Field(default_factory=frozenset)
    note_chars: int = Field(default=600, ge=3)


class PlannedSkill(FrozenModel):
    """A skill folder that would be copied. ``refusal`` is why it would not be; ``already`` means Dot's skills folder
    has that name."""

    name: str
    description: str
    already: bool
    refusal: str | None


class PlannedServer(FrozenModel):
    """An MCP server that would be added on Connectors. ``runs_command`` is a server Dot would start. ``enabled`` is
    how it would be saved: a command is off until the owner turns it on. ``reaches`` is the program's base name or the
    host, never a secret."""

    name: str
    reaches: str
    runs_command: bool
    enabled: bool
    already: bool
    refusal: str | None
    warnings: tuple[str, ...] = ()


class PlannedSecret(FrozenModel):
    """A secret taken out of a server's environment or headers. ``ready`` means the source holds one single line that
    would be written to ``env_name``; otherwise the owner enters it on the Mac. The value is not here."""

    server: str
    label: str
    env_name: str
    ready: bool


class PlannedNotes(FrozenModel):
    """How many memory notes one file would become. The words themselves are not kept on the plan."""

    path: str
    count: int


class ImportProblem(FrozenModel):
    """A file or an entry that could not be imported, and why, with no value from the file."""

    path: str
    reason: str


class ImportPlan(FrozenModel):
    """Everything a dry run prints. Nothing here is a secret value."""

    source: ImportSource
    label: str
    skills: tuple[PlannedSkill, ...]
    servers: tuple[PlannedServer, ...]
    notes: tuple[PlannedNotes, ...]
    secrets: tuple[PlannedSecret, ...]
    problems: tuple[ImportProblem, ...]
    secret_lines: int

    def server_named(self, name: str) -> PlannedServer:
        """The planned server ``name``."""
        found: PlannedServer | None = next((server for server in self.servers if server.name == name), None)
        if found is None:
            raise KeyError(name)
        return found


class ImportOutcome(FrozenModel):
    """A plan, and what an apply wrote. ``wrote`` is false for a dry run, which saves no note."""

    plan: ImportPlan
    wrote: bool
    notes_saved: int
    notes_already: int
