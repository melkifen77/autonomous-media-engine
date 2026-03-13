"""Pydantic schemas for the Optimization API."""

from __future__ import annotations

from pydantic import BaseModel, Field


class NichePerformanceSummary(BaseModel):
    """Aggregate performance for one narrative archetype / niche."""

    narrative_archetype: str
    total_records: int = Field(ge=0)
    avg_views: float = Field(ge=0.0)
    avg_likes: float = Field(ge=0.0)
    avg_conversion_estimate: float = Field(ge=0.0, le=1.0)
    performance_score: float = Field(ge=0.0, le=1.0)
    recommendation: str  # "increase_focus" | "maintain" | "reduce_focus"


class WeightAdjustment(BaseModel):
    """A suggested change to a scoring weight."""

    weight_key: str
    current_value: float = Field(ge=0.0, le=1.0)
    suggested_value: float = Field(ge=0.0, le=1.0)
    change_direction: str  # "increase" | "decrease" | "maintain"
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str


class OptimizationRecommendation(BaseModel):
    """A single actionable optimization recommendation."""

    recommendation_type: str  # "niche_focus" | "weight_adjustment" | "content_format"
    priority: str             # "high" | "medium" | "low"
    title: str
    description: str
    action: str               # Specific action the agent should take
    supporting_data: dict = Field(default_factory=dict)


class OptimizationReport(BaseModel):
    """Full optimization report returned by GET /api/optimization/recommendations."""

    total_performance_records: int = Field(ge=0)
    analysis_period_days: int = Field(ge=1)
    niche_performance: list[NichePerformanceSummary]
    weight_adjustments: list[WeightAdjustment]
    recommendations: list[OptimizationRecommendation]
    top_performing_archetype: str | None = None
    underperforming_archetypes: list[str] = Field(default_factory=list)
    summary: str
