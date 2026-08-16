import json
import pytest
from httpx import AsyncClient
from tests.conftest import create_webhook_payload, make_signature


@pytest.mark.asyncio
async def test_valid_webhook_signature(client: AsyncClient):
    payload = create_webhook_payload(event_id="evt_valid_sig")
    body_bytes = json.dumps(payload).encode("utf-8")
    sig_header = make_signature(body_bytes)

    response = await client.post(
        "/webhook",
        content=body_bytes,
        headers={
            "Content-Type": "application/json",
            "X-PseudoGram-Signature": sig_header,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["event_id"] == "evt_valid_sig"


@pytest.mark.asyncio
async def test_invalid_webhook_signature(client: AsyncClient):
    payload = create_webhook_payload(event_id="evt_bad_sig")
    body_bytes = json.dumps(payload).encode("utf-8")
    bad_sig_header = "sha256=invalid_signature_hex_code_12345"

    response = await client.post(
        "/webhook",
        content=body_bytes,
        headers={
            "Content-Type": "application/json",
            "X-PseudoGram-Signature": bad_sig_header,
        },
    )
    assert response.status_code == 401
    assert "Invalid signature" in response.json()["detail"]


@pytest.mark.asyncio
async def test_missing_webhook_signature(client: AsyncClient):
    payload = create_webhook_payload(event_id="evt_no_sig")
    body_bytes = json.dumps(payload).encode("utf-8")

    response = await client.post(
        "/webhook",
        content=body_bytes,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 401
