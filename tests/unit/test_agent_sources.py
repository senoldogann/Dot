"""The origin kept on a bot: its template or import, the owner, or a run."""

from pathlib import Path

from dotagent.agent.template_catalogue import catalogue
from dotagent.agent.templates import TEMPLATES
from dotagent.server.routes_agents import _import_source, _template_request
from dotagent.server.views import AgentRequest
from dotagent.store.db import Store


def test_ready_made_bots_keep_their_template_id() -> None:
    for template in (TEMPLATES[0], catalogue()[0]):
        assert _template_request(template).source == f"template:{template.id}"


def test_imports_keep_text_or_link_provenance() -> None:
    assert _import_source("") == "import:text"
    assert _import_source("https://example.test/bot.md") == "import:link"
    for source in ("import:text", "import:link", "import:file", "owner", "run", "template:catalogue-id"):
        assert (
            AgentRequest(
                name="Imported bot",
                role="",
                instructions="",
                model="",
                effort=None,
                approvals=None,
                source=source,
            ).source
            == source
        )


async def test_new_agents_keep_whether_the_owner_or_a_run_made_them(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "screenshots")
    try:
        owner = await store.create_agent("Owner", "", "", "", None, None, (), None, None)
        run = await store.create_agent("Run", "", "", "", None, None, (), "run_1", None)
        assert owner.source == "owner"
        assert run.source == "run"
    finally:
        await store.close()
