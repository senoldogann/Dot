"""Which client of the API asked a run to stop (item 2619), for its ``stopped_from`` event."""

from starlette.requests import Request

from dotagent.agent.stop_record import StopChannel
from dotagent.server.guard import from_a_phone


def stop_channel(request: Request) -> StopChannel:
    """``phone`` for a request with the paired phone's key, ``web`` for one a browser sent (the web UI or Dot.app: a
    browser adds ``Origin`` or ``Sec-Fetch-Site``, which a page's script cannot set), ``api`` for any other."""
    if from_a_phone(request.scope):
        return "phone"
    if request.headers.get("origin") is not None or request.headers.get("sec-fetch-site") is not None:
        return "web"
    return "api"
