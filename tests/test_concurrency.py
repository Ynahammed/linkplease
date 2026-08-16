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
async def test_simultaneous_matching_events(client: AsyncClient, db_session: AsyncSession):
    rule = Rule(id="rule_conc", keyword="PRICE", dm_message="Info")
    db_session.add(rule)
    await db_session.commit()

    payload1 = create_webhook_payload(
        event_id="evt_conc_1",
        comment_id="cmt_conc_1",
        text="PRICE please",
        user_id="usr_simultaneous",
    )
    payload2 = create_webhook_payload(
        event_id="evt_conc_2",
        comment_id="cmt_conc_2",
        text="What is the PRICE?",
        user_id="usr_simultaneous",
    )

    bytes1 = json.dumps(payload1).encode("utf-8")
    bytes2 = json.dumps(payload2).encode("utf-8")

    # Send matching events for same user & rule
    resp1 = await client.post("/webhook", content=bytes1, headers={"X-PseudoGram-Signature": make_signature(bytes1)})
    resp2 = await client.post("/webhook", content=bytes2, headers={"X-PseudoGram-Signature": make_signature(bytes2)})

    assert resp1.status_code == 200
    assert resp2.status_code == 200

    # Process both events sequentially in event worker
    processed = await process_pending_events()
    assert processed == 2

    # Check exactly 1 DMJob created for usr_simultaneous
    stmt_job = select(func.count(DMJob.id)).where(DMJob.user_id == "usr_simultaneous")
    job_count = (await db_session.execute(stmt_job)).scalar()
    assert job_count == 1

    # Check 1 duplicate event logged
    stmt_dup = select(func.count(DuplicateDMEvent.id)).where(DuplicateDMEvent.user_id == "usr_simultaneous")
    dup_count = (await db_session.execute(stmt_dup)).scalar()
    assert dup_count == 1
