"""Pydantic schemas for the Distribution (Publishing) API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


PublishStatus = Literal["pending", "scheduled", "published", "failed", "cancelled"]
ContentType = Literal["short_video", "image_post", "carousel", "story"]


class PublishJobCreate(BaseModel):
    opportunity_id: uuid.UUID | None = None
    platform: Literal["tiktok", "reels", "shorts"]
    content_type: ContentType = "short_video"
    hook_style: str | None = None
    hook_text: str | None = None
    narrative_archetype: str | None = None
    scheduled_at: datetime | None = None
    notes: str | None = None


class PublishJobRead(BaseModel):
    id: uuid.UUID
    opportunity_id: uuid.UUID | None = None
    platform: str
    content_type: str
    hook_style: str | None = None
    hook_text: str | None = None
    narrative_archetype: str | None = None
    status: str
    notes: str | None = None
    scheduled_at: datetime | None = None
    published_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class PublishJobStatusUpdate(BaseModel):
    status: PublishStatus
    published_at: datetime | None = None
    notes: str | None = None
