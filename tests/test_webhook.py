import json
import pytest
from httpx import AsyncClient
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.event import Event
from tests.conftest import create_webhook_payload, make_signature


@pytest.mark.asyncio
async def test_duplicate_event_id(client: AsyncClient, db_session: AsyncSession):
    payload = create_webhook_payload(event_id="evt_dup_001")
    body_bytes = json.dumps(payload).encode("utf-8")
    sig_header = make_signature(body_bytes)

    headers = {
        "Content-Type": "application/json",
        "X-PseudoGram-Signature": sig_header,
    }

    # First request
    resp1 = await client.post("/webhook", content=body_bytes, headers=headers)
    assert resp1.status_code == 200

    # Second duplicate request
    resp2 = await client.post("/webhook", content=body_bytes, headers=headers)
    assert resp2.status_code == 200

    # Verify database has exactly 1 row for evt_dup_001
    stmt = select(func.count(Event.event_id)).where(Event.event_id == "evt_dup_001")
    count = (await db_session.execute(stmt)).scalar()
    assert count == 1
