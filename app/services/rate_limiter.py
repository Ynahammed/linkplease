import asyncio
import logging
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.dm_job import ApiSendLog

logger = logging.getLogger(__name__)


class RateLimiter:
    """
    Sliding window rate limiter enforcing max 10 requests per 60 seconds.
    Tracks timestamps in PostgreSQL api_send_logs table to work reliably
    across worker restarts and concurrent tasks. Also supports dynamic
    Retry-After backoff delays.
    """
    def __init__(self, max_requests: int = 10, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._retry_until: datetime | None = None
        self._lock = asyncio.Lock()

    def set_retry_after(self, retry_after_seconds: float):
        now = datetime.now(timezone.utc)
        target = now + timedelta(seconds=max(retry_after_seconds, 1.0))
        if self._retry_until is None or target > self._retry_until:
            self._retry_until = target
            logger.warning(f"RateLimiter set Retry-After backoff until {self._retry_until.isoformat()}")

    async def acquire_slot(self, session: AsyncSession) -> None:
        async with self._lock:
            while True:
                now = datetime.now(timezone.utc)

                # 1. Check dynamic Retry-After backoff
                if self._retry_until and now < self._retry_until:
                    sleep_sec = (self._retry_until - now).total_seconds()
                    if sleep_sec > 0:
                        logger.info(f"RateLimiter waiting for Retry-After delay: {sleep_sec:.2f}s")
                        await asyncio.sleep(min(sleep_sec, 60.0))
                        continue

                # 2. Query count in rolling window
                window_start = now - timedelta(seconds=self.window_seconds)
                stmt = select(func.count(ApiSendLog.id)).where(ApiSendLog.sent_at >= window_start)
                result = await session.execute(stmt)
                current_count = result.scalar() or 0

                if current_count < self.max_requests:
                    # Slot available: log send attempt
                    log_entry = ApiSendLog(sent_at=now)
                    session.add(log_entry)

                    # Prune old logs (> 120s) to keep table size minimal
                    cleanup_cutoff = now - timedelta(seconds=120)
                    del_stmt = delete(ApiSendLog).where(ApiSendLog.sent_at < cleanup_cutoff)
                    await session.execute(del_stmt)

                    await session.commit()
                    return
                else:
                    # Limit reached: find oldest log in window to calculate required wait time
                    oldest_stmt = (
                        select(ApiSendLog.sent_at)
                        .where(ApiSendLog.sent_at >= window_start)
                        .order_by(ApiSendLog.sent_at.asc())
                        .limit(1)
                    )
                    oldest_res = await session.execute(oldest_stmt)
                    oldest_sent_at = oldest_res.scalar()

                    if oldest_sent_at:
                        if oldest_sent_at.tzinfo is None:
                            oldest_sent_at = oldest_sent_at.replace(tzinfo=timezone.utc)
                        wait_seconds = (oldest_sent_at + timedelta(seconds=self.window_seconds) - now).total_seconds() + 0.1
                    else:
                        wait_seconds = 1.0

                    wait_seconds = max(wait_seconds, 0.1)
                    logger.info(f"RateLimiter slot full ({current_count}/{self.max_requests}). Waiting {wait_seconds:.2f}s")
                    await asyncio.sleep(min(wait_seconds, 60.0))


rate_limiter = RateLimiter(max_requests=10, window_seconds=60)
