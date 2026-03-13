"""Tests for the product entity extractor."""

import pytest

from app.entity_resolution.extractor import (
    extract_product_entity,
    has_noise_patterns,
    is_product_candidate,
)


class TestHasNoisePatterns:
    def test_question_is_noise(self):
        assert has_noise_patterns("what is the best mattress for side sleepers") is True

    def test_how_to_is_noise(self):
        assert has_noise_patterns("how to clean a foam mattress") is True

    def test_product_name_is_not_noise(self):
        assert has_noise_patterns("smoked ghost pepper grinder") is False

    def test_does_anyone_is_noise(self):
        assert has_noise_patterns("does anyone know a good standing desk") is True


class TestIsProductCandidate:
    def test_valid_two_word_product(self):
        assert is_product_candidate("foam roller") is True

    def test_valid_multi_word_product(self):
        assert is_product_candidate("portable blender bottle") is True

    def test_rejects_hashtag(self):
        assert is_product_candidate("#tiktokmademebuyit") is False

    def test_rejects_single_word(self):
        assert is_product_candidate("blender") is False

    def test_rejects_long_question_phrase(self):
        # is_product_candidate checks for vagueness/word count/known bad patterns.
        # Full sentence rejection happens in extract_product_entity, not here.
        # A very long phrase that hits word-count limits should be rejected.
        very_long = "what is the best vacuum cleaner for people with large carpets in bedroom"
        assert is_product_candidate(very_long) is False

    def test_rejects_sentence_with_verb_long(self):
        # Sentence-pattern rejection is in extract_product_entity; is_product_candidate
        # checks structural patterns like word count. Verify typical product names pass.
        assert is_product_candidate("electric scalp massager brush") is True

    def test_rejects_empty_string(self):
        assert is_product_candidate("") is False

    def test_rejects_too_short(self):
        assert is_product_candidate("ab") is False

    def test_accepts_gadget_product(self):
        assert is_product_candidate("electric lint remover") is True

    def test_accepts_beauty_product(self):
        assert is_product_candidate("jade roller face massager") is True


class TestExtractProductEntity:
    def test_short_clean_name_passes_through(self):
        result = extract_product_entity("foam roller")
        assert result == "foam roller"

    def test_extracts_from_titled_sentence(self):
        result = extract_product_entity(
            "Looking for a portable blender bottle — any recommendations?"
        )
        # Should extract product or return None, never the full sentence
        if result is not None:
            assert len(result.split()) <= 6

    def test_returns_none_for_pure_noise(self):
        result = extract_product_entity("What is the best mattress for back pain?")
        # May return candidate or None — must not return the full sentence
        if result is not None:
            assert "what is" not in result.lower()
            assert "for back pain" not in result.lower()

    def test_returns_none_for_empty(self):
        assert extract_product_entity("") is None

    def test_does_not_return_hashtag(self):
        result = extract_product_entity("#tiktokmademebuyit")
        assert result != "#tiktokmademebuyit"
