"""Strategy Engine API.

GET /api/strategy/summary
    Returns a portfolio-level summary of all scored opportunities,
    broken down by market stage and narrative archetype.

    Use this endpoint to:
    - Understand what the current opportunity landscape looks like
    - Identify which lifecycle stages are most represented
    - See which content archetypes are dominant vs underserved
    - Inform the Strategy Planner's weekly content priority decisions
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.opportunity import MarketStage, OpportunityScore

logger = logging.getLogger(__name__)

router = APIRouter()


# ---- Response schemas ----

class MarketStageSummary(BaseModel):
    stage: str
    count: int = Field(ge=0)
    avg_composite_score: float = Field(ge=0.0, le=1.0)
    avg_signal_volume: float = Field(ge=0.0)


class ArchetypeSummary(BaseModel):
    narrative_archetype: str
    count: int = Field(ge=0)
    avg_composite_score: float = Field(ge=0.0, le=1.0)
    avg_purchase_intent: float = Field(ge=0.0, le=1.0)
    recommendation: str  # "increase_focus" | "maintain" | "low_activity"


class PortfolioSummary(BaseModel):
    total_opportunities: int = Field(ge=0)
    scored_within_48h: int = Field(ge=0)
    avg_composite_score: float = Field(ge=0.0, le=1.0)
    by_market_stage: list[MarketStageSummary]
    by_narrative_archetype: list[ArchetypeSummary]
    portfolio_health: str  # "strong" | "moderate" | "weak"
    health_notes: list[str]
    generated_at: datetime


# ---- Endpoint ----

@router.get("/summary", response_model=PortfolioSummary)
async def get_portfolio_summary(
    db: AsyncSession = Depends(get_db),
) -> PortfolioSummary:
    """Return a portfolio-level summary of all scored opportunities.

    Provides a real-time breakdown of the current opportunity landscape
    for the Strategy Planner to use in weekly content planning.

    All metrics are computed directly from the database with no LLM calls.
    """
    try:
        all_scores_q = select(OpportunityScore).order_by(
            OpportunityScore.composite_score.desc()
        ).limit(500)
        all_scores = (await db.execute(all_scores_q)).scalars().all()
    except Exception as exc:
        logger.exception("Failed to query opportunity scores for strategy summary")
        raise HTTPException(status_code=500, detail="Failed to generate portfolio summary") from exc

    if not all_scores:
        return PortfolioSummary(
            total_opportunities=0,
            scored_within_48h=0,
            avg_composite_score=0.0,
            by_market_stage=[],
            by_narrative_archetype=[],
            portfolio_health="weak",
            health_notes=[
                "No scored opportunities found. Run the discovery pipeline first.",
                "POST /api/pipelines/opportunity/run to populate the database.",
            ],
            generated_at=datetime.now(timezone.utc),
        )

    cutoff_48h = datetime.now(timezone.utc) - timedelta(hours=48)

    total = len(all_scores)
    recent = sum(
        1 for s in all_scores
        if s.scored_at and s.scored_at.replace(tzinfo=timezone.utc) >= cutoff_48h
    )
    avg_score = sum(float(s.composite_score) for s in all_scores) / total

    # --- By market stage ---
    stage_groups: dict[str, list[OpportunityScore]] = defaultdict(list)
    for s in all_scores:
        stage_key = s.market_stage.value if s.market_stage else "unknown"
        stage_groups[stage_key].append(s)

    by_stage = []
    for stage, group in sorted(stage_groups.items(), key=lambda kv: -len(kv[1])):
        avg_cs = sum(float(s.composite_score) for s in group) / len(group)
        avg_sv = sum(float(s.signal_volume) for s in group) / len(group)
        by_stage.append(MarketStageSummary(
            stage=stage,
            count=len(group),
            avg_composite_score=round(avg_cs, 4),
            avg_signal_volume=round(avg_sv, 4),
        ))

    # --- By narrative archetype ---
    arch_groups: dict[str, list[OpportunityScore]] = defaultdict(list)
    for s in all_scores:
        breakdown = s.score_breakdown or {}
        arch = breakdown.get("narrative_archetype") or "unknown"
        arch_groups[arch].append(s)

    by_archetype = []
    for arch, group in sorted(arch_groups.items(), key=lambda kv: -len(kv[1])):
        avg_cs = sum(float(s.composite_score) for s in group) / len(group)
        avg_pi = sum(
            float((s.score_breakdown or {}).get("purchase_intent_score", 0.0))
            for s in group
        ) / len(group)

        if avg_cs >= 0.5 and len(group) >= 3:
            rec = "increase_focus"
        elif avg_cs < 0.25 or len(group) == 1:
            rec = "low_activity"
        else:
            rec = "maintain"

        by_archetype.append(ArchetypeSummary(
            narrative_archetype=arch,
            count=len(group),
            avg_composite_score=round(avg_cs, 4),
            avg_purchase_intent=round(avg_pi, 4),
            recommendation=rec,
        ))

    # Sort by avg score desc
    by_archetype.sort(key=lambda a: -a.avg_composite_score)

    # --- Portfolio health assessment ---
    health_notes = []
    emerging_count = len(stage_groups.get("emerging", [])) + len(stage_groups.get("early_viral", []))
    saturated_count = len(stage_groups.get("saturated", [])) + len(stage_groups.get("declining", []))

    if avg_score >= 0.55 and emerging_count >= 3:
        health = "strong"
        health_notes.append(f"{emerging_count} emerging/early-viral opportunities detected — strong pipeline.")
    elif avg_score >= 0.40:
        health = "moderate"
        if emerging_count == 0:
            health_notes.append("No emerging opportunities — consider running pipeline with more TikTok signals.")
    else:
        health = "weak"
        health_notes.append("Low average opportunity score — pipeline may need fresher signals.")

    if saturated_count > total * 0.5:
        health_notes.append(f"{saturated_count}/{total} opportunities are saturated or declining — avoid investing here.")

    if recent < total * 0.3:
        health_notes.append(
            f"Only {recent}/{total} opportunities scored in the last 48h — "
            "consider re-running the pipeline to refresh scores."
        )

    focus_archetypes = [a.narrative_archetype for a in by_archetype if a.recommendation == "increase_focus"]
    if focus_archetypes:
        health_notes.append(f"High-priority archetypes: {', '.join(focus_archetypes[:3])}.")

    return PortfolioSummary(
        total_opportunities=total,
        scored_within_48h=recent,
        avg_composite_score=round(avg_score, 4),
        by_market_stage=by_stage,
        by_narrative_archetype=by_archetype,
        portfolio_health=health,
        health_notes=health_notes,
        generated_at=datetime.now(timezone.utc),
    )
