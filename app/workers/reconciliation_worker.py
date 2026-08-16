import asyncio
import logging
from datetime import datetime, timezone
from sqlalchemy import select
import app.database
from app.models.dm_job import DMJob
from app.services.dm_service import dm_client
from app.services.retry_service import calculate_next_retry, is_max_attempts_reached
from app.config import settings

logger = logging.getLogger(__name__)


async def reconcile_accepted_jobs() -> int:
    now = datetime.now(timezone.utc)
    async with app.database.AsyncSessionLocal() as session:
        stmt = (
            select(DMJob.id)
            .where(DMJob.status == "ACCEPTED", DMJob.dm_id.isnot(None))
            .order_by(DMJob.updated_at.asc())
            .limit(20)
        )
        result = await session.execute(stmt)
        job_ids = result.scalars().all()

    if not job_ids:
        return 0

    for job_id in job_ids:
        async with app.database.AsyncSessionLocal() as job_session:
            try:
                job = await job_session.get(DMJob, job_id)
                if job and job.status == "ACCEPTED" and job.dm_id:
                    status_code, body = await dm_client.get_dm_status(job.dm_id)
                    if status_code == 200:
                        dm_status = body.get("status")
                        if dm_status == "delivered":
                            job.status = "SENT"
                            job.updated_at = now
                            job.last_error = None
                            logger.info(f"Job {job.id} (dm_id={job.dm_id}) reconciled to SENT/delivered.")
                        elif dm_status == "failed":
                            job.attempts += 1
                            job.updated_at = now
                            if is_max_attempts_reached(job.attempts):
                                job.status = "FAILED"
                                job.last_error = "Reconciliation reported failed (Max attempts reached)"
                                logger.error(f"Job {job.id} reconciled to FAILED permanently.")
                            else:
                                job.status = "QUEUED"
                                job.dm_id = None
                                job.next_retry_at = calculate_next_retry(job.attempts)
                                job.last_error = "Reconciliation reported failed, re-queued for retry"
                                logger.warning(f"Job {job.id} reconciled to failed. Re-queued for retry at {job.next_retry_at.isoformat()}")
                        elif dm_status == "queued":
                            logger.debug(f"Job {job.id} (dm_id={job.dm_id}) still queued on PseudoGram API.")
                    else:
                        logger.warning(f"Reconciliation check for dm_id={job.dm_id} returned HTTP {status_code}")

                    await job_session.commit()
            except Exception as exc:
                await job_session.rollback()
                logger.error(f"Error reconciling job {job_id}: {exc}", exc_info=True)

    return len(job_ids)


async def reconciliation_worker_loop(stop_event: asyncio.Event | None = None) -> None:
    logger.info("Reconciliation background worker started.")
    while stop_event is None or not stop_event.is_set():
        try:
            reconciled_count = await reconcile_accepted_jobs()
            if reconciled_count == 0:
                await asyncio.sleep(settings.RECONCILIATION_INTERVAL_SECONDS)
        except asyncio.CancelledError:
            logger.info("Reconciliation worker loop cancelled.")
            break
        except Exception as exc:
            logger.error(f"Unexpected error in reconciliation_worker_loop: {exc}", exc_info=True)
            await asyncio.sleep(2.0)
