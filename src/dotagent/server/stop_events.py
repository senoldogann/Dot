"""Which client of the API asked a run to stop (item 2619), for its ``stopped_from`` event."""

from starlette.requests import Request

from dotagent.agent.stop_record import StopChannel
from dotagent.server.guard import from_a_phone


def stop_channel(request: Request) -> StopChannel:
    """``phone`` when the guard authenticated a paired phone; ``api`` for every other client.

    Request headers cannot distinguish the browser from another client using the installation token.
    """
    if from_a_phone(request.scope):
        return "phone"
    return "api"
