"""Time-series signal history for product clusters.

Each pipeline run appends one snapshot row per cluster, recording the
signal count, total engagement, and source count at that point in time.
Consecutive snapshots let the scorer compute growth rates, acceleration,
and other temporal metrics that a single-run snapshot cannot provide.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin


class TrendSignalHistory(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "trend_signal_history"

    cluster_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("product_clusters.id"), nullable=False, index=True
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    signal_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    engagement_sum: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    source_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
