"""Retention of the internal snapshots a resumed run reads."""

from dotagent.agent.loop_state import LOOP_STATE_EVENT
from dotagent.core.errors import StoreError
from dotagent.core.logs import get_logger
from dotagent.store.db import Store

log = get_logger(__name__)

STORE_MAINTENANCE_INTERVAL_S: int = 3600


async def prune_loop_states(store: Store) -> None:
    """Remove superseded loop snapshots and record the number of rows removed."""
    try:
        deleted: int = await store.forget_superseded_events(LOOP_STATE_EVENT)
    except StoreError as error:
        log.warning("loop_snapshot_retention_failed", error=error.message, context=error.context)
        return
    log.info("loop_snapshot_retention", deleted=deleted)
