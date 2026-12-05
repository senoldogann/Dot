"""Where a bot came from (item 2619): the address of a catalogue template or an import, else the way it was made."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from dotagent.agent.template_catalogue import catalogue
from dotagent.agent.templates import TEMPLATES
from dotagent.server.routes_agents import _template_request
from dotagent.server.views import AgentRequest
from dotagent.store.db import Store
from dotagent.store.models import AgentRecord


def _request(source: str) -> AgentRequest:
    return AgentRequest(name="Bot", role="", instructions="", model="", effort=None, approvals=None, source=source)


def test_one_of_dots_own_templates_keeps_its_id_and_one_of_the_catalogue_its_address() -> None:
    own = TEMPLATES[0]
    assert _template_request(own).source == f"template:{own.id}"
    catalogued = catalogue()[0]
    assert _template_request(catalogued).source == catalogued.source.url


@pytest.mark.parametrize(
    "source",
    ["", "https://raw.githubusercontent.com/a/b/main/BOT.md", "template:sales-outbound", "import:text", "import:file"],
)
def test_a_request_may_give_an_address_or_a_kind_of_making(source: str) -> None:
    assert _request(source).source == source


@pytest.mark.parametrize("source", ["owner", "run", "import:link", "template:", "template:../x", "file:///etc/hosts"])
def test_a_request_may_not_claim_the_owner_a_run_or_an_unknown_kind(source: str) -> None:
    """The owner's and a run's are the store's to give: a client that could send them would blur the counts."""
    with pytest.raises(ValidationError):
        _request(source)


async def test_an_agent_that_comes_with_no_source_keeps_whether_the_owner_or_a_run_made_it(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "images")
    try:
        owner: AgentRecord = await store.create_agent("Owner", "", "", "", None, None, (), None, None, "", "")
        made: AgentRecord = await store.create_agent("Made", "", "", "", None, None, (), "run_1", None, "", "")
        kept: AgentRecord = await store.create_agent("Kept", "", "", "", None, None, (), None, None, "", "import:text")
        assert (owner.source, made.source, kept.source) == ("owner", "run", "import:text")
        listed: list[AgentRecord] = await store.list_agents()
        assert sorted((agent.name, agent.source) for agent in listed) == [
            ("Kept", "import:text"),
            ("Made", "run"),
            ("Owner", "owner"),
        ]
    finally:
        await store.close()
