"""Tests for the phrase-aware narrative scorer."""

from __future__ import annotations

import pytest

from app.scoring.narrative_scorer import score_narrative


class TestPhraseMatching:
    def test_gua_sha_detects_wellness_ritual(self):
        result = score_narrative("gua sha")
        assert result["narrative_archetype"] == "wellness_ritual"

    def test_jade_roller_detects_beauty_ritual(self):
        result = score_narrative("jade roller")
        assert result["narrative_archetype"] == "beauty_ritual"

    def test_air_fryer_detects_kitchen_hack(self):
        result = score_narrative("air fryer")
        assert result["narrative_archetype"] == "kitchen_hack"

    def test_led_face_mask_detects_beauty_ritual(self):
        result = score_narrative("led face mask")
        assert result["narrative_archetype"] == "beauty_ritual"

    def test_cold_plunge_detects_wellness_ritual(self):
        result = score_narrative("cold plunge")
        assert result["narrative_archetype"] == "wellness_ritual"

    def test_titanium_spork_detects_edc_gear(self):
        result = score_narrative("titanium spork")
        assert result["narrative_archetype"] == "edc_gear"

    def test_lazy_susan_detects_home_optimization(self):
        result = score_narrative("lazy susan")
        assert result["narrative_archetype"] == "home_optimization"

    def test_phrase_match_boosts_score(self):
        # "air fryer" should get a higher score than "fryer" alone (token match)
        phrase_result = score_narrative("air fryer")
        token_result = score_narrative("fryer")
        assert phrase_result["content_narrative_score"] >= token_result["content_narrative_score"]

    def test_phrase_match_boosts_viability(self):
        # Phrase-matched products should have higher viability than unknown products
        phrase_result = score_narrative("jade roller")
        unknown_result = score_narrative("mysterious thing")
        assert phrase_result["dropship_viability"] > unknown_result["dropship_viability"]


class TestTokenMatching:
    def test_generic_kitchen_keyword_matched(self):
        result = score_narrative("silicone spatula set")
        # "silicone" is a kitchen_hack token
        assert result["narrative_archetype"] is not None

    def test_dampener_reduces_score(self):
        result = score_narrative("disposable gloves")
        assert result["content_narrative_score"] < 0.3

    def test_unknown_product_gets_base_score(self):
        result = score_narrative("random item")
        assert result["content_narrative_score"] == pytest.approx(0.10)
        assert result["narrative_archetype"] is None

    def test_score_in_range(self):
        for name in ["air fryer", "jade roller", "gua sha", "cable organizer", "random thing"]:
            result = score_narrative(name)
            assert 0.0 <= result["content_narrative_score"] <= 1.0
            assert 0.0 <= result["dropship_viability"] <= 1.0


class TestDropshipViability:
    def test_air_fryer_high_viability(self):
        result = score_narrative("mini air fryer")
        assert result["dropship_viability"] >= 0.40

    def test_software_low_viability(self):
        result = score_narrative("software subscription plan")
        assert result["dropship_viability"] < 0.20

    def test_mattress_low_viability(self):
        result = score_narrative("mattress topper")
        assert result["dropship_viability"] < 0.30
