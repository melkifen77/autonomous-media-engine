"""Pydantic schemas for the Content Performance API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ContentPerformanceCreate(BaseModel):
    cluster_id: uuid.UUID
    platform: Literal["tiktok", "reels", "shorts"]
    hook_style: str | None = None
    narrative_archetype: str | None = None
    views: int = Field(default=0, ge=0)
    likes: int = Field(default=0, ge=0)
    comments: int = Field(default=0, ge=0)
    shares: int = Field(default=0, ge=0)
    watch_time_seconds: float | None = Field(default=None, ge=0.0)
    conversion_estimate: float | None = Field(default=None, ge=0.0, le=1.0)


class ContentPerformanceRead(BaseModel):
    id: uuid.UUID
    cluster_id: uuid.UUID
    platform: str
    hook_style: str | None = None
    narrative_archetype: str | None = None
    views: int
    likes: int
    comments: int
    shares: int
    watch_time_seconds: float | None = None
    conversion_estimate: float | None = None
    recorded_at: datetime

    model_config = {"from_attributes": True}


class ClusterPerformanceStats(BaseModel):
    cluster_id: uuid.UUID
    record_count: int
    avg_views: float = Field(ge=0.0)
    avg_likes: float = Field(ge=0.0)
    avg_comments: float = Field(ge=0.0)
    avg_shares: float = Field(ge=0.0)
    avg_watch_time_seconds: float | None = None
    avg_conversion_estimate: float | None = None
    performance_score: float = Field(ge=0.0, le=1.0, description="Normalised performance feedback score")
