"""Asset Generation API.

POST /api/assets/video-payload
    Generate a structured video payload spec for a hook + script.
    Returns a VideoPayloadRead spec that can be passed to a video
    generation provider (Remotion, Creatomate, etc.) or queued as
    a render job.

GET /api/assets
    List available asset types (informational).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import asdict
from typing import Literal

import uuid as _uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.creative.video_payload import generate_payload
from app.models.opportunity import OpportunityScore

logger = logging.getLogger(__name__)

router = APIRouter()


# ---- Request / Response schemas ----

class ScriptSegmentInput(BaseModel):
    segment_type: str
    text: str
    duration_seconds: float = Field(ge=0.1)
    visual_note: str = ""


class VideoPayloadRequest(BaseModel):
    opportunity_id: uuid.UUID | None = None
    canonical_name: str = ""
    hook_text: str
    script_segments: list[ScriptSegmentInput] | None = None
    platform: Literal["tiktok", "reels", "shorts"] = "tiktok"
    narrative_archetype: str | None = None


class VideoSceneRead(BaseModel):
    scene_index: int
    segment_type: str
    text: str
    duration_seconds: float
    visual_note: str = ""
    text_overlay: str = ""


class VideoPayloadRead(BaseModel):
    product_name: str
    hook_text: str
    platform: str
    narrative_archetype: str | None
    visual_style: dict
    scenes: list[VideoSceneRead]
    total_duration_seconds: float
    aspect_ratio: str
    music_style: str
    text_overlays: list[str]
    recommended_provider: str
    output_format: str
    render_config: dict


# ---- Endpoints ----

@router.get("")
async def list_asset_types():
    """Return available asset generation capabilities."""
    return {
        "asset_types": [
            {
                "type": "video_payload",
                "endpoint": "POST /api/assets/video-payload",
                "description": (
                    "Generate a structured video spec from a hook + script. "
                    "Output can be submitted to Remotion or Creatomate for rendering."
                ),
                "status": "available",
            }
        ]
    }


@router.post("/video-payload", response_model=VideoPayloadRead)
async def create_video_payload(
    body: VideoPayloadRequest,
    db: AsyncSession = Depends(get_db),
) -> VideoPayloadRead:
    """Generate a video payload spec for a hook + script.

    If ``opportunity_id`` is provided, the endpoint enriches the payload
    with the opportunity's canonical product name and narrative archetype.
    These can be overridden by explicit fields in the request body.
    """
    from sqlalchemy import select  # noqa: PLC0415

    canonical_name = body.canonical_name
    narrative_archetype = body.narrative_archetype

    # Enrich from opportunity if provided
    if body.opportunity_id:
        from sqlalchemy.orm import selectinload  # noqa: PLC0415
        from app.models.product import ProductCluster  # noqa: PLC0415
        q = (
            select(OpportunityScore)
            .options(selectinload(OpportunityScore.cluster))
            .where(OpportunityScore.id == body.opportunity_id)
        )
        opp = (await db.execute(q)).scalar_one_or_none()
        if opp is None:
            raise HTTPException(
                status_code=404,
                detail=f"Opportunity {body.opportunity_id} not found",
            )
        if not canonical_name and opp.cluster:
            canonical_name = opp.cluster.canonical_name or ""
        if not narrative_archetype and opp.score_breakdown:
            narrative_archetype = opp.score_breakdown.get("narrative_archetype")

    if not canonical_name:
        raise HTTPException(
            status_code=422,
            detail="canonical_name is required unless opportunity_id is provided",
        )

    script_segments = None
    if body.script_segments:
        script_segments = [
            {
                "segment_type": s.segment_type,
                "text": s.text,
                "duration_seconds": s.duration_seconds,
                "visual_note": s.visual_note,
            }
            for s in body.script_segments
        ]

    try:
        payload = generate_payload(
            canonical_name=canonical_name,
            hook_text=body.hook_text,
            platform=body.platform,
            narrative_archetype=narrative_archetype,
            script_segments=script_segments,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to generate video payload")
        raise HTTPException(status_code=500, detail="Video payload generation failed") from exc

    scenes = [
        VideoSceneRead(
            scene_index=s.scene_index,
            segment_type=s.segment_type,
            text=s.text,
            duration_seconds=s.duration_seconds,
            visual_note=s.visual_note,
            text_overlay=s.text_overlay,
        )
        for s in payload.scenes
    ]

    return VideoPayloadRead(
        product_name=payload.product_name,
        hook_text=payload.hook_text,
        platform=payload.platform,
        narrative_archetype=payload.narrative_archetype,
        visual_style=payload.visual_style,
        scenes=scenes,
        total_duration_seconds=payload.total_duration_seconds,
        aspect_ratio=payload.aspect_ratio,
        music_style=payload.music_style,
        text_overlays=payload.text_overlays,
        recommended_provider=payload.recommended_provider,
        output_format=payload.output_format,
        render_config=payload.render_config,
    )
