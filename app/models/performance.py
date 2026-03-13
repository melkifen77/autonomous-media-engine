import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class PerformanceMetric(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Stub model — will be expanded when the Optimization Engine is implemented."""

    __tablename__ = "performance_metrics"

    post_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("post_records.id"), nullable=False
    )
    metric_type: Mapped[str] = mapped_column(String(100), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    extra: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    measured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
