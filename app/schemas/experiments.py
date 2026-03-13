"""Pydantic schemas for the Experiment Engine API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.media import HookRead

# Re-export HookStyle for convenience
HookStyle = Literal[
    "curiosity", "problem_solution", "ritual", "identity",
    "warning", "transformation", "social_proof",
    "listicle", "question", "urgency",
]


class ScriptSegmentRead(BaseModel):
    segment_type: str
    text: str
    duration_seconds: float = Field(ge=0.0)
    visual_note: str = ""


class ScriptRead(BaseModel):
    hook_text: str
    segments: list[ScriptSegmentRead]
    total_duration_seconds: float = Field(ge=0.0)
    platform: str
    canonical_name: str
    narrative_archetype: str | None = None


class ExperimentSetRead(BaseModel):
    opportunity_id: uuid.UUID
    canonical_name: str
    narrative_archetype: str | None = None
    market_stage: str
    hooks: list[HookRead]
    scripts: list[ScriptRead]
    platform: str
    created_at: datetime


class ExperimentRunRequest(BaseModel):
    opportunity_ids: list[uuid.UUID] = Field(
        min_length=1,
        max_length=20,
        description="List of opportunity IDs to generate experiments for.",
    )
    max_hooks: int = Field(default=10, ge=1, le=20)
    platform: Literal["tiktok", "reels", "shorts"] = "tiktok"
