"""Opportunity Selector — Decision Layer.

Ranks and selects opportunities for media content creation, not just
raw trend ranking. An opportunity must have BOTH trend signal AND
content/commercial fit to be selected.

The selector consumes the scored opportunities produced by the discovery
pipeline and applies a media-worthiness filter that considers:
  - composite trend score
  - lifecycle stage suitability
  - purchase intent strength
  - narrative / niche fit
  - dropship viability
  - evergreen penalty

Public API
----------
select_top_media_opportunities(db, limit) -> list[MediaOpportunity]
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.opportunity import MarketStage, OpportunityScore
from app.models.product import ProductCluster

logger = logging.getLogger(__name__)

PREFERRED_STAGES = frozenset({
    MarketStage.EARLY_VIRAL,
    MarketStage.EMERGING,
    MarketStage.GROWING,
})

REJECTED_STAGES = frozenset({
    MarketStage.DECLINING,
    MarketStage.SATURATED,
})


@dataclass
class MediaOpportunity:
    """A scored opportunity enriched with media-creation context."""

    opportunity_id: uuid.UUID
    cluster_id: uuid.UUID
    canonical_name: str
    composite_score: float
    media_score: float
    market_stage: str
    narrative_archetype: str | None
    purchase_intent: float
    narrative_score: float
    dropship_viability: float
    evergreen_penalty: float
    content_potential: float
    score_breakdown: dict = field(default_factory=dict)


def _compute_media_score(opp: OpportunityScore) -> float | None:
    """Compute a media-worthiness score from the opportunity's breakdown.

    Returns None if the opportunity should be excluded entirely.
    """
    bd = opp.score_breakdown or {}

    narrative = bd.get("content_narrative_score", 0.0)
    viability = bd.get("dropship_viability", 0.0)
    intent = bd.get("purchase_intent_score", 0.0)
    content_pot = bd.get("content_potential", 0.0)
    evergreen = bd.get("evergreen_penalty", 0.0)

    # Hard gates: reject products that can't support media
    if evergreen >= 0.5:
        return None
    if opp.market_stage in REJECTED_STAGES:
        return None
    if viability < 0.15 and narrative < 0.15:
        return None

    # Media score blends trend strength with content/commercial fit
    trend_component = opp.composite_score * 0.40
    narrative_component = narrative * 0.20
    viability_component = viability * 0.15
    intent_component = intent * 0.15
    content_component = content_pot * 0.10

    media_score = (
        trend_component
        + narrative_component
        + viability_component
        + intent_component
        + content_component
    )

    # Lifecycle bonus: EARLY_VIRAL products get a boost
    if opp.market_stage == MarketStage.EARLY_VIRAL:
        media_score *= 1.15
    elif opp.market_stage == MarketStage.EMERGING:
        media_score *= 1.05

    return round(min(media_score, 1.0), 4)


async def select_top_media_opportunities(
    db: AsyncSession,
    limit: int = 15,
) -> list[MediaOpportunity]:
    """Select the top media-worthy opportunities from scored clusters.

    Applies content-creation filters on top of the discovery score,
    returning only products an agent team could actually build a
    social media content strategy around.
    """
    recency_cutoff = datetime.now(timezone.utc) - timedelta(hours=48)

    query = (
        select(OpportunityScore)
        .options(selectinload(OpportunityScore.cluster))
        .where(
            OpportunityScore.scored_at >= recency_cutoff,
            OpportunityScore.composite_score >= 0.20,
        )
        .order_by(OpportunityScore.composite_score.desc())
        .limit(300)
    )
    result = await db.execute(query)
    opportunities = result.scalars().all()

    candidates: list[MediaOpportunity] = []

    for opp in opportunities:
        if opp.cluster is None:
            logger.warning("Opportunity %s has no associated cluster — skipping", opp.id)
            continue

        media_score = _compute_media_score(opp)
        if media_score is None:
            continue

        bd = opp.score_breakdown or {}
        cluster: ProductCluster = opp.cluster

        candidates.append(MediaOpportunity(
            opportunity_id=opp.id,
            cluster_id=opp.cluster_id,
            canonical_name=cluster.canonical_name,
            composite_score=opp.composite_score,
            media_score=media_score,
            market_stage=opp.market_stage.value,
            narrative_archetype=bd.get("narrative_archetype"),
            purchase_intent=bd.get("purchase_intent_score", 0.0),
            narrative_score=bd.get("content_narrative_score", 0.0),
            dropship_viability=bd.get("dropship_viability", 0.0),
            evergreen_penalty=bd.get("evergreen_penalty", 0.0),
            content_potential=bd.get("content_potential", 0.0),
            score_breakdown=bd,
        ))

    candidates.sort(key=lambda c: c.media_score, reverse=True)
    selected = candidates[:limit]

    logger.info(
        "Selected %d media opportunities from %d candidates (of %d scored)",
        len(selected),
        len(candidates),
        len(opportunities),
    )
    return selected
