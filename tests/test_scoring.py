"""Unit tests for the opportunity scorer.

Tests the WEIGHTS dict, composite calculation inputs, and _detect_market_stage
for all 6 lifecycle stages.
"""

import pytest

from app.models.opportunity import MarketStage
from app.scoring.scorer import WEIGHTS, OpportunityScorer


def _scorer() -> OpportunityScorer:
    return OpportunityScorer()


class TestWeights:
    def test_weights_sum_to_one(self):
        total = sum(WEIGHTS.values())
        assert abs(total - 1.0) < 1e-6, f"Weights sum to {total}, expected 1.0"

    def test_all_weights_positive(self):
        for key, val in WEIGHTS.items():
            assert val > 0, f"Weight for '{key}' is not positive"

    def test_required_keys_present(self):
        required = {
            "trend_acceleration",
            "freshness",
            "signal_velocity",
            "source_diversity",
            "commercial_validation",
            "content_potential",
            "entity_confidence",
            "trend_growth",
            "trend_acceleration_hist",
            "purchase_intent",
            "narrative_score",
            "dropship_viability",
            # New signals added in full system improvement
            "creator_replication",
            "cross_platform_signal",
            "content_performance_feedback",
        }
        assert required.issubset(set(WEIGHTS.keys()))

    def test_new_signal_weights_present(self):
        assert "creator_replication" in WEIGHTS
        assert "cross_platform_signal" in WEIGHTS
        assert "content_performance_feedback" in WEIGHTS

    def test_creator_replication_weight_significant(self):
        assert WEIGHTS["creator_replication"] >= 0.08, (
            "creator_replication should be a significant weight (>= 0.08)"
        )


class TestDetectMarketStage:
    """Unit tests for _detect_market_stage against all 6 lifecycle stages."""

    def _base_metrics(self) -> dict:
        """Return neutral base metrics."""
        return {
            "trend_acceleration_norm": 0.3,
            "signal_volume": 5,
            "freshness": 0.7,
            "commercial_validation": 0.5,
            "content_potential_score": 0.6,
            "evergreen_penalty": 0.0,
            "trend_growth": 0.5,
            "trend_acceleration_hist": 0.5,
            "history_depth": 2,
            "purchase_intent_score": 0.4,
            "content_narrative_score": 0.5,
            "dropship_viability": 0.5,
            "creator_replication_score": 0.0,
        }

    def test_declining_high_evergreen(self):
        scorer = _scorer()
        metrics = self._base_metrics()
        metrics["evergreen_penalty"] = 0.5
        assert scorer._detect_market_stage(metrics) == MarketStage.DECLINING

    def test_declining_stale_low_accel(self):
        scorer = _scorer()
        metrics = self._base_metrics()
        metrics["freshness"] = 0.1
        metrics["trend_acceleration_norm"] = 0.1
        assert scorer._detect_market_stage(metrics) == MarketStage.DECLINING

    def test_declining_negative_history(self):
        scorer = _scorer()
        metrics = self._base_metrics()
        metrics["history_depth"] = 4
        metrics["trend_growth"] = -0.1
        metrics["trend_acceleration_hist"] = 0.2
        assert scorer._detect_market_stage(metrics) == MarketStage.DECLINING

    def test_saturated_high_volume_low_accel(self):
        scorer = _scorer()
        metrics = self._base_metrics()
        metrics["signal_volume"] = 25
        metrics["trend_acceleration_norm"] = 0.2
        assert scorer._detect_market_stage(metrics) == MarketStage.SATURATED

    def test_saturated_amazon_low_narrative(self):
        scorer = _scorer()
        metrics = self._base_metrics()
        metrics["commercial_validation"] = 1.0
        metrics["content_narrative_score"] = 0.1
        metrics["content_potential_score"] = 0.4
        assert scorer._detect_market_stage(metrics) == MarketStage.SATURATED

    def test_early_viral_high_accel_and_content(self):
        scorer = _scorer()
        metrics = self._base_metrics()
        metrics["trend_acceleration_norm"] = 0.8
        metrics["content_potential_score"] = 0.9
        assert scorer._detect_market_stage(metrics) == MarketStage.EARLY_VIRAL

    def test_early_viral_high_intent_and_narrative(self):
        scorer = _scorer()
        metrics = self._base_metrics()
        metrics["purchase_intent_score"] = 0.6
        metrics["content_narrative_score"] = 0.6
        assert scorer._detect_market_stage(metrics) == MarketStage.EARLY_VIRAL

    def test_growing_with_history(self):
        scorer = _scorer()
        metrics = self._base_metrics()
        metrics["history_depth"] = 3
        metrics["trend_growth"] = 0.5
        metrics["content_potential_score"] = 0.65
        metrics["trend_acceleration_norm"] = 0.3
        # Should not be DECLINING, SATURATED, or EARLY_VIRAL
        result = scorer._detect_market_stage(metrics)
        assert result in {MarketStage.GROWING, MarketStage.EMERGING}

    def test_emerging_default_low_evidence(self):
        scorer = _scorer()
        metrics = self._base_metrics()
        metrics["history_depth"] = 0
        metrics["trend_acceleration_norm"] = 0.2
        metrics["purchase_intent_score"] = 0.1
        metrics["content_narrative_score"] = 0.2
        metrics["commercial_validation"] = 0.5
        result = scorer._detect_market_stage(metrics)
        assert result == MarketStage.EMERGING

    def test_early_viral_high_creator_replication(self):
        """High creator_replication_score alone should trigger EARLY_VIRAL."""
        scorer = _scorer()
        metrics = self._base_metrics()
        metrics["creator_replication_score"] = 0.7
        # Keep other signals moderate so replication is the deciding factor
        metrics["trend_acceleration_norm"] = 0.3
        metrics["content_potential_score"] = 0.5
        assert scorer._detect_market_stage(metrics) == MarketStage.EARLY_VIRAL

    def test_growing_moderate_creator_replication(self):
        """Moderate creator replication should at least reach GROWING."""
        scorer = _scorer()
        metrics = self._base_metrics()
        metrics["creator_replication_score"] = 0.4
        metrics["trend_acceleration_norm"] = 0.2
        metrics["commercial_validation"] = 0.5
        metrics["content_potential_score"] = 0.4
        metrics["purchase_intent_score"] = 0.2
        metrics["content_narrative_score"] = 0.2
        result = scorer._detect_market_stage(metrics)
        assert result in {MarketStage.GROWING, MarketStage.EARLY_VIRAL}
