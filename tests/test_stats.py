import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.rule import Rule
from app.models.dm_job import DMJob, DuplicateDMEvent


@pytest.mark.asyncio
async def test_stats_accuracy(client: AsyncClient, db_session: AsyncSession):
    rule = Rule(id="rule_stats", keyword="PRICE", dm_message="Info")
    db_session.add(rule)

    # 2 SENT jobs
    job_sent1 = DMJob(id="job_s1", rule_id="rule_stats", user_id="u1", comment_id="c1", message="m", status="SENT")
    job_sent2 = DMJob(id="job_s2", rule_id="rule_stats", user_id="u2", comment_id="c2", message="m", status="SENT")

    # 1 FAILED job
    job_failed = DMJob(id="job_f1", rule_id="rule_stats", user_id="u3", comment_id="c3", message="m", status="FAILED")

    # 3 QUEUED/ACCEPTED jobs
    job_q1 = DMJob(id="job_q1", rule_id="rule_stats", user_id="u4", comment_id="c4", message="m", status="QUEUED")
    job_q2 = DMJob(id="job_q2", rule_id="rule_stats", user_id="u5", comment_id="c5", message="m", status="QUEUED")
    job_acc = DMJob(id="job_a1", rule_id="rule_stats", user_id="u6", comment_id="c6", message="m", status="ACCEPTED")

    # 2 DUPLICATES BLOCKED
    dup1 = DuplicateDMEvent(id="d1", rule_id="rule_stats", user_id="u1", comment_id="c7", event_id="e1")
    dup2 = DuplicateDMEvent(id="d2", rule_id="rule_stats", user_id="u1", comment_id="c8", event_id="e2")

    db_session.add_all([job_sent1, job_sent2, job_failed, job_q1, job_q2, job_acc, dup1, dup2])
    await db_session.commit()

    resp = await client.get("/stats")
    assert resp.status_code == 200
    data = resp.json()

    assert data["sent"] == 2
    assert data["failed"] == 1
    assert data["queued"] == 3
    assert data["duplicates_blocked"] == 2
