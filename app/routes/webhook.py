import json
import logging
from datetime import datetime, timezone
from fastapi import APIRouter, Request, Depends, HTTPException, status, Header
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.models.event import Event
from app.services.signature import verify_signature

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Webhook"])


@router.post("/webhook", status_code=status.HTTP_200_OK)
async def handle_webhook(
    request: Request,
    x_pseudogram_signature: str | None = Header(None, alias="X-PseudoGram-Signature"),
    db: AsyncSession = Depends(get_db),
):
    # 1. Read RAW body for signature verification before parsing JSON
    raw_body = await request.body()

    # 2. Verify signature
    if not verify_signature(raw_body, x_pseudogram_signature):
        logger.warning("Webhook signature verification failed")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid signature",
        )

    # 3. Parse JSON payload
    try:
        data = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        logger.error(f"Malformed JSON payload in webhook: {exc}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload",
        )

    event_id = data.get("event_id")
    event_type = data.get("event_type")
    sent_at_str = data.get("sent_at")
    event_data = data.get("data", {})

    if not event_id or not event_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing required fields: event_id, event_type",
        )

    # Extract nested comment / user details safely
    comment_id = event_data.get("comment_id")
    post_id = event_data.get("post_id")
    text = event_data.get("text")
    from_user = event_data.get("from", {})
    user_id = from_user.get("user_id") if isinstance(from_user, dict) else None
    username = from_user.get("username") if isinstance(from_user, dict) else None

    sent_at = None
    if sent_at_str:
        try:
            sent_at = datetime.fromisoformat(sent_at_str.replace("Z", "+00:00"))
        except Exception:
            pass

    now = datetime.now(timezone.utc)

    # 4. Idempotently insert event into database
    try:
        async with db.begin_nested():
            event = Event(
                event_id=event_id,
                event_type=event_type,
                comment_id=comment_id,
                post_id=post_id,
                user_id=user_id,
                username=username,
                text=text,
                sent_at=sent_at,
                received_at=now,
                processing_status="RECEIVED",
            )
            db.add(event)
            await db.flush()
        await db.commit()
        logger.info(f"Webhook event {event_id} ({event_type}) persisted successfully.")
    except IntegrityError:
        # Duplicate event_id received! Idempotently ignore and return 200 OK.
        logger.info(f"Duplicate webhook event {event_id} received. Returning 200 OK without re-processing.")
        await db.rollback()

    # 5. Return HTTP 200 OK immediately
    return {"status": "ok", "event_id": event_id}
