from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.models.dm_job import DMJob, DuplicateDMEvent
from app.schemas.stats import StatsResponse

router = APIRouter(tags=["Stats"])


@router.get("/stats", response_model=StatsResponse)
async def get_stats(db: AsyncSession = Depends(get_db)):
    # 1. Query sent count
    stmt_sent = select(func.count(DMJob.id)).where(DMJob.status == "SENT")
    sent_count = (await db.execute(stmt_sent)).scalar() or 0

    # 2. Query failed count
    stmt_failed = select(func.count(DMJob.id)).where(DMJob.status == "FAILED")
    failed_count = (await db.execute(stmt_failed)).scalar() or 0

    # 3. Query queued count (QUEUED + ACCEPTED)
    stmt_queued = select(func.count(DMJob.id)).where(DMJob.status.in_(["QUEUED", "ACCEPTED"]))
    queued_count = (await db.execute(stmt_queued)).scalar() or 0

    # 4. Query duplicates blocked count
    stmt_dups = select(func.count(DuplicateDMEvent.id))
    duplicates_blocked_count = (await db.execute(stmt_dups)).scalar() or 0

    return StatsResponse(
        sent=sent_count,
        failed=failed_count,
        queued=queued_count,
        duplicates_blocked=duplicates_blocked_count,
    )
