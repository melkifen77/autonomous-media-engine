import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class MarketStage(str, enum.Enum):
    EMERGING = "emerging"
    GROWING = "growing"
    PEAKING = "peaking"
    DECLINING = "declining"
    EARLY_VIRAL = "early_viral"
    SATURATED = "saturated"


class OpportunityScore(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "opportunity_scores"

    cluster_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("product_clusters.id"), nullable=False, index=True
    )
    signal_volume: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    signal_velocity: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    source_diversity: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    trend_acceleration: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    composite_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, index=True)
    market_stage: Mapped[MarketStage] = mapped_column(
        Enum(MarketStage), nullable=False, default=MarketStage.EMERGING
    )
    score_breakdown: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    scored_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    cluster: Mapped["ProductCluster"] = relationship(back_populates="scores")  # noqa: F821
    brief: Mapped["OpportunityBrief | None"] = relationship(
        back_populates="score",
        uselist=False,
        cascade="all, delete-orphan",
    )


class OpportunityBrief(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "opportunity_briefs"

    score_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("opportunity_scores.id"), unique=True, nullable=False
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str] = mapped_column(String(500), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    score: Mapped["OpportunityScore"] = relationship(back_populates="brief")
