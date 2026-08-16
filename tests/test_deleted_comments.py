import json
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.rule import Rule
from app.models.dm_job import DMJob
from app.workers.event_processor import process_pending_events
from tests.conftest import create_webhook_payload, make_signature


@pytest.mark.asyncio
async def test_comment_deletion_before_send(client: AsyncClient, db_session: AsyncSession):
    rule = Rule(id="rule_del_test", keyword="PRICE", dm_message="Details")
    job = DMJob(
        id="job_del_target",
        rule_id="rule_del_test",
        user_id="usr_del_user",
        comment_id="cmt_to_be_deleted",
        message="Details",
        status="QUEUED",
        attempts=0,
    )
    db_session.add_all([rule, job])
    await db_session.commit()

    # Send comment.deleted webhook
    delete_payload = {
        "event_id": "evt_del_999",
        "event_type": "comment.deleted",
        "sent_at": "2026-08-10T09:15:00.000Z",
        "data": {
            "comment_id": "cmt_to_be_deleted",
        },
    }
    raw_bytes = json.dumps(delete_payload).encode("utf-8")
    sig = make_signature(raw_bytes)

    resp = await client.post("/webhook", content=raw_bytes, headers={"X-PseudoGram-Signature": sig})
    assert resp.status_code == 200

    # Process events
    processed = await process_pending_events()
    assert processed == 1

    # Verify DMJob status changed to CANCELLED
    await db_session.refresh(job)
    assert job.status == "CANCELLED"
    assert "Comment deleted before sending" in job.last_error
