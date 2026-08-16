import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import String, Text, DateTime, Integer, UniqueConstraint, BigInteger, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class DMJob(Base):
    __tablename__ = "dm_jobs"
    __table_args__ = (
        UniqueConstraint("rule_id", "user_id", name="uq_dm_jobs_rule_user"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: f"job_{uuid.uuid4().hex[:12]}"
    )
    rule_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    comment_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(50), default="QUEUED", nullable=False, index=True
    )  # QUEUED, ACCEPTED, SENT, FAILED, CANCELLED
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    dm_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class DuplicateDMEvent(Base):
    __tablename__ = "duplicate_events"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: f"dup_{uuid.uuid4().hex[:12]}"
    )
    rule_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    comment_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    event_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class ApiSendLog(Base):
    __tablename__ = "api_send_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )
