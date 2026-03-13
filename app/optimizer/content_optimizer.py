"""Content Optimizer — Deterministic Closed-Loop Learning.

Reads historical content performance data and opportunity scores to generate
concrete optimization recommendations. No LLM required — all logic is
deterministic and data-driven.

Public API
----------
compute_optimization_report(db) -> OptimizationReport
    Analyses the last 30 days of ContentPerformance records and current
    OpportunityScore data to produce an OptimizationReport with:
    - Per-archetype performance summaries
    - Suggested scoring weight adjustments
    - Prioritised action recommendations
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.opportunity import OpportunityScore
from app.scoring.scorer import WEIGHTS
from app.schemas.optimization import (
    NichePerformanceSummary,
    OptimizationRecommendation,
    OptimizationReport,
    WeightAdjustment,
)

logger = logging.getLogger(__name__)

_ANALYSIS_PERIOD_DAYS = 30
_HIGH_PERFORMANCE_THRESHOLD = 0.65
_LOW_PERFORMANCE_THRESHOLD = 0.30
_VIEWS_TARGET = 50_000
_ENGAGEMENT_TARGET = 0.15
_CONVERSION_TARGET = 0.20


async def compute_optimization_report(db: AsyncSession) -> OptimizationReport:
    """Compute a deterministic optimization report from performance + scoring data.

    Returns actionable recommendations for:
    - Which narrative archetypes to focus on
    - Which scoring weights to adjust
    - Overall portfolio health
    """
    try:
        from app.models.content_performance import ContentPerformance  # noqa: PLC0415
        has_performance_table = True
    except ImportError:
        has_performance_table = False

    niche_summaries: list[NichePerformanceSummary] = []
    total_records = 0

    if has_performance_table:
        cutoff = datetime.now(timezone.utc) - timedelta(days=_ANALYSIS_PERIOD_DAYS)

        try:
            from app.models.content_performance import ContentPerformance  # noqa: PLC0415

            q = (
                select(
                    ContentPerformance.narrative_archetype,
                    func.count().label("total_records"),
                    func.avg(ContentPerformance.views).label("avg_views"),
                    func.avg(ContentPerformance.likes).label("avg_likes"),
                    func.avg(ContentPerformance.conversion_estimate).label("avg_conversion"),
                )
                .where(ContentPerformance.recorded_at >= cutoff)
                .group_by(ContentPerformance.narrative_archetype)
                .order_by(func.avg(ContentPerformance.views).desc())
            )

            rows = (await db.execute(q)).all()
            total_records = sum(r.total_records for r in rows)

            for row in rows:
                archetype = row.narrative_archetype or "unknown"
                avg_views = float(row.avg_views or 0)
                avg_likes = float(row.avg_likes or 0)
                avg_conversion = float(row.avg_conversion or 0)

                engagement_rate = (avg_likes) / max(avg_views, 1)
                perf_score = min(
                    0.35 * (avg_views / _VIEWS_TARGET)
                    + 0.35 * (engagement_rate / _ENGAGEMENT_TARGET)
                    + 0.30 * (avg_conversion / _CONVERSION_TARGET),
                    1.0,
                )

                if perf_score >= _HIGH_PERFORMANCE_THRESHOLD:
                    rec = "increase_focus"
                elif perf_score <= _LOW_PERFORMANCE_THRESHOLD:
                    rec = "reduce_focus"
                else:
                    rec = "maintain"

                niche_summaries.append(NichePerformanceSummary(
                    narrative_archetype=archetype,
                    total_records=row.total_records,
                    avg_views=round(avg_views, 1),
                    avg_likes=round(avg_likes, 1),
                    avg_conversion_estimate=round(avg_conversion, 4),
                    performance_score=round(perf_score, 4),
                    recommendation=rec,
                ))

        except Exception as exc:
            logger.warning("Could not query content_performance: %s", exc)

    # --- Fallback: derive insights from OpportunityScore when no performance data ---
    if not niche_summaries:
        niche_summaries = await _derive_from_opportunity_scores(db)

    # --- Weight adjustment suggestions ---
    weight_adjustments = _compute_weight_adjustments(niche_summaries)

    # --- Prioritised recommendations ---
    recommendations = _build_recommendations(niche_summaries, weight_adjustments, total_records)

    top_archetype = niche_summaries[0].narrative_archetype if niche_summaries else None
    underperforming = [
        s.narrative_archetype for s in niche_summaries
        if s.recommendation == "reduce_focus"
    ]

    if total_records == 0:
        summary = (
            "No content performance data yet. Run the pipeline to generate opportunities, "
            "create content, and record performance. Recommendations are based on "
            "current opportunity scoring data only."
        )
    else:
        summary = (
            f"Analysed {total_records} content performance records over {_ANALYSIS_PERIOD_DAYS} days. "
            f"Top archetype: {top_archetype or 'N/A'}. "
            f"{len([s for s in niche_summaries if s.recommendation == 'increase_focus'])} niches "
            f"recommended for increased focus, "
            f"{len(underperforming)} recommended for reduced focus."
        )

    return OptimizationReport(
        total_performance_records=total_records,
        analysis_period_days=_ANALYSIS_PERIOD_DAYS,
        niche_performance=niche_summaries,
        weight_adjustments=weight_adjustments,
        recommendations=recommendations,
        top_performing_archetype=top_archetype,
        underperforming_archetypes=underperforming,
        summary=summary,
    )


async def _derive_from_opportunity_scores(db: AsyncSession) -> list[NichePerformanceSummary]:
    """When no performance data is available, derive niche insights from scoring data."""
    try:
        q = (
            select(OpportunityScore)
            .order_by(OpportunityScore.composite_score.desc())
            .limit(100)
        )
        scores = (await db.execute(q)).scalars().all()
    except Exception:
        return []

    archetype_scores: dict[str, list[float]] = {}
    for opp in scores:
        breakdown = opp.score_breakdown or {}
        arch = breakdown.get("narrative_archetype")
        if arch:
            archetype_scores.setdefault(arch, []).append(float(opp.composite_score))

    summaries = []
    for arch, scores_list in sorted(
        archetype_scores.items(), key=lambda kv: sum(kv[1]) / len(kv[1]), reverse=True
    ):
        avg_score = sum(scores_list) / len(scores_list)
        if avg_score >= 0.5:
            rec = "increase_focus"
        elif avg_score >= 0.3:
            rec = "maintain"
        else:
            rec = "reduce_focus"

        summaries.append(NichePerformanceSummary(
            narrative_archetype=arch,
            total_records=len(scores_list),
            avg_views=0.0,
            avg_likes=0.0,
            avg_conversion_estimate=0.0,
            performance_score=round(avg_score, 4),
            recommendation=rec,
        ))

    return summaries


def _compute_weight_adjustments(
    niche_summaries: list[NichePerformanceSummary],
) -> list[WeightAdjustment]:
    """Suggest scoring weight adjustments based on niche performance."""
    adjustments = []

    high_performers = [s for s in niche_summaries if s.recommendation == "increase_focus"]
    low_performers = [s for s in niche_summaries if s.recommendation == "reduce_focus"]

    # If most high performers have strong creator replication correlation,
    # suggest increasing that weight slightly
    if len(high_performers) >= 2:
        adjustments.append(WeightAdjustment(
            weight_key="creator_replication",
            current_value=WEIGHTS.get("creator_replication", 0.10),
            suggested_value=min(WEIGHTS.get("creator_replication", 0.10) + 0.02, 0.20),
            change_direction="increase",
            confidence=0.6,
            reason=(
                f"{len(high_performers)} niches show strong performance. "
                "Products with multiple independent creators converting well."
            ),
        ))

    if len(low_performers) >= 2:
        adjustments.append(WeightAdjustment(
            weight_key="source_diversity",
            current_value=WEIGHTS.get("source_diversity", 0.04),
            suggested_value=max(WEIGHTS.get("source_diversity", 0.04) - 0.01, 0.02),
            change_direction="decrease",
            confidence=0.4,
            reason=(
                f"{len(low_performers)} low-performing niches appear despite cross-platform presence. "
                "Source diversity alone is not predictive of conversion."
            ),
        ))

    if not adjustments:
        adjustments.append(WeightAdjustment(
            weight_key="purchase_intent",
            current_value=WEIGHTS.get("purchase_intent", 0.09),
            suggested_value=WEIGHTS.get("purchase_intent", 0.09),
            change_direction="maintain",
            confidence=0.5,
            reason="Insufficient performance data for confident weight adjustment recommendations.",
        ))

    return adjustments


def _build_recommendations(
    niche_summaries: list[NichePerformanceSummary],
    weight_adjustments: list[WeightAdjustment],
    total_records: int,
) -> list[OptimizationRecommendation]:
    """Build prioritised, actionable recommendations."""
    recommendations = []

    high_performers = [s for s in niche_summaries if s.recommendation == "increase_focus"]
    low_performers = [s for s in niche_summaries if s.recommendation == "reduce_focus"]

    if high_performers:
        top = high_performers[0]
        recommendations.append(OptimizationRecommendation(
            recommendation_type="niche_focus",
            priority="high",
            title=f"Scale {top.narrative_archetype} content",
            description=(
                f"The '{top.narrative_archetype}' niche has the highest performance score "
                f"({top.performance_score:.2f}). Prioritise this archetype in the next "
                f"content cycle."
            ),
            action=(
                f"Instruct the Creative Director to generate experiment sets specifically "
                f"targeting '{top.narrative_archetype}' opportunities. "
                f"Filter GET /api/media/top-opportunities for this archetype."
            ),
            supporting_data={
                "archetype": top.narrative_archetype,
                "performance_score": top.performance_score,
                "records": top.total_records,
            },
        ))

    if low_performers:
        bottom = low_performers[-1]
        recommendations.append(OptimizationRecommendation(
            recommendation_type="niche_focus",
            priority="medium",
            title=f"Reduce {bottom.narrative_archetype} volume",
            description=(
                f"The '{bottom.narrative_archetype}' niche has low performance "
                f"(score: {bottom.performance_score:.2f}). Consider reducing content volume."
            ),
            action=(
                f"Skip '{bottom.narrative_archetype}' opportunities in the next selection cycle "
                f"unless they have exceptionally high creator_replication_score (>= 0.7)."
            ),
            supporting_data={
                "archetype": bottom.narrative_archetype,
                "performance_score": bottom.performance_score,
            },
        ))

    for adj in weight_adjustments:
        if adj.change_direction != "maintain" and adj.confidence >= 0.5:
            recommendations.append(OptimizationRecommendation(
                recommendation_type="weight_adjustment",
                priority="low",
                title=f"{adj.change_direction.capitalize()} '{adj.weight_key}' weight",
                description=(
                    f"Current weight: {adj.current_value:.3f}. "
                    f"Suggested: {adj.suggested_value:.3f}. {adj.reason}"
                ),
                action=(
                    f"Update WEIGHTS['{adj.weight_key}'] in scorer.py from "
                    f"{adj.current_value:.3f} to {adj.suggested_value:.3f}. "
                    f"Rebalance other weights to maintain sum = 1.0."
                ),
                supporting_data={"confidence": adj.confidence},
            ))

    if total_records == 0:
        recommendations.append(OptimizationRecommendation(
            recommendation_type="content_format",
            priority="high",
            title="Begin recording content performance",
            description=(
                "No performance data has been recorded yet. The feedback loop cannot "
                "improve scoring until real performance metrics are ingested."
            ),
            action=(
                "After publishing content, call POST /api/performance/record with "
                "views, likes, comments, shares, and conversion_estimate for each post. "
                "Aim to collect at least 10 records before relying on optimization recommendations."
            ),
            supporting_data={},
        ))

    return recommendations
