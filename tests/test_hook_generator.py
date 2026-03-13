"""Tests for the hook generator."""

import pytest

from app.creative.hook_generator import Hook, generate_hooks


class TestGenerateHooksBasic:
    def test_returns_hooks_list(self):
        hooks = generate_hooks("electric lint remover")
        assert isinstance(hooks, list)
        assert len(hooks) > 0

    def test_all_hooks_are_hook_instances(self):
        hooks = generate_hooks("jade roller face massager")
        for hook in hooks:
            assert isinstance(hook, Hook)

    def test_max_hooks_is_respected(self):
        hooks = generate_hooks("portable blender bottle", max_hooks=3)
        assert len(hooks) <= 3

    def test_max_hooks_one(self):
        hooks = generate_hooks("foam roller", max_hooks=1)
        assert len(hooks) == 1

    def test_max_hooks_default_returns_all_ten(self):
        hooks = generate_hooks("portable neck fan", max_hooks=10)
        assert len(hooks) == 10

    def test_hooks_sorted_by_strength_desc(self):
        hooks = generate_hooks("electric scalp massager", max_hooks=10)
        strengths = [h.estimated_strength for h in hooks]
        assert strengths == sorted(strengths, reverse=True)

    def test_all_styles_distinct_names(self):
        hooks = generate_hooks("smart water bottle", max_hooks=10)
        styles = [h.style for h in hooks]
        # listicle and question should have their own style labels now
        assert "listicle" in styles
        assert "question" in styles

    def test_no_curiosity_duplicate_for_listicle_and_question(self):
        hooks = generate_hooks("infrared sauna blanket", max_hooks=10)
        curiosity_hooks = [h for h in hooks if h.style == "curiosity"]
        # Should be exactly 1 curiosity hook, not 3
        assert len(curiosity_hooks) == 1


class TestGenerateHooksWithArchetype:
    def test_archetype_affects_problem_text(self):
        hooks_wellness = generate_hooks(
            "matcha whisk set",
            narrative_archetype="wellness_ritual",
            max_hooks=10,
        )
        hooks_kitchen = generate_hooks(
            "matcha whisk set",
            narrative_archetype="kitchen_hack",
            max_hooks=10,
        )
        ps_wellness = next(h for h in hooks_wellness if h.style == "problem_solution")
        ps_kitchen = next(h for h in hooks_kitchen if h.style == "problem_solution")
        assert ps_wellness.text != ps_kitchen.text

    def test_warning_hook_is_archetype_aware(self):
        hooks = generate_hooks(
            "gua sha tool",
            narrative_archetype="beauty_ritual",
            max_hooks=10,
        )
        warning = next(h for h in hooks if h.style == "warning")
        assert "expensive serums" in warning.text.lower() or "beauty" in warning.text.lower()

    def test_urgency_hook_is_archetype_aware(self):
        hooks = generate_hooks(
            "portable blender",
            narrative_archetype="kitchen_hack",
            max_hooks=10,
        )
        urgency = next(h for h in hooks if h.style == "urgency")
        assert urgency.text != ""


class TestGenerateHooksStrengthAdjustments:
    def test_early_viral_boosts_strength(self):
        hooks_ev = generate_hooks(
            "led face mask",
            market_stage="early_viral",
            max_hooks=10,
        )
        hooks_base = generate_hooks(
            "led face mask",
            max_hooks=10,
        )
        avg_ev = sum(h.estimated_strength for h in hooks_ev) / len(hooks_ev)
        avg_base = sum(h.estimated_strength for h in hooks_base) / len(hooks_base)
        assert avg_ev > avg_base

    def test_high_purchase_intent_boosts_strength(self):
        hooks_high = generate_hooks("ice roller", purchase_intent=0.8, max_hooks=10)
        hooks_low = generate_hooks("ice roller", purchase_intent=0.0, max_hooks=10)
        avg_high = sum(h.estimated_strength for h in hooks_high) / len(hooks_high)
        avg_low = sum(h.estimated_strength for h in hooks_low) / len(hooks_low)
        assert avg_high > avg_low

    def test_strength_capped_at_one(self):
        hooks = generate_hooks(
            "viral gadget",
            market_stage="early_viral",
            purchase_intent=1.0,
            narrative_score=1.0,
            max_hooks=10,
        )
        for hook in hooks:
            assert hook.estimated_strength <= 1.0


class TestGenerateHooksPlatform:
    def test_tiktok_platform_set_on_hooks(self):
        hooks = generate_hooks("portable charger", platform="tiktok", max_hooks=3)
        for hook in hooks:
            assert hook.target_platform == "tiktok"

    def test_reels_platform_set_on_hooks(self):
        hooks = generate_hooks("portable charger", platform="reels", max_hooks=3)
        for hook in hooks:
            assert hook.target_platform == "reels"


class TestGenerateHooksValidation:
    def test_empty_name_raises_value_error(self):
        with pytest.raises(ValueError, match="canonical_name"):
            generate_hooks("")

    def test_blank_name_raises_value_error(self):
        with pytest.raises(ValueError, match="canonical_name"):
            generate_hooks("   ")

    def test_missing_archetype_still_works(self):
        hooks = generate_hooks("electric wine opener", narrative_archetype=None, max_hooks=5)
        assert len(hooks) == 5
