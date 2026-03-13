import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.opportunity import MarketStage
from app.schemas.score_breakdown import ScoreBreakdown


class OpportunityScoreRead(BaseModel):
    id: uuid.UUID
    cluster_id: uuid.UUID
    signal_volume: float = Field(ge=0.0)
    signal_velocity: float = Field(ge=0.0)
    source_diversity: float = Field(ge=0.0, le=1.0)
    trend_acceleration: float = Field(ge=0.0, le=1.0)
    composite_score: float = Field(ge=0.0, le=1.0)
    market_stage: MarketStage
    score_breakdown: ScoreBreakdown | None = None
    scored_at: datetime

    model_config = {"from_attributes": True}


class OpportunityBriefRead(BaseModel):
    id: uuid.UUID
    score_id: uuid.UUID
    summary: str
    rationale: str
    recommended_action: str
    confidence: float = Field(ge=0.0, le=1.0)
    generated_at: datetime

    model_config = {"from_attributes": True}


class OpportunityBriefCreate(BaseModel):
    summary: str
    rationale: str
    recommended_action: str
    confidence: float = Field(ge=0.0, le=1.0)


class OpportunityDetailRead(BaseModel):
    score: OpportunityScoreRead
    brief: OpportunityBriefRead | None = None
    cluster_name: str

    model_config = {"from_attributes": True}
