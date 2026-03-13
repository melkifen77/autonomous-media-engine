import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.signal import SignalSource


class RawSignalCreate(BaseModel):
    source: SignalSource
    signal_type: str
    raw_data: dict
    product_hint: str | None = None


class RawSignalRead(BaseModel):
    id: uuid.UUID
    source: SignalSource
    signal_type: str
    raw_data: dict
    product_hint: str | None
    collected_at: datetime
    created_at: datetime

    model_config = {"from_attributes": True}
