"""Hook Generator — Creative Layer.

Generates short-form content hooks for a selected media opportunity.
Each hook is a punchy opening line suitable for TikTok, Reels, or Shorts.

Hook styles:
  - curiosity:        "You won't believe what this [product] can do"
  - problem_solution: "Struggling with [problem]? This [product] fixes it"
  - ritual:           "My morning [archetype] ritual starts with this"
  - identity:         "If you're a [niche] person, you need this"
  - warning:          "Stop buying [generic] until you've seen this"
  - transformation:   "Before vs after using this [product]"
  - social_proof:     "TikTok made me buy this [product] and honestly..."
  - listicle:         "3 reasons this [product] is worth every penny"
  - question:         "Have you tried a [product] yet? Here's why you should"
  - urgency:          "This [product] keeps selling out — here's why"

Public API
----------
generate_hooks(
    canonical_name, narrative_archetype, market_stage,
    purchase_intent, narrative_score, max_hooks, platform
) -> list[Hook]
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Literal

logger = logging.getLogger(__name__)

Platform = Literal["tiktok", "reels", "shorts"]


@dataclass
class Hook:
    """A single content hook for a media opportunity."""

    style: str
    text: str
    target_platform: str = "tiktok"
    estimated_strength: float = 0.5


# Maps archetype labels to human-friendly niche descriptors
_NICHE_LABELS: dict[str, str] = {
    "wellness_ritual": "wellness",
    "ancient_remedies": "holistic health",
    "kitchen_hack": "kitchen",
    "beauty_ritual": "beauty",
    "edc_gear": "EDC",
    "home_optimization": "home organization",
    "productivity_desk": "productivity",
    "novelty_wow": "gadget",
}

# Maps archetype labels to related "problem" framing
_PROBLEM_FRAMES: dict[str, str] = {
    "wellness_ritual": "feeling drained and sluggish",
    "ancient_remedies": "relying on synthetic products",
    "kitchen_hack": "wasting time in the kitchen",
    "beauty_ritual": "spending too much on skincare that doesn't work",
    "edc_gear": "not being prepared for anything",
    "home_optimization": "living in a cluttered mess",
    "productivity_desk": "being distracted at your desk all day",
    "novelty_wow": "buying the same boring stuff everyone has",
}

# Maps archetype to ritual/identity language
_RITUAL_FRAMES: dict[str, str] = {
    "wellness_ritual": "morning wellness routine",
    "ancient_remedies": "daily healing ritual",
    "kitchen_hack": "meal prep session",
    "beauty_ritual": "skincare routine",
    "edc_gear": "everyday carry setup",
    "home_optimization": "Sunday reset",
    "productivity_desk": "desk setup",
    "novelty_wow": "unboxing moment",
}

# Archetype-aware warning text: what are they wasting money on?
_WARNING_FRAMES: dict[str, str] = {
    "wellness_ritual": "cheap supplements",
    "ancient_remedies": "over-the-counter treatments",
    "kitchen_hack": "overpriced kitchen gadgets",
    "beauty_ritual": "expensive serums that don't work",
    "edc_gear": "bulky multi-tools you never use",
    "home_optimization": "generic storage solutions",
    "productivity_desk": "distracting setups that kill your focus",
    "novelty_wow": "boring products with no wow factor",
}

# Archetype-aware urgency context: what makes this scarce?
_URGENCY_FRAMES: dict[str, str] = {
    "wellness_ritual": "keeps selling out every time it restocks",
    "ancient_remedies": "is almost impossible to find right now",
    "kitchen_hack": "went from 500 to 50,000 orders in a week",
    "beauty_ritual": "is backordered everywhere — here's why",
    "edc_gear": "dropped and sold out in 48 hours",
    "home_optimization": "has a 3-week waitlist right now",
    "productivity_desk": "is only available in limited quantities",
    "novelty_wow": "keeps going viral and selling out instantly",
}


def _short(text: str) -> str:
    """Trim punctuation for punchier TikTok variants."""
    return text.rstrip(".")


def _make_curiosity_hook(name: str, archetype: str | None, platform: str) -> Hook:
    niche = _NICHE_LABELS.get(archetype or "", "")
    if niche:
        text = f"This {niche} product is going viral for a reason — {name}"
    else:
        text = f"Why is everyone suddenly buying a {name}?"
    if platform == "tiktok":
        text = _short(text)
    return Hook(style="curiosity", text=text, target_platform=platform, estimated_strength=0.7)


def _make_problem_solution_hook(name: str, archetype: str | None, platform: str) -> Hook:
    problem = _PROBLEM_FRAMES.get(archetype or "", "wasting money on stuff that doesn't work")
    text = f"If you're tired of {problem}, you need this {name}"
    if platform == "tiktok":
        text = _short(text)
    return Hook(
        style="problem_solution", text=text, target_platform=platform, estimated_strength=0.75
    )


def _make_ritual_hook(name: str, archetype: str | None, platform: str) -> Hook:
    ritual = _RITUAL_FRAMES.get(archetype or "", "daily routine")
    text = f"This {name} completely changed my {ritual}"
    return Hook(style="ritual", text=text, target_platform=platform, estimated_strength=0.65)


def _make_identity_hook(name: str, archetype: str | None, platform: str) -> Hook:
    niche = _NICHE_LABELS.get(archetype or "", "smart shopper")
    text = f"If you're into {niche}, you NEED this {name} in your life"
    return Hook(style="identity", text=text, target_platform=platform, estimated_strength=0.6)


def _make_warning_hook(name: str, archetype: str | None, platform: str) -> Hook:
    generic = _WARNING_FRAMES.get(archetype or "", "generic alternatives")
    if platform == "tiktok":
        text = f"Stop buying {generic} — this {name} does it better"
    else:
        text = f"Before you spend another dollar on {generic}, watch this. {name} exists."
    return Hook(style="warning", text=text, target_platform=platform, estimated_strength=0.7)


def _make_transformation_hook(name: str, archetype: str | None, platform: str) -> Hook:
    text = f"Before vs. after using this {name} — the difference is insane"
    if platform == "tiktok":
        text = f"Before vs after: this {name} changed everything"
    return Hook(
        style="transformation", text=text, target_platform=platform, estimated_strength=0.65
    )


def _make_social_proof_hook(name: str, archetype: str | None, platform: str) -> Hook:
    text = f"TikTok made me buy this {name} and honestly? No regrets"
    return Hook(style="social_proof", text=text, target_platform=platform, estimated_strength=0.8)


def _make_question_hook(name: str, archetype: str | None, platform: str) -> Hook:
    niche = _NICHE_LABELS.get(archetype or "", "")
    if niche:
        text = f"Is this {name} the best {niche} buy of 2026?"
    else:
        text = f"Have you tried a {name} yet? Here's why you should"
    return Hook(style="question", text=text, target_platform=platform, estimated_strength=0.55)


def _make_listicle_hook(name: str, archetype: str | None, platform: str) -> Hook:
    text = f"3 reasons this {name} is worth every penny"
    if platform == "reels":
        text = f"Here are 3 reasons the {name} is going viral right now"
    return Hook(style="listicle", text=text, target_platform=platform, estimated_strength=0.6)


def _make_urgency_hook(name: str, archetype: str | None, platform: str) -> Hook:
    context = _URGENCY_FRAMES.get(archetype or "", "keeps selling out — here's why")
    text = f"This {name} {context}"
    if platform == "tiktok":
        text = f"This {name} {context} 👀"
    return Hook(style="urgency", text=text, target_platform=platform, estimated_strength=0.65)


_ALL_GENERATORS = [
    _make_social_proof_hook,
    _make_problem_solution_hook,
    _make_curiosity_hook,
    _make_warning_hook,
    _make_transformation_hook,
    _make_ritual_hook,
    _make_identity_hook,
    _make_question_hook,
    _make_listicle_hook,
    _make_urgency_hook,
]


def generate_hooks(
    canonical_name: str,
    narrative_archetype: str | None = None,
    market_stage: str | None = None,
    purchase_intent: float = 0.0,
    narrative_score: float = 0.0,
    max_hooks: int = 10,
    platform: Platform = "tiktok",
) -> list[Hook]:
    """Generate content hooks for a product opportunity.

    Args:
        canonical_name:      Clean product name (e.g. "smoked ghost pepper grinder")
        narrative_archetype: Best-fit niche label from narrative scorer
        market_stage:        Lifecycle stage (e.g. "early_viral", "growing")
        purchase_intent:     Purchase intent score [0, 1]
        narrative_score:     Narrative fit score [0, 1]
        max_hooks:           Maximum hooks to return (applied after sorting)
        platform:            Target platform ("tiktok", "reels", "shorts")

    Returns:
        List of Hook objects, sorted by estimated_strength descending, capped at max_hooks.

    Raises:
        ValueError: If canonical_name is empty or blank.
    """
    if not canonical_name or not canonical_name.strip():
        raise ValueError("canonical_name must be a non-empty string")

    canonical_name = canonical_name.strip()
    hooks: list[Hook] = []

    for gen_fn in _ALL_GENERATORS:
        hook = gen_fn(canonical_name, narrative_archetype, platform)
        hooks.append(hook)

    # Adjust strengths based on opportunity quality signals
    for hook in hooks:
        if purchase_intent >= 0.3:
            hook.estimated_strength = min(hook.estimated_strength + 0.05, 1.0)
        if narrative_score >= 0.5:
            hook.estimated_strength = min(hook.estimated_strength + 0.05, 1.0)
        if market_stage == "early_viral":
            hook.estimated_strength = min(hook.estimated_strength + 0.10, 1.0)

    hooks.sort(key=lambda h: h.estimated_strength, reverse=True)
    hooks = hooks[:max_hooks]

    if not narrative_archetype:
        logger.debug(
            "No narrative_archetype for '%s' — hooks use generic framing",
            canonical_name,
        )

    logger.info(
        "Generated %d hooks for '%s' (archetype=%s, stage=%s, platform=%s)",
        len(hooks), canonical_name, narrative_archetype, market_stage, platform,
    )
    return hooks
