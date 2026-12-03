"""The text ``dotx import`` prints. A secret value is not in it."""

from dotagent.core.text import redact_secrets
from dotagent.importers.types import ImportOutcome, PlannedSecret, PlannedServer, PlannedSkill


def render_import(outcome: ImportOutcome) -> str:
    """``outcome`` as lines for the terminal. A dry run says nothing was written."""
    plan = outcome.plan
    lines: list[str] = [f"{plan.label} (imported)" if outcome.wrote else f"{plan.label} (dry run, nothing written)"]
    if (
        not plan.skills
        and not plan.servers
        and not plan.notes
        and not plan.secrets
        and not plan.problems
        and plan.secret_lines == 0
    ):
        lines.append("Nothing to import.")
        return _finish(lines)
    if plan.skills:
        lines.append("Skills:")
        lines.extend(_skill(skill) for skill in plan.skills)
    if plan.servers:
        lines.append("MCP servers:")
        for server in plan.servers:
            lines.extend(_server_lines(server))
    if plan.secrets:
        lines.append("Secrets:")
        lines.extend(_secret(secret, outcome.wrote) for secret in plan.secrets)
    if plan.notes or plan.secret_lines:
        lines.append("Notes:")
        if outcome.wrote:
            lines.append(f"  saved {outcome.notes_saved}, {outcome.notes_already} already saved")
        else:
            lines.extend(f"  {note.count} from {note.path}" for note in plan.notes)
        if plan.secret_lines:
            noun: str = "line" if plan.secret_lines == 1 else "lines"
            lines.append(f"  {plan.secret_lines} {noun} that look like a secret were left out")
    if plan.problems:
        lines.append("Left out:")
        lines.extend(f"  {problem.path}: {problem.reason}" for problem in plan.problems)
    return _finish(lines)


def _skill(skill: PlannedSkill) -> str:
    if skill.refusal is not None:
        return f"  {skill.name} — left out: {skill.refusal}"
    if skill.already:
        return f"  {skill.name} — already in Dot"
    return f"  {skill.name} — {skill.description}"


def _server(server: PlannedServer) -> str:
    if server.refusal is not None:
        return f"  {server.name} — left out: {server.refusal}"
    if server.already:
        return f"  {server.name} — already in Dot"
    if server.runs_command:
        return f"  {server.name} — command {server.reaches}, off until you turn it on"
    state: str = "on" if server.enabled else "off"
    return f"  {server.name} — {server.reaches}, {state}"


def _server_lines(server: PlannedServer) -> list[str]:
    return [_server(server), *(f"    {warning}" for warning in server.warnings)]


def _secret(secret: PlannedSecret, wrote: bool) -> str:
    if secret.ready:
        verb: str = "written" if wrote else "would be written"
        return f"  {secret.server} {secret.label} — {verb} to .env as {secret.env_name}"
    return f"  {secret.server} {secret.label} — enter on the Mac ({secret.env_name})"


def _finish(lines: list[str]) -> str:
    shown: list[str] = []
    for line in lines:
        redacted: str = redact_secrets(line)
        shown.append("".join(char if char.isprintable() else "?" for char in redacted))
    return "\n".join(shown) + "\n"
