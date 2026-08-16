import asyncio
import logging
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import app.database
from app.models.dm_job import DMJob
from app.services.dm_service import dm_client
from app.services.rate_limiter import rate_limiter
from app.services.retry_service import calculate_next_retry, is_max_attempts_reached
from app.config import settings

logger = logging.getLogger(__name__)


async def process_single_dm_job(session: AsyncSession, job: DMJob) -> None:
    now = datetime.now(timezone.utc)

    # 1. Acquire rate-limiting slot (persisted in DB + respecting 10 req/60s limit)
    await rate_limiter.acquire_slot(session)

    # 2. Call PseudoGram DM send endpoint
    idempotency_key = f"dm_job_{job.id}"
    status_code, body, headers = await dm_client.send_dm(
        recipient_user_id=job.user_id,
        message=job.message,
        comment_id=job.comment_id,
        idempotency_key=idempotency_key,
    )

    logger.info(f"DM send for job {job.id} returned HTTP {status_code}: {body}")

    if status_code == 202:
        # HTTP 202: Accepted (NOT delivered)
        dm_id = body.get("dm_id")
        job.status = "ACCEPTED"
        job.dm_id = dm_id
        job.updated_at = now
        job.last_error = None
        logger.info(f"Job {job.id} ACCEPTED with dm_id={dm_id}")

    elif status_code == 429:
        # Rate Limited
        retry_after_str = headers.get("retry-after") or headers.get("Retry-After")
        retry_after_sec = 5.0
        if retry_after_str:
            try:
                retry_after_sec = max(1.0, float(retry_after_str.strip()))
            except ValueError:
                retry_after_sec = 5.0

        rate_limiter.set_retry_after(retry_after_sec)
        job.attempts += 1
        job.next_retry_at = calculate_next_retry(job.attempts, retry_after_sec)
        job.status = "QUEUED"
        job.last_error = f"429 Rate Limited. Retry-After: {retry_after_sec}s"
        job.updated_at = now
        logger.warning(f"Job {job.id} rate limited (429). Next retry at {job.next_retry_at.isoformat()}")

    elif status_code == 500 or status_code >= 500:
        # Temporary Server Error -> Retry with backoff
        job.attempts += 1
        job.updated_at = now
        if is_max_attempts_reached(job.attempts):
            job.status = "FAILED"
            job.last_error = f"HTTP {status_code} Internal Server Error (Max attempts {job.attempts} reached)"
            logger.error(f"Job {job.id} FAILED permanently after {job.attempts} attempts")
        else:
            job.next_retry_at = calculate_next_retry(job.attempts)
            job.status = "QUEUED"
            job.last_error = f"HTTP {status_code} Internal Server Error"
            logger.warning(f"Job {job.id} 500 error. Attempt {job.attempts}. Next retry at {job.next_retry_at.isoformat()}")

    elif status_code == 400:
        # Client Error / Malformed Request -> Do NOT retry
        job.attempts += 1
        job.status = "FAILED"
        job.last_error = f"400 Invalid Request: {body.get('detail') or body}"
        job.updated_at = now
        logger.error(f"Job {job.id} FAILED with HTTP 400 (no retry)")

    else:
        # Unexpected status / network fallback
        job.attempts += 1
        job.updated_at = now
        if is_max_attempts_reached(job.attempts):
            job.status = "FAILED"
            job.last_error = f"Unexpected status {status_code} (Max attempts reached)"
        else:
            job.next_retry_at = calculate_next_retry(job.attempts)
            job.status = "QUEUED"
            job.last_error = f"Unexpected status {status_code}"


async def process_queued_dm_jobs() -> int:
    now = datetime.now(timezone.utc)
    async with app.database.AsyncSessionLocal() as session:
        # Select IDs of QUEUED jobs where next_retry_at is NULL or <= NOW
        stmt = (
            select(DMJob.id)
            .where(
                DMJob.status == "QUEUED",
                (DMJob.next_retry_at == None) | (DMJob.next_retry_at <= now),  # noqa: E711
            )
            .order_by(DMJob.created_at.asc())
            .limit(10)
        )

        result = await session.execute(stmt)
        job_ids = result.scalars().all()

    if not job_ids:
        return 0

    for job_id in job_ids:
        async with app.database.AsyncSessionLocal() as job_session:
            try:
                job = await job_session.get(DMJob, job_id)
                if job and job.status == "QUEUED":
                    await process_single_dm_job(job_session, job)
                    await job_session.commit()
            except Exception as exc:
                await job_session.rollback()
                logger.error(f"Error processing DM job {job_id}: {exc}", exc_info=True)

    return len(job_ids)


async def dm_worker_loop(stop_event: asyncio.Event | None = None) -> None:
    logger.info("DM worker background loop started.")
    while stop_event is None or not stop_event.is_set():
        try:
            processed_count = await process_queued_dm_jobs()
            if processed_count == 0:
                await asyncio.sleep(settings.WORKER_POLL_INTERVAL_SECONDS)
        except asyncio.CancelledError:
            logger.info("DM worker loop cancelled.")
            break
        except Exception as exc:
            logger.error(f"Unexpected error in dm_worker_loop: {exc}", exc_info=True)
            await asyncio.sleep(1.0)
