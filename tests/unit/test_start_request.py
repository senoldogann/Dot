"""A start of a run that asks for a campaign, which item 2309 removed, is refused, not half followed; older apps that
send ``standing`` as false are taken."""

import pytest
from pydantic import ValidationError

from dotagent.core.types import JsonObject
from dotagent.server.views import StartRunRequest


@pytest.mark.parametrize(
    "body",
    [
        {"goal": "Grow the list", "standing": True},
        {"goal": "Grow the list", "browser": "attach"},
    ],
)
def test_a_campaign_is_refused(body: JsonObject) -> None:
    with pytest.raises(ValidationError):
        StartRunRequest.model_validate(body)


def test_standing_as_false_and_an_agents_run_are_taken() -> None:
    assert StartRunRequest.model_validate({"goal": "Grow", "standing": False}).standing is False
    assert StartRunRequest.model_validate({"goal": "Answer", "agent_id": "agt_1"}).agent_id == "agt_1"
