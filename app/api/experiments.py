"""Experiment Engine API.

POST /api/experiments/run
    Takes a list of opportunity IDs and returns a full content experiment
    set for each: top N hooks + scripts for the top 3 hooks.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.experiments.experiment_engine import run_experiments
from app.schemas.experiments import (
    ExperimentRunRequest,
    ExperimentSetRead,
    ScriptRead,
    ScriptSegmentRead,
)
from app.schemas.media import HookRead

logger = logging.getLogger(__name__)

router = APIRouter()


def _hook_to_read(hook) -> HookRead:
    return HookRead(
        style=hook.style,
        text=hook.text,
        target_platform=hook.target_platform,
        estimated_strength=hook.estimated_strength,
    )


def _script_to_read(script) -> ScriptRead:
    return ScriptRead(
        hook_text=script.hook_text,
        segments=[
            ScriptSegmentRead(
                segment_type=seg.segment_type,
                text=seg.text,
                duration_seconds=seg.duration_seconds,
                visual_note=seg.visual_note,
            )
            for seg in script.segments
        ],
        total_duration_seconds=script.total_duration_seconds,
        platform=script.platform,
        canonical_name=script.canonical_name,
        narrative_archetype=script.narrative_archetype,
    )


@router.post("/run", response_model=list[ExperimentSetRead])
async def run_experiment_batch(
    body: ExperimentRunRequest,
    db: AsyncSession = Depends(get_db),
) -> list[ExperimentSetRead]:
    """Generate content experiment sets for the given opportunity IDs.

    Each experiment set contains:
    - Up to ``max_hooks`` scored hooks for the product
    - Scripts for the top 3 hooks

    Opportunities that cannot be found or processed are skipped.
    """
    try:
        experiments = await run_experiments(
            db,
            opportunity_ids=body.opportunity_ids,
            max_hooks=body.max_hooks,
            platform=body.platform,
        )
    except Exception as exc:
        logger.exception("Experiment batch failed")
        raise HTTPException(
            status_code=500,
            detail="Failed to run experiments",
        ) from exc

    if not experiments:
        raise HTTPException(
            status_code=404,
            detail="No valid experiments could be generated for the provided opportunity IDs",
        )

    return [
        ExperimentSetRead(
            opportunity_id=exp.opportunity_id,
            canonical_name=exp.canonical_name,
            narrative_archetype=exp.narrative_archetype,
            market_stage=exp.market_stage,
            hooks=[_hook_to_read(h) for h in exp.hooks],
            scripts=[_script_to_read(s) for s in exp.scripts],
            platform=exp.platform,
            created_at=exp.created_at,
        )
        for exp in experiments
    ]
