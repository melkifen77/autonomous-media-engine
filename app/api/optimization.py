"""Optimization Engine API.

GET /api/optimization/recommendations
    Returns a deterministic optimization report based on current content
    performance data and opportunity scoring. No LLM required.

    Use this endpoint to:
    - Understand which content niches are performing best
    - Get scoring weight adjustment suggestions
    - Get prioritised action recommendations for the agent team
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.optimizer.content_optimizer import compute_optimization_report
from app.schemas.optimization import OptimizationReport

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/recommendations", response_model=OptimizationReport)
async def get_optimization_recommendations(
    db: AsyncSession = Depends(get_db),
) -> OptimizationReport:
    """Get deterministic optimization recommendations.

    Analyses the last 30 days of content performance data alongside
    current opportunity scores to produce:

    - Per-archetype performance summaries
    - Scoring weight adjustment suggestions
    - Prioritised action recommendations

    Falls back to opportunity-score-based analysis if no performance
    data has been recorded yet.
    """
    try:
        report = await compute_optimization_report(db)
    except Exception as exc:
        logger.exception("Failed to compute optimization report")
        raise HTTPException(
            status_code=500,
            detail="Failed to generate optimization recommendations",
        ) from exc

    return report
