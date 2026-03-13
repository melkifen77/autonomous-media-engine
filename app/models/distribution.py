import uuid

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class PostRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Stub model — will be expanded when the Distribution Engine is implemented."""

    __tablename__ = "post_records"

    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("content_assets.id"), nullable=False
    )
    platform: Mapped[str] = mapped_column(String(50), nullable=False)
    platform_post_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    distribution_meta: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
