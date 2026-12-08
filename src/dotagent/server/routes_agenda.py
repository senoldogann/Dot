"""``GET /api/standing-orders/agenda`` (item 2859): the next runs of every enabled schedule over the coming week,
read-only (:mod:`dotagent.proactive.agenda`). It starts, moves and switches nothing."""

import time
from zoneinfo import ZoneInfo

from fastapi import APIRouter

from dotagent.proactive.agenda import Agenda, agenda
from dotagent.scheduler.plans import schedule_zone
from dotagent.server.context import ServerContext
from dotagent.store.db import Store
from dotagent.store.models import ScheduleRecord


def agenda_router(ctx: ServerContext) -> APIRouter:
    router: APIRouter = APIRouter(prefix="/api")
    store: Store = ctx.runtime.store

    @router.get("/standing-orders/agenda")
    async def get_agenda() -> Agenda:
        """Every enabled schedule's runs in the next seven days, grouped by day in the Mac's zone, each as scheduled
        with its bot and time, what may stop it starting (watched sources, the owner's check, the Mac asleep) and the
        other schedules whose runs fall within a few minutes of it. A schedule that is off or runs as a paused bot is
        left out. Times come from the same computation that fires them."""
        zone: ZoneInfo = ctx.runtime.schedule_zone
        schedules: list[ScheduleRecord] = [record for record in await store.list_schedules() if record.enabled]
        zones: dict[str, ZoneInfo] = {record.id: await schedule_zone(record.options, zone) for record in schedules}
        return agenda(
            schedules,
            await store.list_agents(),
            zones,
            zone,
            time.time(),
            ctx.runtime.config.daemon.keep_awake,
            ctx.runtime.config.scheduler.catch_up_s,
        )

    return router
