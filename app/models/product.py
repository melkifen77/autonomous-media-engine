import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ProductCluster(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "product_clusters"

    canonical_name: Mapped[str] = mapped_column(String(500), nullable=False)
    category: Mapped[str | None] = mapped_column(String(200), nullable=True)
    product_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    first_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    products: Mapped[list["NormalizedProduct"]] = relationship(back_populates="cluster")
    scores: Mapped[list["OpportunityScore"]] = relationship(back_populates="cluster")  # noqa: F821
    performance_records: Mapped[list["ContentPerformance"]] = relationship(  # noqa: F821
        "ContentPerformance", back_populates="cluster", cascade="all, delete-orphan"
    )


class NormalizedProduct(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "normalized_products"

    name: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    brand: Mapped[str | None] = mapped_column(String(200), nullable=True)
    category: Mapped[str | None] = mapped_column(String(200), nullable=True)

    raw_signal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("raw_signals.id"), nullable=False
    )
    cluster_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("product_clusters.id"), nullable=True, index=True
    )

    raw_signal: Mapped["RawSignal"] = relationship()  # noqa: F821
    cluster: Mapped["ProductCluster | None"] = relationship(back_populates="products")
