import asyncio
import logging
from datetime import datetime, timezone
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
import app.database
from app.models.event import Event
from app.models.dm_job import DMJob, DuplicateDMEvent
from app.services.rule_engine import find_matching_rules
from app.config import settings

logger = logging.getLogger(__name__)


async def process_single_event(session: AsyncSession, event: Event) -> None:
    now = datetime.now(timezone.utc)
    if event.event_type == "comment.created":
        comment_id = event.comment_id
        user_id = event.user_id
        text = event.text or ""

        if comment_id and user_id and text:
            matching_rules = await find_matching_rules(session, text)
            for rule in matching_rules:
                try:
                    async with session.begin_nested():
                        job = DMJob(
                            rule_id=rule.id,
                            user_id=user_id,
                            comment_id=comment_id,
                            message=rule.dm_message,
                            status="QUEUED",
                            attempts=0,
                        )
                        session.add(job)
                        await session.flush()
                        logger.info(f"Queued DMJob for user {user_id}, rule {rule.id}, comment {comment_id}")
                except IntegrityError:
                    # Duplicate rule_id + user_id detected!
                    logger.info(f"Duplicate DM attempt blocked for user {user_id}, rule {rule.id}")
                    dup = DuplicateDMEvent(
                        rule_id=rule.id,
                        user_id=user_id,
                        comment_id=comment_id,
                        event_id=event.event_id,
                    )
                    session.add(dup)
        event.processing_status = "PROCESSED"
        event.processed_at = now

    elif event.event_type == "comment.deleted":
        comment_id = event.comment_id
        if comment_id:
            # Cancel any DM jobs for this comment that are still QUEUED
            stmt = (
                update(DMJob)
                .where(DMJob.comment_id == comment_id, DMJob.status == "QUEUED")
                .values(status="CANCELLED", last_error="Comment deleted before sending", updated_at=now)
            )
            await session.execute(stmt)
            logger.info(f"Cancelled pending DM jobs for deleted comment {comment_id}")
        event.processing_status = "PROCESSED"
        event.processed_at = now

    else:
        event.processing_status = "IGNORED"
        event.processed_at = now


async def process_pending_events() -> int:
    async with app.database.AsyncSessionLocal() as session:
        stmt = (
            select(Event.event_id)
            .where(Event.processing_status == "RECEIVED")
            .order_by(Event.received_at.asc())
            .limit(50)
        )
        result = await session.execute(stmt)
        event_ids = result.scalars().all()

    if not event_ids:
        return 0

    for event_id in event_ids:
        async with app.database.AsyncSessionLocal() as event_session:
            try:
                event = await event_session.get(Event, event_id)
                if event and event.processing_status == "RECEIVED":
                    await process_single_event(event_session, event)
                    await event_session.commit()
            except Exception as exc:
                await event_session.rollback()
                logger.error(f"Error processing event {event_id}: {exc}", exc_info=True)

    return len(event_ids)


async def event_processor_worker_loop(stop_event: asyncio.Event | None = None) -> None:
    logger.info("Event processor background worker started.")
    while stop_event is None or not stop_event.is_set():
        try:
            processed_count = await process_pending_events()
            if processed_count == 0:
                await asyncio.sleep(settings.WORKER_POLL_INTERVAL_SECONDS)
        except asyncio.CancelledError:
            logger.info("Event processor worker loop cancelled.")
            break
        except Exception as exc:
            logger.error(f"Unexpected error in event_processor_worker_loop: {exc}", exc_info=True)
            await asyncio.sleep(1.0)
