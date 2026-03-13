from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.entity_resolution.qualifier import qualify_product
from app.models.opportunity import MarketStage, OpportunityScore
from app.models.product import NormalizedProduct, ProductCluster
from app.models.signal import RawSignal, SignalSource
from app.scoring.narrative_scorer import score_narrative
from app.scoring.performance_scorer import score_cluster_performance
from app.scoring.purchase_intent import score_cluster_intent
from app.scoring.replication_scorer import score_cluster_replication
from app.scoring.trend_tracker import TrendTracker

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# Scoring weights — must sum to exactly 1.0
# Three new signals added: creator_replication (0.10),
# cross_platform_signal (0.08), content_performance_feedback (0.05).
# Existing weights scaled proportionally to preserve sum = 1.0.
# ------------------------------------------------------------------

WEIGHTS = {
    "trend_acceleration": 0.11,
    "purchase_intent": 0.09,
    "content_potential": 0.08,
    "narrative_score": 0.08,
    "dropship_viability": 0.08,
    "trend_growth": 0.07,
    "freshness": 0.05,
    "signal_velocity": 0.05,
    "entity_confidence": 0.05,
    "trend_acceleration_hist": 0.05,
    "source_diversity": 0.04,
    "commercial_validation": 0.02,
    "creator_replication": 0.10,
    "cross_platform_signal": 0.08,
    "content_performance_feedback": 0.05,
}


def _compute_cross_platform_score(active_sources: set) -> float:
    """Score the cross-platform signal strength for a set of active sources.

    Rewards products that appear on multiple platforms, with extra weight
    for the highest-signal combinations (TikTok+Reddit is the gold standard
    for organic viral potential).
    """
    has_tiktok = SignalSource.TIKTOK in active_sources
    has_reddit = SignalSource.REDDIT in active_sources
    has_google = SignalSource.GOOGLE_TRENDS in active_sources
    has_amazon = SignalSource.AMAZON in active_sources

    n = len(active_sources)

    if n >= 4:
        return 1.0
    if has_tiktok and has_reddit and has_google:
        return 1.0
    if has_tiktok and has_reddit:
        return 0.9
    if has_tiktok and has_google:
        return 0.75
    if has_reddit and has_google:
        return 0.65
    if has_tiktok and has_amazon:
        return 0.70
    if n >= 2:
        return 0.60
    if has_tiktok:
        return 0.60
    if has_reddit:
        return 0.50
    if has_google:
        return 0.40
    if has_amazon:
        return 0.30
    return 0.20


