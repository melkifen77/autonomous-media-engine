import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.opportunity import OpportunityBrief, OpportunityScore
from app.schemas.opportunities import (
    OpportunityBriefCreate,
    OpportunityBriefRead,
    OpportunityDetailRead,
    OpportunityScoreRead,
)

router = APIRouter()


@router.get("", response_model=list[OpportunityScoreRead])
async def list_opportunities(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    query = (
        select(OpportunityScore)
        .order_by(OpportunityScore.composite_score.desc())
        .offset(offset)
        .limit(limit)
    )
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/{opportunity_id}", response_model=OpportunityDetailRead)
async def get_opportunity(
    opportunity_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    query = (
        select(OpportunityScore)
        .options(selectinload(OpportunityScore.brief), selectinload(OpportunityScore.cluster))
        .where(OpportunityScore.id == opportunity_id)
    )
    result = await db.execute(query)
    score = result.scalar_one_or_none()

    if not score:
        raise HTTPException(status_code=404, detail="Opportunity not found")

    return OpportunityDetailRead(
        score=OpportunityScoreRead.model_validate(score),
        brief=OpportunityBriefRead.model_validate(score.brief) if score.brief else None,
        cluster_name=score.cluster.canonical_name,
    )


@router.post("/{opportunity_id}/brief", response_model=OpportunityBriefRead)
async def create_brief(
    opportunity_id: uuid.UUID,
    body: OpportunityBriefCreate,
    db: AsyncSession = Depends(get_db),
):
    score = await db.get(OpportunityScore, opportunity_id)
    if not score:
        raise HTTPException(status_code=404, detail="Opportunity not found")

    existing = await db.execute(
        select(OpportunityBrief).where(OpportunityBrief.score_id == opportunity_id)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Brief already exists for this opportunity")

    brief = OpportunityBrief(
        score_id=score.id,
        summary=body.summary,
        rationale=body.rationale,
        recommended_action=body.recommended_action,
        confidence=body.confidence,
    )
    db.add(brief)
    await db.commit()
    await db.refresh(brief)
    return brief
