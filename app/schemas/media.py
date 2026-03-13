"""Pydantic schemas for the media / creative layer API."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.score_breakdown import ScoreBreakdown

HookStyle = Literal[
    "curiosity",
    "problem_solution",
    "ritual",
    "identity",
    "warning",
    "transformation",
    "social_proof",
    "listicle",
    "question",
    "urgency",
]


class MediaOpportunityRead(BaseModel):
    opportunity_id: uuid.UUID
    cluster_id: uuid.UUID
    canonical_name: str
    composite_score: float = Field(ge=0.0, le=1.0)
    media_score: float = Field(ge=0.0, le=1.0)
    market_stage: str
    narrative_archetype: str | None = None
    purchase_intent: float = Field(ge=0.0, le=1.0)
    narrative_score: float = Field(ge=0.0, le=1.0)
    dropship_viability: float = Field(ge=0.0, le=1.0)
    evergreen_penalty: float = Field(ge=0.0, le=1.0)
    content_potential: float = Field(ge=0.0, le=1.0)
    score_breakdown: ScoreBreakdown | None = None

    model_config = {"from_attributes": True}


class HookRead(BaseModel):
    style: HookStyle
    text: str
    target_platform: str = "tiktok"
    estimated_strength: float = Field(ge=0.0, le=1.0)

    model_config = {"from_attributes": True}


class OpportunityHooksRead(BaseModel):
    opportunity_id: uuid.UUID
    canonical_name: str
    narrative_archetype: str | None = None
    market_stage: str
    hooks: list[HookRead]

    model_config = {}
