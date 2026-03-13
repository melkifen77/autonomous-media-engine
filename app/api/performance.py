"""Content Performance API.

POST /api/performance/record
    Record a performance snapshot for published content.

GET /api/performance/cluster/{cluster_id}
    Retrieve aggregate performance stats and feedback score for a cluster.
"""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.content_performance import ContentPerformance
from app.schemas.performance import (
    ClusterPerformanceStats,
    ContentPerformanceCreate,
    ContentPerformanceRead,
)
from app.scoring.performance_scorer import score_cluster_performance

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/record", response_model=ContentPerformanceRead, status_code=201)
async def record_performance(
    body: ContentPerformanceCreate,
    db: AsyncSession = Depends(get_db),
) -> ContentPerformanceRead:
    """Record a content performance snapshot.

    Call this after publishing a piece of content to feed the performance
    signal back into opportunity scoring.
    """
    record = ContentPerformance(
        cluster_id=body.cluster_id,
        platform=body.platform,
        hook_style=body.hook_style,
        narrative_archetype=body.narrative_archetype,
        views=body.views,
        likes=body.likes,
        comments=body.comments,
        shares=body.shares,
        watch_time_seconds=body.watch_time_seconds,
        conversion_estimate=body.conversion_estimate,
    )
    db.add(record)
    try:
        await db.commit()
        await db.refresh(record)
    except Exception as exc:
        await db.rollback()
        logger.exception("Failed to record content performance")
        raise HTTPException(
            status_code=500,
            detail="Failed to record performance data",
        ) from exc

    return ContentPerformanceRead.model_validate(record)


@router.get("/cluster/{cluster_id}", response_model=ClusterPerformanceStats)
async def get_cluster_performance(
    cluster_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> ClusterPerformanceStats:
    """Get aggregate performance statistics for a product cluster.

    Returns averaged metrics across all recorded performance snapshots
    plus the normalised ``performance_score`` used in opportunity scoring.
    """
    q = select(
        func.count().label("record_count"),
        func.avg(ContentPerformance.views).label("avg_views"),
        func.avg(ContentPerformance.likes).label("avg_likes"),
        func.avg(ContentPerformance.comments).label("avg_comments"),
        func.avg(ContentPerformance.shares).label("avg_shares"),
        func.avg(ContentPerformance.watch_time_seconds).label("avg_watch_time"),
        func.avg(ContentPerformance.conversion_estimate).label("avg_conversion"),
    ).where(ContentPerformance.cluster_id == cluster_id)

    try:
        row = (await db.execute(q)).one_or_none()
    except Exception as exc:
        logger.exception("Failed to query performance for cluster %s", cluster_id)
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve performance data",
        ) from exc

    if row is None or (row.record_count or 0) == 0:
        raise HTTPException(
            status_code=404,
            detail="No performance records found for this cluster",
        )

    performance_score = await score_cluster_performance(db, cluster_id)

    return ClusterPerformanceStats(
        cluster_id=cluster_id,
        record_count=row.record_count or 0,
        avg_views=float(row.avg_views or 0),
        avg_likes=float(row.avg_likes or 0),
        avg_comments=float(row.avg_comments or 0),
        avg_shares=float(row.avg_shares or 0),
        avg_watch_time_seconds=float(row.avg_watch_time) if row.avg_watch_time is not None else None,
        avg_conversion_estimate=float(row.avg_conversion) if row.avg_conversion is not None else None,
        performance_score=performance_score,
    )
