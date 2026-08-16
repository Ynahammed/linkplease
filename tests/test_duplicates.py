import json
import pytest
from httpx import AsyncClient
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.rule import Rule
from app.models.dm_job import DMJob, DuplicateDMEvent
from app.workers.event_processor import process_pending_events
from tests.conftest import create_webhook_payload, make_signature


@pytest.mark.asyncio
async def test_same_user_commenting_multiple_times(client: AsyncClient, db_session: AsyncSession):
    # 1. Create a rule
    rule = Rule(id="rule_dup_test", keyword="PRICE", dm_message="Price details link")
    db_session.add(rule)
    await db_session.commit()

    # 2. User 'usr_repeat' comments 'PRICE' first time
    payload1 = create_webhook_payload(
        event_id="evt_cmt_1",
        comment_id="cmt_1",
        text="Can I get the PRICE?",
        user_id="usr_repeat",
    )
    bytes1 = json.dumps(payload1).encode("utf-8")
    resp1 = await client.post(
        "/webhook", content=bytes1, headers={"X-PseudoGram-Signature": make_signature(bytes1)}
    )
    assert resp1.status_code == 200

    # Process first event
    processed1 = await process_pending_events()
    assert processed1 == 1

    # Check 1 DMJob created
    stmt_jobs = select(func.count(DMJob.id)).where(DMJob.user_id == "usr_repeat")
    job_count1 = (await db_session.execute(stmt_jobs)).scalar()
    assert job_count1 == 1

    # 3. User 'usr_repeat' comments 'PRICE' second time (different comment & event ID)
    payload2 = create_webhook_payload(
        event_id="evt_cmt_2",
        comment_id="cmt_2",
        text="What is the PRICE again?",
        user_id="usr_repeat",
    )
    bytes2 = json.dumps(payload2).encode("utf-8")
    resp2 = await client.post(
        "/webhook", content=bytes2, headers={"X-PseudoGram-Signature": make_signature(bytes2)}
    )
    assert resp2.status_code == 200

    # Process second event
    processed2 = await process_pending_events()
    assert processed2 == 1

    # Check still only 1 DMJob exists for user 'usr_repeat'
    job_count2 = (await db_session.execute(stmt_jobs)).scalar()
    assert job_count2 == 1

    # Check 1 record added to duplicate_events
    stmt_dups = select(func.count(DuplicateDMEvent.id)).where(DuplicateDMEvent.user_id == "usr_repeat")
    dup_count = (await db_session.execute(stmt_dups)).scalar()
    assert dup_count == 1