class OpportunityScorer:
    def __init__(self) -> None:
        self._tracker = TrendTracker()

    async def score(self, db: AsyncSession) -> int:
        """Score all product clusters and create OpportunityScore records.

        Returns the number of clusters scored.
        """
        result = await db.execute(select(ProductCluster))
        clusters = result.scalars().all()

        if not clusters:
            logger.info("No clusters to score")
            return 0

        await db.execute(delete(OpportunityScore))
        await db.flush()
        logger.info("Wiped opportunity_scores table before rebuild")

        scored = 0
        now = datetime.now(timezone.utc)
        recent_cutoff = now - timedelta(days=7)
        older_cutoff = now - timedelta(days=14)

        for cluster in clusters:
            metrics = await self._compute_metrics(db, cluster, now, recent_cutoff, older_cutoff)

            quality = qualify_product(cluster.canonical_name)
            metrics["content_potential_score"] = quality["content_potential_score"]
            metrics["entity_confidence"] = quality["entity_confidence"]
            metrics["evergreen_penalty"] = quality["evergreen_penalty"]

            growth = await self._tracker.compute_growth_metrics(db, cluster.id)
            trend_growth_norm = min(max(growth["signal_growth_rate"], 0.0), 1.0)
            trend_accel_hist_norm = min(
                max(growth["signal_acceleration"] + 0.5, 0.0), 1.0
            )
            metrics["trend_growth"] = trend_growth_norm
            metrics["trend_acceleration_hist"] = trend_accel_hist_norm
            metrics["engagement_growth"] = growth["engagement_growth"]
            metrics["source_diversity_change"] = growth["source_diversity_change"]
            metrics["history_depth"] = growth["history_depth"]

            # --- Purchase intent (hashtag + phrase detection) ---
            purchase_intent = await score_cluster_intent(
                db, cluster.id, metrics.get("_product_signal_ids", set())
            )
            metrics["purchase_intent_score"] = purchase_intent

            # --- Narrative / niche fit + dropship viability (phrase-aware) ---
            narr = score_narrative(cluster.canonical_name)
            metrics["content_narrative_score"] = narr["content_narrative_score"]
            metrics["narrative_archetype"] = narr["narrative_archetype"]
            metrics["dropship_viability"] = narr["dropship_viability"]

            # --- Creator replication signal ---
            creator_replication = await score_cluster_replication(
                db, cluster.id, metrics.get("_product_signal_ids", set())
            )
            metrics["creator_replication_score"] = creator_replication

            # --- Cross-platform validation ---
            cross_platform = _compute_cross_platform_score(metrics["_active_sources"])
            metrics["cross_platform_signal_score"] = cross_platform

            # --- Content performance feedback ---
            content_performance = await score_cluster_performance(db, cluster.id)
            metrics["content_performance_feedback"] = content_performance

            # --- Weighted sum ---
            weighted_sum = (
                WEIGHTS["trend_acceleration"] * metrics["trend_acceleration_norm"]
                + WEIGHTS["freshness"] * metrics["freshness"]
                + WEIGHTS["signal_velocity"] * metrics["signal_velocity_norm"]
                + WEIGHTS["source_diversity"] * metrics["source_diversity"]
                + WEIGHTS["commercial_validation"] * metrics["commercial_validation"]
                + WEIGHTS["content_potential"] * metrics["content_potential_score"]
                + WEIGHTS["entity_confidence"] * metrics["entity_confidence"]
                + WEIGHTS["trend_growth"] * trend_growth_norm
                + WEIGHTS["trend_acceleration_hist"] * trend_accel_hist_norm
                + WEIGHTS["purchase_intent"] * purchase_intent
                + WEIGHTS["narrative_score"] * narr["content_narrative_score"]
                + WEIGHTS["dropship_viability"] * narr["dropship_viability"]
                + WEIGHTS["creator_replication"] * creator_replication
                + WEIGHTS["cross_platform_signal"] * cross_platform
                + WEIGHTS["content_performance_feedback"] * content_performance
            )

            # Cross-signal fusion: boost products with strong commercial fit,
            # suppress products that are neither buyable nor content-worthy
            viability = narr["dropship_viability"]
            narrative = narr["content_narrative_score"]
            if purchase_intent >= 0.3 and viability >= 0.3 and narrative >= 0.4:
                weighted_sum *= 1.12
            elif viability < 0.15 and narrative < 0.15:
                weighted_sum *= 0.80

            composite = (
                weighted_sum * (1.0 - metrics["evergreen_penalty"] * 0.5)
                - metrics["saturation_penalty"]
            )
            composite = max(0.0, min(composite, 1.0))

            market_stage = self._detect_market_stage(metrics)

            opportunity = OpportunityScore(
                cluster_id=cluster.id,
                signal_volume=metrics["signal_volume"],
                signal_velocity=metrics["signal_velocity"],
                source_diversity=metrics["source_diversity"],
                trend_acceleration=metrics["trend_acceleration_norm"],
                composite_score=round(composite, 4),
                market_stage=market_stage,
                score_breakdown={
                    "trend_acceleration": round(metrics["trend_acceleration_norm"], 4),
                    "freshness": round(metrics["freshness"], 4),
                    "source_diversity": round(metrics["source_diversity"], 4),
                    "signal_velocity": round(metrics["signal_velocity_norm"], 4),
                    "commercial_validation": round(metrics["commercial_validation"], 4),
                    "content_potential": round(metrics["content_potential_score"], 4),
                    "entity_confidence": round(metrics["entity_confidence"], 4),
                    "evergreen_penalty": round(metrics["evergreen_penalty"], 4),
                    "saturation_penalty": round(metrics["saturation_penalty"], 4),
                    "trend_growth": round(trend_growth_norm, 4),
                    "trend_acceleration_hist": round(trend_accel_hist_norm, 4),
                    "engagement_growth": round(growth["engagement_growth"], 4),
                    "history_depth": growth["history_depth"],
                    "purchase_intent_score": purchase_intent,
                    "content_narrative_score": narrative,
                    "narrative_archetype": narr["narrative_archetype"],
                    "dropship_viability": viability,
                    "creator_replication_score": creator_replication,
                    "cross_platform_signal_score": cross_platform,
                    "content_performance_feedback": content_performance,
                },
            )
            db.add(opportunity)
            scored += 1

        await db.flush()
        logger.info("Scored %d clusters", scored)
        return scored

    async def _compute_metrics(
        self,
        db: AsyncSession,
        cluster: ProductCluster,
        now: datetime,
        recent_cutoff: datetime,
        older_cutoff: datetime,
    ) -> dict:
        empty = {
            "signal_volume": 0,
            "signal_velocity": 0.0,
            "signal_velocity_norm": 0.0,
            "source_diversity": 0.0,
            "trend_acceleration_norm": 0.0,
            "freshness": 0.0,
            "commercial_validation": 0.5,
            "saturation_penalty": 0.0,
            "_product_signal_ids": set(),
            "_active_sources": set(),
        }

        product_ids_q = select(NormalizedProduct.raw_signal_id).where(
            NormalizedProduct.cluster_id == cluster.id
        )
        product_ids = set((await db.execute(product_ids_q)).scalars().all())

        if not product_ids:
            return empty

        signal_volume = len(product_ids)

        # --- Signal velocity (recent 7-day window) ---
        recent_count_q = (
            select(func.count())
            .select_from(RawSignal)
            .where(RawSignal.id.in_(product_ids), RawSignal.collected_at >= recent_cutoff)
        )
        recent_count = (await db.execute(recent_count_q)).scalar() or 0
        signal_velocity = recent_count / 7.0
        signal_velocity_norm = min(signal_velocity / 5.0, 1.0)

        # --- Trend acceleration: ratio of recent to previous 7-day counts ---
        older_count_q = (
            select(func.count())
            .select_from(RawSignal)
            .where(
                RawSignal.id.in_(product_ids),
                RawSignal.collected_at >= older_cutoff,
                RawSignal.collected_at < recent_cutoff,
            )
        )
        older_count = (await db.execute(older_count_q)).scalar() or 0
        acceleration_ratio = recent_count / max(older_count, 1)
        trend_acceleration_norm = min(acceleration_ratio / 3.0, 1.0)

        # --- Source diversity ---
        sources_q = (
            select(RawSignal.source)
            .where(RawSignal.id.in_(product_ids))
            .distinct()
        )
        active_sources = set((await db.execute(sources_q)).scalars().all())
        source_diversity = len(active_sources) / len(SignalSource)

        # --- Freshness: exponential decay based on cluster age ---
        first_seen = cluster.first_seen
        if first_seen.tzinfo is None:
            first_seen = first_seen.replace(tzinfo=timezone.utc)
        days_since_first_seen = max((now - first_seen).total_seconds() / 86400, 0)
        freshness = math.exp(-days_since_first_seen / 30)

        # --- Commercial validation ---
        if SignalSource.AMAZON in active_sources:
            commercial_validation = 1.0
        elif SignalSource.TIKTOK in active_sources:
            commercial_validation = 0.75
        else:
            commercial_validation = 0.5

        # --- Saturation penalty: high volume + low acceleration, capped [0.2, 0.5] ---
        if signal_volume > 20 and acceleration_ratio < 0.3:
            saturation_penalty = min(max(signal_volume / 50.0, 0.2), 0.5)
        else:
            saturation_penalty = 0.0

        return {
            "signal_volume": signal_volume,
            "signal_velocity": signal_velocity,
            "signal_velocity_norm": signal_velocity_norm,
            "source_diversity": source_diversity,
            "trend_acceleration_norm": trend_acceleration_norm,
            "freshness": freshness,
            "commercial_validation": commercial_validation,
            "saturation_penalty": saturation_penalty,
            "_product_signal_ids": product_ids,
            "_active_sources": active_sources,
        }

    def _detect_market_stage(self, metrics: dict) -> MarketStage:
        """Classify the trend lifecycle stage using momentum, quality,
        historical growth, purchase intent, narrative fit, viability,
        and creator replication.

        Priority order:
        1. DECLINING  — evergreen / stale / negative historical growth
        2. SATURATED  — catalog staple with low viability/narrative
        3. EARLY_VIRAL — strong accel + content, OR intent + narrative,
                         OR high creator replication
        4. GROWING    — commercial validation or sustained growth
        5. EMERGING   — default for new, low-evidence signals
        """
        accel = metrics["trend_acceleration_norm"]
        volume = metrics["signal_volume"]
        freshness = metrics["freshness"]
        commercial = metrics.get("commercial_validation", 0.5)
        content_potential = metrics.get("content_potential_score", 0.5)
        evergreen = metrics.get("evergreen_penalty", 0.0)
        hist_growth = metrics.get("trend_growth", 0.0)
        hist_accel = metrics.get("trend_acceleration_hist", 0.5)
        history_depth = metrics.get("history_depth", 0)
        purchase_intent = metrics.get("purchase_intent_score", 0.0)
        narrative = metrics.get("content_narrative_score", 0.10)
        viability = metrics.get("dropship_viability", 0.20)
        creator_replication = metrics.get("creator_replication_score", 0.0)

        # DECLINING: evergreen commodity, stale cluster, or negative growth trend
        if evergreen >= 0.4:
            return MarketStage.DECLINING
        if freshness < 0.3 and accel < 0.2:
            return MarketStage.DECLINING
        if history_depth >= 3 and hist_growth <= 0.0 and hist_accel < 0.4:
            return MarketStage.DECLINING

        # SATURATED: catalog staple, low viability, or low narrative + content
        if commercial >= 1.0 and narrative < 0.3 and content_potential <= 0.5:
            return MarketStage.SATURATED
        if commercial >= 1.0 and viability < 0.2 and narrative < 0.3:
            return MarketStage.SATURATED
        if volume > 20 and accel < 0.3:
            return MarketStage.SATURATED

        # EARLY_VIRAL: strong acceleration + content potential, OR high creator
        # replication (multiple independent creators = strongest viral signal)
        if accel > 0.5 and content_potential >= 0.8:
            return MarketStage.EARLY_VIRAL
        if purchase_intent >= 0.5 and narrative >= 0.5:
            return MarketStage.EARLY_VIRAL
        if history_depth >= 2 and hist_growth > 0.5 and content_potential >= 0.7:
            return MarketStage.EARLY_VIRAL
        if creator_replication >= 0.6:
            return MarketStage.EARLY_VIRAL

        # GROWING: commercially validated with content fit, sustained growth,
        # or decent acceleration paired with good content potential
        if commercial >= 0.75 and content_potential >= 0.5:
            return MarketStage.GROWING
        if accel > 0.3 and content_potential >= 0.6:
            return MarketStage.GROWING
        if history_depth >= 2 and hist_growth > 0.3 and content_potential >= 0.5:
            return MarketStage.GROWING
        if purchase_intent >= 0.3 and narrative >= 0.3:
            return MarketStage.GROWING
        if creator_replication >= 0.3:
            return MarketStage.GROWING

        # EMERGING: new, single-source, low-evidence signals
        return MarketStage.EMERGING
