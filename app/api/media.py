"""API routes for the media / creative layer.

Endpoints:
  GET  /api/media/top-opportunities   Top media-worthy opportunities
  GET  /api/media/opportunities/{id}/hooks   Generated hooks for an opportunity
"""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.creative.hook_generator import generate_hooks
from app.database import get_db
from app.models.opportunity import OpportunityScore
from app.schemas.media import (
    HookRead,
    MediaOpportunityRead,
    OpportunityHooksRead,
)
from app.schemas.score_breakdown import ScoreBreakdown
from app.selection.opportunity_selector import select_top_media_opportunities

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/top-opportunities", response_model=list[MediaOpportunityRead])
async def get_top_media_opportunities(
    limit: int = Query(default=15, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    """Return the top media-worthy opportunities, ranked for content creation.

    Unlike the raw /api/opportunities endpoint, this applies content-specific
    filtering: only products with both trend signal AND content/commercial
    fit are returned. Results are capped to the last 48 hours of scoring.
    """
    try:
        results = await select_top_media_opportunities(db, limit=limit)
    except Exception as exc:
        logger.exception("Failed to select top media opportunities")
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve media opportunities",
        ) from exc

    return [
        MediaOpportunityRead(
            opportunity_id=r.opportunity_id,
            cluster_id=r.cluster_id,
            canonical_name=r.canonical_name,
            composite_score=r.composite_score,
            media_score=r.media_score,
            market_stage=r.market_stage,
            narrative_archetype=r.narrative_archetype,
            purchase_intent=r.purchase_intent,
            narrative_score=r.narrative_score,
            dropship_viability=r.dropship_viability,
            evergreen_penalty=r.evergreen_penalty,
            content_potential=r.content_potential,
            score_breakdown=ScoreBreakdown.model_validate(r.score_breakdown)
            if r.score_breakdown
            else None,
        )
        for r in results
    ]


@router.get(
    "/opportunities/{opportunity_id}/hooks",
    response_model=OpportunityHooksRead,
)
async def get_opportunity_hooks(
    opportunity_id: uuid.UUID,
    max_hooks: int = Query(default=10, ge=1, le=20),
    platform: str = Query(default="tiktok", pattern="^(tiktok|reels|shorts)$"),
    db: AsyncSession = Depends(get_db),
):
    """Generate content hooks for a specific opportunity.

    Returns multiple hook styles (curiosity, problem/solution, ritual, etc.)
    ranked by estimated strength for the given product.
    """
    try:
        query = (
            select(OpportunityScore)
            .options(selectinload(OpportunityScore.cluster))
            .where(OpportunityScore.id == opportunity_id)
        )
        result = await db.execute(query)
        opp = result.scalar_one_or_none()
    except Exception as exc:
        logger.exception("DB error fetching opportunity %s", opportunity_id)
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve opportunity",
        ) from exc

    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")

    if opp.cluster is None:
        raise HTTPException(status_code=404, detail="Opportunity cluster not found")

    bd = opp.score_breakdown or {}

    try:
        hooks = generate_hooks(
            canonical_name=opp.cluster.canonical_name,
            narrative_archetype=bd.get("narrative_archetype"),
            market_stage=opp.market_stage.value,
            purchase_intent=bd.get("purchase_intent_score", 0.0),
            narrative_score=bd.get("content_narrative_score", 0.0),
            max_hooks=max_hooks,
            platform=platform,  # type: ignore[arg-type]
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Hook generation failed for opportunity %s", opportunity_id)
        raise HTTPException(
            status_code=500,
            detail="Hook generation failed",
        ) from exc

    return OpportunityHooksRead(
        opportunity_id=opp.id,
        canonical_name=opp.cluster.canonical_name,
        narrative_archetype=bd.get("narrative_archetype"),
        market_stage=opp.market_stage.value,
        hooks=[
            HookRead(
                style=h.style,
                text=h.text,
                target_platform=h.target_platform,
                estimated_strength=h.estimated_strength,
            )
            for h in hooks
        ],
    )
