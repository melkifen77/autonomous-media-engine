"""Content Performance model.

Stores per-content performance metrics that feed back into opportunity
scoring, enabling the system to learn which product niches and content
archetypes convert best.

Fields
------
cluster_id          FK → product_clusters.id (indexed)
platform            "tiktok" | "reels" | "shorts"
hook_style          Which hook style was used (nullable — may be unknown)
narrative_archetype Niche archetype used in the content (nullable)
views               Total video views
likes               Total likes / reactions
comments            Total comment count
shares              Total shares / reposts
watch_time_seconds  Average watch time in seconds (nullable)
conversion_estimate Estimated conversion rate [0, 1] (nullable)
recorded_at         When this performance snapshot was recorded
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, Index, Integer, String, func
from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UUIDPrimaryKeyMixin


class ContentPerformance(UUIDPrimaryKeyMixin, Base):
    """Performance snapshot for a piece of published content."""

    __tablename__ = "content_performance"

    cluster_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("product_clusters.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    platform: Mapped[str] = mapped_column(String(50), nullable=False)
    hook_style: Mapped[str | None] = mapped_column(String(100), nullable=True)
    narrative_archetype: Mapped[str | None] = mapped_column(String(100), nullable=True)

    views: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    likes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    comments: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    shares: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    watch_time_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    conversion_estimate: Mapped[float | None] = mapped_column(Float, nullable=True)

    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    # Composite index for the most common query pattern
    __table_args__ = (
        Index("ix_content_performance_cluster_recorded", "cluster_id", "recorded_at"),
    )

    cluster = relationship("ProductCluster", back_populates="performance_records", lazy="noload")
