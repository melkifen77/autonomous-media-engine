"""Experiment Engine.

Generates a full content experiment set for a given opportunity:
  - Top N hooks (default 10)
  - Scripts for the top 3 hooks

This gives content teams (or automated publishers) a ready-to-test
batch of content variations to A/B test across platforms.

Public API
----------
run_experiment(db, opportunity_id, max_hooks, platform) -> ExperimentSet
run_experiments(db, opportunity_ids, max_hooks, platform) -> list[ExperimentSet]
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.creative.hook_generator import Hook, generate_hooks
from app.creative.script_generator import Script, generate_script
from app.models.opportunity import OpportunityScore

logger = logging.getLogger(__name__)


@dataclass
class ExperimentSet:
    """A complete content experiment set for one opportunity."""

    opportunity_id: uuid.UUID
    canonical_name: str
    narrative_archetype: str | None
    market_stage: str
    hooks: list[Hook] = field(default_factory=list)
    scripts: list[Script] = field(default_factory=list)
    platform: str = "tiktok"
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


async def run_experiment(
    db: AsyncSession,
    opportunity_id: uuid.UUID,
    max_hooks: int = 10,
    platform: str = "tiktok",
) -> ExperimentSet:
    """Generate a content experiment set for one opportunity.

    Fetches the OpportunityScore + cluster, generates max_hooks hooks,
    then generates scripts for the top 3 hooks.

    Raises:
        ValueError: If the opportunity or cluster cannot be found.
    """
    q = (
        select(OpportunityScore)
        .options(selectinload(OpportunityScore.cluster))
        .where(OpportunityScore.id == opportunity_id)
    )
    result = await db.execute(q)
    opp = result.scalar_one_or_none()

    if opp is None:
        raise ValueError(f"Opportunity {opportunity_id} not found")
    if opp.cluster is None:
        raise ValueError(f"Opportunity {opportunity_id} has no associated cluster")

    breakdown = opp.score_breakdown or {}
    canonical_name = opp.cluster.canonical_name
    archetype = breakdown.get("narrative_archetype")
    purchase_intent = float(breakdown.get("purchase_intent_score", 0.0))

    # --- Generate hooks ---
    hooks = generate_hooks(
        canonical_name=canonical_name,
        narrative_archetype=archetype,
        market_stage=opp.market_stage.value if opp.market_stage else None,
        purchase_intent=purchase_intent,
        narrative_score=float(breakdown.get("content_narrative_score", 0.0)),
        max_hooks=max_hooks,
        platform=platform,  # type: ignore[arg-type]
    )

    # --- Generate scripts for the top 3 hooks ---
    scripts: list[Script] = []
    for hook in hooks[:3]:
        try:
            script = generate_script(
                canonical_name=canonical_name,
                narrative_archetype=archetype,
                hook_text=hook.text,
                platform=platform,  # type: ignore[arg-type]
                purchase_intent=purchase_intent,
            )
            scripts.append(script)
        except Exception as exc:
            logger.warning(
                "Script generation failed for hook %r: %s", hook.text[:40], exc
            )

    return ExperimentSet(
        opportunity_id=opportunity_id,
        canonical_name=canonical_name,
        narrative_archetype=archetype,
        market_stage=opp.market_stage.value if opp.market_stage else "emerging",
        hooks=hooks,
        scripts=scripts,
        platform=platform,
    )


async def run_experiments(
    db: AsyncSession,
    opportunity_ids: list[uuid.UUID],
    max_hooks: int = 10,
    platform: str = "tiktok",
) -> list[ExperimentSet]:
    """Run experiments for a list of opportunity IDs.

    Failures for individual opportunities are logged and skipped so
    that a single bad ID does not abort the whole batch.
    """
    results: list[ExperimentSet] = []
    for opp_id in opportunity_ids:
        try:
            experiment = await run_experiment(db, opp_id, max_hooks=max_hooks, platform=platform)
            results.append(experiment)
        except Exception as exc:
            logger.warning("Experiment failed for opportunity %s: %s", opp_id, exc)
    return results
