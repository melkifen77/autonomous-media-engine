"""Distribution (Publishing) API.

POST /api/distribution/queue
    Queue a content item for publishing.

GET /api/distribution/queue
    List jobs in the publish queue (filterable by platform, status).

PATCH /api/distribution/queue/{job_id}
    Update a job's status (e.g. mark as published or failed).
"""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.publish_queue import PublishJob
from app.schemas.distribution import PublishJobCreate, PublishJobRead, PublishJobStatusUpdate

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/queue", response_model=PublishJobRead, status_code=201)
async def queue_publish_job(
    body: PublishJobCreate,
    db: AsyncSession = Depends(get_db),
) -> PublishJobRead:
    """Queue a content item for publishing.

    The job starts in ``pending`` status. The Publishing Agent (or an operator)
    is responsible for updating the status as the item moves through the
    publishing workflow.
    """
    job = PublishJob(
        opportunity_id=body.opportunity_id,
        platform=body.platform,
        content_type=body.content_type,
        hook_style=body.hook_style,
        hook_text=body.hook_text,
        narrative_archetype=body.narrative_archetype,
        scheduled_at=body.scheduled_at,
        notes=body.notes,
        status="pending",
    )
    db.add(job)
    try:
        await db.commit()
        await db.refresh(job)
    except Exception as exc:
        await db.rollback()
        logger.exception("Failed to queue publish job")
        raise HTTPException(status_code=500, detail="Failed to queue publish job") from exc

    return PublishJobRead.model_validate(job)


@router.get("/queue", response_model=list[PublishJobRead])
async def list_publish_queue(
    platform: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[PublishJobRead]:
    """List jobs in the publish queue.

    Filter by ``platform`` (tiktok / reels / shorts) and/or ``status``
    (pending / scheduled / published / failed / cancelled).
    """
    q = select(PublishJob).order_by(PublishJob.created_at.desc()).limit(limit)

    if platform:
        q = q.where(PublishJob.platform == platform)
    if status:
        q = q.where(PublishJob.status == status)

    try:
        rows = (await db.execute(q)).scalars().all()
    except Exception as exc:
        logger.exception("Failed to list publish queue")
        raise HTTPException(status_code=500, detail="Failed to retrieve publish queue") from exc

    return [PublishJobRead.model_validate(row) for row in rows]


@router.patch("/queue/{job_id}", response_model=PublishJobRead)
async def update_publish_job_status(
    job_id: uuid.UUID,
    body: PublishJobStatusUpdate,
    db: AsyncSession = Depends(get_db),
) -> PublishJobRead:
    """Update the status of a publish job.

    Use this to mark jobs as scheduled, published, or failed.
    """
    q = select(PublishJob).where(PublishJob.id == job_id)
    job = (await db.execute(q)).scalar_one_or_none()

    if job is None:
        raise HTTPException(status_code=404, detail="Publish job not found")

    job.status = body.status
    if body.published_at is not None:
        job.published_at = body.published_at
    if body.notes is not None:
        job.notes = body.notes

    try:
        await db.commit()
        await db.refresh(job)
    except Exception as exc:
        await db.rollback()
        logger.exception("Failed to update publish job %s", job_id)
        raise HTTPException(status_code=500, detail="Failed to update publish job") from exc

    return PublishJobRead.model_validate(job)
