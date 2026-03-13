import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class SignalSource(str, enum.Enum):
    TIKTOK = "tiktok"
    AMAZON = "amazon"
    GOOGLE_TRENDS = "google_trends"
    REDDIT = "reddit"


class RawSignal(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "raw_signals"

    source: Mapped[SignalSource] = mapped_column(Enum(SignalSource), nullable=False, index=True)
    signal_type: Mapped[str] = mapped_column(String(100), nullable=False)
    raw_data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    product_hint: Mapped[str | None] = mapped_column(Text, nullable=True)
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
