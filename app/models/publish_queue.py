"""Publish Queue model.

Tracks content items queued for publishing to social platforms.
Provides the Publishing Agent with a persistent job queue.

Status lifecycle:
    pending → scheduled → published | failed
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Index, String, Text, func
from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin


class PublishJob(UUIDPrimaryKeyMixin, Base):
    """A content item queued for publishing."""

    __tablename__ = "publish_queue"

    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("opportunity_scores.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    platform: Mapped[str] = mapped_column(String(50), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False, default="short_video")
    hook_style: Mapped[str | None] = mapped_column(String(100), nullable=True)
    hook_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    narrative_archetype: Mapped[str | None] = mapped_column(String(100), nullable=True)

    status: Mapped[str] = mapped_column(
        String(50), nullable=False, default="pending", index=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    scheduled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    __table_args__ = (
        Index("ix_publish_queue_platform_status", "platform", "status"),
    )
