import pytest
from unittest.mock import AsyncMock, patch
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.dm_job import DMJob
from app.models.rule import Rule
from app.workers.dm_worker import process_queued_dm_jobs
from app.workers.reconciliation_worker import reconcile_accepted_jobs
from app.services.dm_service import dm_client


@pytest.mark.asyncio
async def test_500_response_retry(db_session: AsyncSession):
    rule = Rule(id="rule_500", keyword="PRICE", dm_message="Info")
    job = DMJob(
        id="job_500",
        rule_id="rule_500",
        user_id="usr_500",
        comment_id="cmt_500",
        message="Info",
        status="QUEUED",
        attempts=0,
    )
    db_session.add_all([rule, job])
    await db_session.commit()

    # Mock send_dm returning 500
    with patch.object(dm_client, "send_dm", new_callable=AsyncMock) as mock_send:
        mock_send.return_value = (500, {"error": "internal_error"}, {})
        
        await process_queued_dm_jobs()

        await db_session.refresh(job)
        assert job.status == "QUEUED"
        assert job.attempts == 1
        assert job.next_retry_at is not None
        assert "Internal Server Error" in job.last_error


@pytest.mark.asyncio
async def test_429_response_retry_after(db_session: AsyncSession):
    rule = Rule(id="rule_429", keyword="PRICE", dm_message="Info")
    job = DMJob(
        id="job_429",
        rule_id="rule_429",
        user_id="usr_429",
        comment_id="cmt_429",
        message="Info",
        status="QUEUED",
        attempts=0,
    )
    db_session.add_all([rule, job])
    await db_session.commit()

    with patch.object(dm_client, "send_dm", new_callable=AsyncMock) as mock_send:
        mock_send.return_value = (429, {"error": "rate_limited"}, {"Retry-After": "10"})

        await process_queued_dm_jobs()

        await db_session.refresh(job)
        assert job.status == "QUEUED"
        assert job.attempts == 1
        assert job.next_retry_at is not None
        assert "429 Rate Limited" in job.last_error


@pytest.mark.asyncio
async def test_400_response_does_not_retry(db_session: AsyncSession):
    rule = Rule(id="rule_400", keyword="PRICE", dm_message="Info")
    job = DMJob(
        id="job_400",
        rule_id="rule_400",
        user_id="usr_400",
        comment_id="cmt_400",
        message="Info",
        status="QUEUED",
        attempts=0,
    )
    db_session.add_all([rule, job])
    await db_session.commit()

    with patch.object(dm_client, "send_dm", new_callable=AsyncMock) as mock_send:
        mock_send.return_value = (400, {"error": "invalid_request", "detail": "User blocked bot"}, {})

        await process_queued_dm_jobs()

        await db_session.refresh(job)
        assert job.status == "FAILED"
        assert job.attempts == 1
        assert "400 Invalid Request" in job.last_error


@pytest.mark.asyncio
async def test_202_is_not_treated_as_delivered(db_session: AsyncSession):
    rule = Rule(id="rule_202", keyword="PRICE", dm_message="Info")
    job = DMJob(
        id="job_202",
        rule_id="rule_202",
        user_id="usr_202",
        comment_id="cmt_202",
        message="Info",
        status="QUEUED",
        attempts=0,
    )
    db_session.add_all([rule, job])
    await db_session.commit()

    with patch.object(dm_client, "send_dm", new_callable=AsyncMock) as mock_send:
        mock_send.return_value = (202, {"dm_id": "dm_202_test", "status": "queued"}, {})

        await process_queued_dm_jobs()

        await db_session.refresh(job)
        assert job.status == "ACCEPTED"  # ACCEPTED, NOT SENT!
        assert job.dm_id == "dm_202_test"


@pytest.mark.asyncio
async def test_reconciliation_to_delivered(db_session: AsyncSession):
    rule = Rule(id="rule_rec_del", keyword="PRICE", dm_message="Info")
    job = DMJob(
        id="job_rec_del",
        rule_id="rule_rec_del",
        user_id="usr_rec_del",
        comment_id="cmt_rec_del",
        message="Info",
        status="ACCEPTED",
        dm_id="dm_7c1f0a",
        attempts=0,
    )
    db_session.add_all([rule, job])
    await db_session.commit()

    with patch.object(dm_client, "get_dm_status", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = (
            200,
            {
                "dm_id": "dm_7c1f0a",
                "status": "delivered",
                "recipient_user_id": "usr_rec_del",
                "updated_at": "2026-08-10T09:14:31.002Z",
            },
        )

        reconciled = await reconcile_accepted_jobs()
        assert reconciled == 1

        await db_session.refresh(job)
        assert job.status == "SENT"


@pytest.mark.asyncio
async def test_reconciliation_to_failed(db_session: AsyncSession):
    rule = Rule(id="rule_rec_fail", keyword="PRICE", dm_message="Info")
    job = DMJob(
        id="job_rec_fail",
        rule_id="rule_rec_fail",
        user_id="usr_rec_fail",
        comment_id="cmt_rec_fail",
        message="Info",
        status="ACCEPTED",
        dm_id="dm_failed_123",
        attempts=0,
    )
    db_session.add_all([rule, job])
    await db_session.commit()

    with patch.object(dm_client, "get_dm_status", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = (
            200,
            {
                "dm_id": "dm_failed_123",
                "status": "failed",
                "recipient_user_id": "usr_rec_fail",
            },
        )

        reconciled = await reconcile_accepted_jobs()
        assert reconciled == 1

        await db_session.refresh(job)
        # Should be re-queued for retry
        assert job.status == "QUEUED"
        assert job.dm_id is None
        assert job.attempts == 1
