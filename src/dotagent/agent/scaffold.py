"""The scaffold of a run: how much help its model gets, from facts and not from one global setting.

Every model's context is :data:`~dotagent.config.CONTEXT_TOKENS` (400,000 tokens): a run elides old tool output and
summarises its older part at fixed shares of it (``[agent] context_elide_share`` and ``context_summarise_share``).
The tier follows how reliably the model worked in its newest runs: a model whose tool calls are often refused before
anything runs (an unknown tool, arguments that were not JSON or did not fit) is ``weak`` and is reminded of its goal
every few steps; every other model is ``standard``. A tier can be set by hand, and is ``standard`` for every model while
``[agent] scaffold`` is ``fixed``. The tool surface follows ``[agent] tool_surface``: with ``auto`` a model of the weak
tier starts with the core tools and turns the other tool groups on when it needs them.

Everything here is pure; the loop reads the profile and acts on the scaffold.
"""

from typing import Literal

from dotagent.config import CONTEXT_TOKENS, AgentConfig, Tier
from dotagent.core.types import FrozenModel, JsonObject
from dotagent.store.models import RunMode
from dotagent.store.stats import ModelProfile

# The newest finished runs a model's profile is read from.
PROFILE_RUNS: int = 30
# How a run offers its tools: all of them at every step, or the core tools and the groups that are on.
type Surface = Literal["full", "grouped"]


class Scaffold(FrozenModel):
    """The help one run of a model gets. ``tool_output_chars`` is the run's budget of a tool's output; ``reason`` says
    why the model has its tier; ``reminder_every`` is the number of steps between two reminders of the goal, ``None``
    when there are none."""

    model: str
    tool_output_chars: int
    tier: Tier
    reason: str
    reminder_every: int | None


def summarise_point(config: AgentConfig) -> float:
    """The estimated prompt past which a run summarises its older part (item 87): ``context_summarise_share`` of
    :data:`~dotagent.config.CONTEXT_TOKENS`."""
    return CONTEXT_TOKENS * config.context_summarise_share


def choose_tier(config: AgentConfig, profile: ModelProfile) -> tuple[Tier, str]:
    """The tier of the profile's model and the reason for it."""
    chosen: Tier | None = config.tiers.get(profile.model)
    if chosen is not None:
        return chosen, "set by hand in [agent] tiers"
    if config.scaffold == "fixed":
        return "standard", '[agent] scaffold is "fixed"'
    needed: int = max(config.profile_min_calls, 1)
    if profile.tool_calls < needed:
        return "standard", f"{profile.tool_calls} tool calls measured, {needed} needed for a judgement"
    share: float = profile.refused_calls / profile.tool_calls
    weak: bool = share >= config.weak_refusal_share
    return ("weak" if weak else "standard"), (
        f"{profile.refused_calls} of {profile.tool_calls} tool calls in the newest {profile.runs} runs were refused "
        f"before they ran ({share:.1%}), {'at or above' if weak else 'below'} {config.weak_refusal_share:.0%}"
    )


def scaffold_for(config: AgentConfig, profile: ModelProfile) -> Scaffold:
    """The scaffold of a run of the profile's model."""
    tier, reason = choose_tier(config, profile)
    return Scaffold(
        model=profile.model,
        tool_output_chars=config.tool_output_chars,
        tier=tier,
        reason=reason,
        reminder_every=config.reminder_every if tier == "weak" else None,
    )


def scaffold_event(scaffold: Scaffold, config: AgentConfig) -> JsonObject:
    """The ``scaffold`` event of a run. ``context_tokens`` is the context of every model, ``summarise_at`` the
    estimated prompt past which the run summarises its older part."""
    return {
        "model": scaffold.model,
        "context_tokens": CONTEXT_TOKENS,
        "summarise_at": round(summarise_point(config)),
        "tool_output_chars": scaffold.tool_output_chars,
        "tier": scaffold.tier,
        "reason": scaffold.reason,
        "reminder_every": scaffold.reminder_every,
    }


def surface_for(config: AgentConfig, scaffold: Scaffold) -> tuple[Surface, str]:
    """How a run with ``scaffold`` offers its tools, and why."""
    if config.tool_surface == "full":
        return "full", '[agent] tool_surface is "full"'
    if config.tool_surface == "grouped":
        return "grouped", '[agent] tool_surface is "grouped"'
    if scaffold.tier == "weak":
        return "grouped", '[agent] tool_surface is "auto" and the model is in the weak tier'
    return "full", '[agent] tool_surface is "auto" and the model is standard'


# The most tools some providers take in one request: Gemini documents 128 function declarations, and OpenAI's API has
# answered more with a 400. A run of more tools starts grouped whatever its surface (item 524), as an MCP server may
# offer any number of them.
MOST_TOOLS_AT_ONCE: int = 128


def surface_for_tools(surface: Surface, reason: str, tools: int) -> tuple[Surface, str]:
    """``surface`` and its ``reason`` for a run of ``tools`` tools, unless they are more than some providers take in one
    request: then grouped, and why."""
    if surface == "full" and tools > MOST_TOOLS_AT_ONCE:
        return "grouped", f"the run has {tools} tools, more than the {MOST_TOOLS_AT_ONCE} some providers take at once"
    return surface, reason


def reminder_due(scaffold: Scaffold, mode: RunMode, steps: int, reminded_at: int) -> bool:
    """Whether a task or research run that is at step ``steps``, and was last reminded at step ``reminded_at`` (0 for
    never), is reminded of its goal now."""
    return scaffold.reminder_every is not None and mode != "chat" and steps - reminded_at >= scaffold.reminder_every
