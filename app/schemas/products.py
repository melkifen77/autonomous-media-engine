import uuid
from datetime import datetime

from pydantic import BaseModel


class NormalizedProductRead(BaseModel):
    id: uuid.UUID
    name: str
    brand: str | None
    category: str | None
    raw_signal_id: uuid.UUID
    cluster_id: uuid.UUID | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ProductClusterRead(BaseModel):
    id: uuid.UUID
    canonical_name: str
    category: str | None
    product_count: int
    first_seen: datetime
    last_seen: datetime
    created_at: datetime

    model_config = {"from_attributes": True}
