"""Typed Pydantic model for the score_breakdown JSONB column.

Replaces the untyped `dict | None` usage in OpportunityScoreRead and
MediaOpportunityRead. All fields are optional to handle partially-populated
breakdowns from older pipeline runs.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ScoreBreakdown(BaseModel):
    """Typed representation of the score_breakdown JSONB column."""

    trend_acceleration: float = Field(default=0.0, ge=0.0, le=1.0)
    freshness: float = Field(default=0.0, ge=0.0, le=1.0)
    source_diversity: float = Field(default=0.0, ge=0.0, le=1.0)
    signal_velocity: float = Field(default=0.0, ge=0.0, le=1.0)
    commercial_validation: float = Field(default=0.0, ge=0.0, le=1.0)
    content_potential: float = Field(default=0.0, ge=0.0, le=1.0)
    entity_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    evergreen_penalty: float = Field(default=0.0, ge=0.0, le=1.0)
    saturation_penalty: float = Field(default=0.0, ge=0.0, le=1.0)
    trend_growth: float = Field(default=0.0, ge=0.0, le=1.0)
    trend_acceleration_hist: float = Field(default=0.0, ge=0.0, le=1.0)
    engagement_growth: float = Field(default=0.0)
    history_depth: int = Field(default=0, ge=0)
    purchase_intent_score: float = Field(default=0.0, ge=0.0, le=1.0)
    content_narrative_score: float = Field(default=0.0, ge=0.0, le=1.0)
    narrative_archetype: str | None = None
    dropship_viability: float = Field(default=0.0, ge=0.0, le=1.0)
    creator_replication_score: float = Field(default=0.0, ge=0.0, le=1.0)
    cross_platform_signal_score: float = Field(default=0.0, ge=0.0, le=1.0)
    content_performance_feedback: float = Field(default=0.0, ge=0.0, le=1.0)

    model_config = {"extra": "allow"}
