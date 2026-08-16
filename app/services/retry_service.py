from datetime import datetime, timezone, timedelta
from app.config import settings


def calculate_next_retry(attempts: int, retry_after_seconds: float | None = None) -> datetime:
    now = datetime.now(timezone.utc)
    if retry_after_seconds is not None and retry_after_seconds > 0:
        delay = max(retry_after_seconds, 1.0)
    else:
        # Exponential backoff: 2^(attempts - 1) seconds (1, 2, 4, 8, 16...), capped at 60s
        delay = min(60.0, float(2 ** max(0, attempts - 1)))
    return now + timedelta(seconds=delay)


def is_max_attempts_reached(attempts: int) -> bool:
    return attempts >= settings.MAX_DM_ATTEMPTS
