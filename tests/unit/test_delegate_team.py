"""Item 950: with a team, delegate and create_agent take the agents considered and why none fits; without that line
they are refused with the team listed, so that the run looks at it before it hands work to a helper or makes an agent
beside one that has the role."""

import pytest

from dotagent.core.errors import ToolSteer
from dotagent.store.models import AgentRecord
from dotagent.tools.delegate import checked_considered, close_agents, fitting_agents, team_listing


def _agent(name: str, role: str) -> AgentRecord:
    return AgentRecord.model_construct(id=f"agt_{name.lower()}", name=name, role=role)


_TEAM: list[AgentRecord] = [
    _agent("Research Desk", "Answers research questions from the public web with sources."),
    _agent("Growth Lead", "Plans the launch and runs the calendar."),
]


def test_with_no_team_nothing_is_asked() -> None:
    assert checked_considered("", [], "send it to them") is None


def test_with_a_team_the_line_is_asked_for_with_the_team_listed() -> None:
    for missing in ("", "   "):
        # A steer, not a failure (item 1722): the tools' error rates do not count it.
        with pytest.raises(ToolSteer) as refused:
            checked_considered(missing, _TEAM, "send the part to the agent whose role fits it")
        said: str = refused.value.message
        assert "send the part to the agent whose role fits it" in said and "agents_considered" in said
        assert said.endswith(team_listing(_TEAM))
    assert checked_considered("  Research Desk answers questions;  this one runs code. ", _TEAM, "x") == (
        "Research Desk answers questions; this one runs code."
    )


def test_the_team_is_listed_a_line_each_by_name_and_role() -> None:
    long: AgentRecord = _agent("Writer", "word " * 60)
    listed: str = team_listing([*_TEAM, long])
    assert listed.splitlines()[:2] == [
        "- Research Desk: Answers research questions from the public web with sources.",
        "- Growth Lead: Plans the launch and runs the calendar.",
    ]
    assert len(listed.splitlines()[2]) <= len("- Writer: ") + 120


def test_a_new_agent_is_held_against_the_close_agents_alone() -> None:
    """Item 2242: create_agent asks for agents_considered only when an agent of the team is close to the new one, by a
    word of its name (item 950's Growth Strategist beside a Growth Lead) or a third of the role's words; a new job is
    made at once (the owner's three job bots, refused twice with every agent listed)."""
    assert close_agents("Growth Strategist", "Sets the growth plan", _TEAM) == [_TEAM[1]]
    assert close_agents("Fact Finder", "Answers research questions from the web with sources and dates", _TEAM) == [
        _TEAM[0]
    ]
    for name, role in (
        ("Job Scout FI", "Finds Finnish software jobs that fit Senol and reads what the market asks"),
        ("CV Tailor", "Writes a tailored CV and cover letter per posting from the master profile"),
        ("Application Submitter", "Submits ready applications through the employers' forms"),
    ):
        assert close_agents(name, role, _TEAM) == [], name


def test_a_part_goes_to_a_helper_at_once_unless_an_agents_words_come_near_it() -> None:
    """Item 2271: delegate asks for agents_considered only when the goal says a word of an agent's name or a third of
    its role's words; before, any agent in the store refused every delegate call once (4 of 4 on the owner's Dot, none
    of them near an agent)."""
    assert fitting_agents("Research the pricing of three competitors and report it.", _TEAM) == [_TEAM[0]]
    assert fitting_agents("Plan the calendar of the launch week, day by day.", _TEAM) == [_TEAM[1]]
    for goal in (
        "Read src/app.py and list every function that writes a file.",
        "Run the unit tests of the parser and report the failures.",
    ):
        assert fitting_agents(goal, _TEAM) == [], goal
    assert fitting_agents("Research it.", []) == []
