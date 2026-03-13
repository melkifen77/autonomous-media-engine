"""Tests for the script generator."""

from __future__ import annotations

import pytest

from app.creative.script_generator import Script, ScriptSegment, generate_script


class TestGenerateScript:
    def test_returns_script_object(self):
        script = generate_script("jade roller")
        assert isinstance(script, Script)

    def test_has_four_segments(self):
        script = generate_script("jade roller", narrative_archetype="beauty_ritual")
        assert len(script.segments) == 4

    def test_segment_types(self):
        script = generate_script("jade roller")
        types = [s.segment_type for s in script.segments]
        assert types == ["hook", "problem", "demo", "payoff_cta"]

    def test_total_duration_tiktok(self):
        script = generate_script("jade roller", platform="tiktok")
        # tiktok: 5 + 6 + 12 + 7 = 30s
        assert script.total_duration_seconds == pytest.approx(30.0)

    def test_total_duration_reels(self):
        script = generate_script("jade roller", platform="reels")
        # reels: 5 + 8 + 14 + 8 = 35s
        assert script.total_duration_seconds == pytest.approx(35.0)

    def test_total_duration_shorts(self):
        script = generate_script("jade roller", platform="shorts")
        # shorts: 5 + 6 + 12 + 7 = 30s
        assert script.total_duration_seconds == pytest.approx(30.0)

    def test_product_name_in_script(self):
        script = generate_script("air fryer", narrative_archetype="kitchen_hack")
        all_text = " ".join(s.text for s in script.segments)
        assert "air fryer" in all_text.lower()

    def test_hook_text_used_when_provided(self):
        hook = "You won't believe what this does to your skin"
        script = generate_script("ice roller", hook_text=hook)
        assert script.hook_text == hook
        assert script.segments[0].text == hook

    def test_default_hook_when_not_provided(self):
        script = generate_script("ice roller", hook_text="")
        assert script.segments[0].text != ""
        assert len(script.segments[0].text) > 10

    def test_archetype_aware_problem_text(self):
        beauty_script = generate_script("jade roller", narrative_archetype="beauty_ritual")
        kitchen_script = generate_script("air fryer", narrative_archetype="kitchen_hack")
        # Different archetypes should produce different problem frames
        assert beauty_script.segments[1].text != kitchen_script.segments[1].text

    def test_platform_stored_correctly(self):
        for platform in ("tiktok", "reels", "shorts"):
            script = generate_script("jade roller", platform=platform)
            assert script.platform == platform

    def test_canonical_name_stored(self):
        script = generate_script("magnetic wallet")
        assert script.canonical_name == "magnetic wallet"

    def test_archetype_stored(self):
        script = generate_script("jade roller", narrative_archetype="beauty_ritual")
        assert script.narrative_archetype == "beauty_ritual"

    def test_high_purchase_intent_urgent_cta(self):
        script_high = generate_script("jade roller", purchase_intent=0.8)
        script_low = generate_script("jade roller", purchase_intent=0.0)
        # High intent should have different CTA text (more urgent)
        assert script_high.segments[3].text != script_low.segments[3].text

    def test_empty_canonical_name_raises(self):
        with pytest.raises(ValueError, match="canonical_name"):
            generate_script("")

    def test_blank_canonical_name_raises(self):
        with pytest.raises(ValueError, match="canonical_name"):
            generate_script("   ")

    def test_all_segments_have_visual_notes(self):
        script = generate_script("gua sha", narrative_archetype="wellness_ritual")
        for seg in script.segments:
            assert seg.visual_note, f"Segment {seg.segment_type} missing visual_note"

    def test_all_segments_have_positive_duration(self):
        script = generate_script("gua sha")
        for seg in script.segments:
            assert seg.duration_seconds > 0

    def test_no_archetype_uses_defaults(self):
        script = generate_script("mystery product", narrative_archetype=None)
        assert len(script.segments) == 4
        assert script.total_duration_seconds > 0

    def test_segment_text_not_empty(self):
        script = generate_script("titanium spork", narrative_archetype="edc_gear")
        for seg in script.segments:
            assert seg.text.strip(), f"Segment {seg.segment_type} has empty text"

    def test_unknown_archetype_uses_defaults(self):
        script = generate_script("some product", narrative_archetype="unknown_archetype")
        assert len(script.segments) == 4

    def test_platform_variations_differ(self):
        tiktok_script = generate_script("air fryer", platform="tiktok")
        reels_script = generate_script("air fryer", platform="reels")
        # Duration should differ between platforms
        assert tiktok_script.total_duration_seconds != reels_script.total_duration_seconds
