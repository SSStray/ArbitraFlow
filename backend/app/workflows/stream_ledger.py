import asyncio
import logging
import time
from contextlib import suppress
from datetime import UTC

from sqlalchemy import select

from app.db.models import StreamEvent
from app.schemas.domain import AudienceScope as A
from app.schemas.events import EventType, LedgerEvent


def emit(db, case, event: EventType, payload, scope=A.ADMIN_AUDIT):
    row = StreamEvent(
        case_id=case.id,
        type=EventType(event),
        payload=payload,
        audience_scope=scope,
    )
    db.add(row)
    db.info.setdefault("notifications", []).append(row)


def replay(sessions, case_id, scope, after=0):
    query = select(StreamEvent).where(
        StreamEvent.case_id == case_id, StreamEvent.id > after
    )
    if scope != A.ADMIN_AUDIT:
        query = query.where(StreamEvent.audience_scope.in_({scope, A.SHARED_FROZEN}))
    with sessions() as db:
        return [
            LedgerEvent(
                id=e.id,
                type=e.type,
                audience_scope=e.audience_scope,
                payload=e.payload,
                timestamp=e.created_at.replace(tzinfo=UTC).isoformat(),
            )
            for e in db.scalars(query.order_by(StreamEvent.id).limit(200))
        ]


async def stream(sessions, case_id, scope, after, follow, bus=None):
    subscription = None
    log = logging.getLogger(__name__)
    heartbeat = time.monotonic() + 12
    try:
        if follow and bus:
            try:
                subscription = await asyncio.to_thread(bus.subscribe, case_id)
            except Exception as exc:  # noqa: BLE001 - SQL replay survives all notifier failures
                log.warning(
                    "Redis subscription unavailable (%s), polling SQL",
                    type(exc).__name__,
                )
        while True:
            events = await asyncio.to_thread(replay, sessions, case_id, scope, after)
            for item in events:
                yield item.sse()
                after = item.id
            if len(events) == 200:
                continue
            if not follow:
                return
            if time.monotonic() >= heartbeat:
                yield ": heartbeat\n\n"
                heartbeat = time.monotonic() + 12
            if subscription is None:
                await asyncio.sleep(0.3)
                continue
            try:
                # A timeout also triggers replay to recover lost notifications.
                await asyncio.to_thread(subscription.get_message, timeout=1.5)
            except Exception as exc:  # noqa: BLE001 - SQL replay survives all notifier failures
                log.warning("Redis disconnected (%s), polling SQL", type(exc).__name__)
                with suppress(Exception):
                    await asyncio.to_thread(subscription.close)
                subscription = None
    finally:
        if subscription is not None:
            with suppress(Exception):
                await asyncio.to_thread(subscription.close)
