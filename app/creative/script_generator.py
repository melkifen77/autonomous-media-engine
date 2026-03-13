"""Script Generator — Deterministic Short-Form Video Script Engine.

Converts a product opportunity + hook into a structured 4-segment video
script optimised for TikTok / Reels / YouTube Shorts.

Script structure (seconds budget varies by platform):
    1. hook          — re-states the opening hook with a visual anchor (5 s)
    2. problem       — the pain point or gap the product solves (6–8 s)
    3. demonstration — what the product does / why it works (10–14 s)
    4. payoff_cta    — outcome + call-to-action (7–9 s)

The generator is fully deterministic: same inputs → same output, no
LLM calls, no randomness. Archetype-specific frames are used to produce
content-appropriate copy for each niche.

Public API
----------
generate_script(canonical_name, narrative_archetype, hook_text,
                platform, purchase_intent) -> Script
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Literal

logger = logging.getLogger(__name__)

Platform = Literal["tiktok", "reels", "shorts"]

# ------------------------------------------------------------------
# Duration budgets by platform (seconds per segment)
# ------------------------------------------------------------------

_DURATIONS: dict[str, dict[str, float]] = {
    "tiktok": {"hook": 5.0, "problem": 6.0, "demo": 12.0, "payoff_cta": 7.0},
    "reels":  {"hook": 5.0, "problem": 8.0, "demo": 14.0, "payoff_cta": 8.0},
    "shorts": {"hook": 5.0, "problem": 6.0, "demo": 12.0, "payoff_cta": 7.0},
}

# ------------------------------------------------------------------
# Archetype-specific problem frames
# Describes the pain/gap the product addresses.
# ------------------------------------------------------------------

_PROBLEM_FRAMES: dict[str, str] = {
    "wellness_ritual":   "Most people are missing one simple daily habit that makes everything else work better.",
    "beauty_ritual":     "You could be spending $100+ on skincare that can't fully absorb — and wasting every drop.",
    "kitchen_hack":      "Meal prep takes forever because most kitchen tools were designed for professional chefs, not real people.",
    "novelty_wow":       "Your space looks boring because nobody has shown you the one thing that completely transforms it.",
    "edc_gear":          "The cheap tools in your pocket will fail you at the exact moment you need them most.",
    "home_optimization": "You're losing hours every week to clutter and chaos that one organiser can completely eliminate.",
    "productivity_desk": "Your desk setup is secretly tanking your focus — and you don't even realise it yet.",
    "ancient_remedies":  "Modern medicine skipped over 5,000 years of remedies that actually work.",
}

_DEFAULT_PROBLEM = "Most people don't realise there's a much better way to do this."

# ------------------------------------------------------------------
# Archetype-specific demonstration frames
# Describes what the product does, framed as a revelation.
# ------------------------------------------------------------------

_DEMO_FRAMES: dict[str, dict[str, str]] = {
    "wellness_ritual": {
        "tiktok": "This {name} takes 60 seconds and completely changes how your body feels for the rest of the day. No gimmicks — just the compound effect of one good habit.",
        "reels":  "Here's how the {name} works: a simple 60-second ritual that stacks with everything else in your routine. The results are subtle at first, then unmistakable.",
        "shorts": "This {name} takes 60 seconds and your body will thank you by evening. Here's exactly how to use it.",
    },
    "beauty_ritual": {
        "tiktok": "The {name} preps your skin so everything else absorbs 3× better. Two minutes, done.",
        "reels":  "The {name} does two things: it preps your skin barrier AND boosts absorption. Dermatologists actually recommend this. Watch the before and after.",
        "shorts": "The {name}: two minutes in the morning and your skin will look completely different in a week.",
    },
    "kitchen_hack": {
        "tiktok": "The {name} does in 30 seconds what takes most people 10 minutes. Watch this.",
        "reels":  "Let me show you exactly how the {name} works. This one gadget replaced three tools in my kitchen.",
        "shorts": "The {name}: watch how fast this is. You'll never do it the old way again.",
    },
    "novelty_wow": {
        "tiktok": "The {name} does something your eyes literally cannot believe the first time you see it. I'm not exaggerating.",
        "reels":  "Let me show you the {name} in action. This is one of those products where you just have to see it to understand why everyone's ordering it.",
        "shorts": "This is the {name}. Watch what it does.",
    },
    "edc_gear": {
        "tiktok": "The {name} is built from {material} and designed for one thing: to not let you down. It fits in your pocket and handles everything.",
        "reels":  "The {name} — I've been carrying this for months. Here's why it's the last one you'll ever need to buy.",
        "shorts": "This {name} does everything. Built to last. Here's what it can do.",
    },
    "home_optimization": {
        "tiktok": "The {name} transforms dead space into usable space in literally 30 seconds. Look at this.",
        "reels":  "Here's the before. Here's the after with the {name}. The difference is insane and it took less than five minutes.",
        "shorts": "The {name}: before and after. Five minutes of setup. You'll wonder why you waited.",
    },
    "productivity_desk": {
        "tiktok": "The {name} eliminates the one thing that kills your focus before you even start working.",
        "reels":  "I switched to the {name} three months ago. Here's what changed in my daily output.",
        "shorts": "The {name}: this is why your current setup is costing you two hours a day.",
    },
    "ancient_remedies": {
        "tiktok": "People have been using {name} for centuries. Modern science just proved why it works.",
        "reels":  "The {name} is a practice that predates modern medicine by 3,000 years. Here's the science behind it.",
        "shorts": "The {name}: ancient ritual, modern results. Here's how.",
    },
}

_DEFAULT_DEMO: dict[str, str] = {
    "tiktok": "The {name} solves this in the most satisfying way. Let me show you.",
    "reels":  "Here's exactly how the {name} works and why it's becoming everyone's new obsession.",
    "shorts": "The {name}: watch this.",
}

# ------------------------------------------------------------------
# Archetype-specific CTA frames
# ------------------------------------------------------------------

_CTA_FRAMES: dict[str, dict[str, str]] = {
    "wellness_ritual": {
        "tiktok": "Link in bio — this keeps selling out because it actually works. Grab it before it's gone again.",
        "reels":  "I'll link it below. Fair warning — it restocks and sells out fast. Consistent daily habits start here.",
        "shorts": "Link in description. It keeps selling out. You've been warned.",
    },
    "beauty_ritual": {
        "tiktok": "Link in bio — your skin will thank you in a week. Grab it while it's still in stock.",
        "reels":  "I linked everything below. Start with the {name} first — it makes everything else in your routine work harder.",
        "shorts": "Link in description. Your skin. One week. That's all it takes.",
    },
    "kitchen_hack": {
        "tiktok": "Link in bio — under $30, ships in two days. Your future self will thank you every Sunday.",
        "reels":  "Linked below. This is one of those things where once you have it, you'll be buying one for everyone you know.",
        "shorts": "Link in description. Under $30. Game over for boring meal prep.",
    },
    "novelty_wow": {
        "tiktok": "Link in bio — this one keeps blowing up for a reason. Get yours before it's everywhere.",
        "reels":  "Linked below. These sell out faster than they restock. I'd move quickly.",
        "shorts": "Link in description. It's going to be everywhere by next month.",
    },
    "edc_gear": {
        "tiktok": "Link in bio — built to last, priced like it should cost more. This one's worth it.",
        "reels":  "Linked below. This is the kind of gear you buy once and never replace.",
        "shorts": "Link in description. Buy it once. Keep it forever.",
    },
    "home_optimization": {
        "tiktok": "Link in bio — under $25 and your space will never look the same. Huge win.",
        "reels":  "Linked below. I did my entire home in a weekend. Best decision.",
        "shorts": "Link in description. Weekend project. Permanent results.",
    },
    "productivity_desk": {
        "tiktok": "Link in bio — you're going to wonder how you worked without this. Seriously.",
        "reels":  "Linked below. Set it up once, focus better every single day after.",
        "shorts": "Link in description. Setup takes five minutes. Payoff is permanent.",
    },
    "ancient_remedies": {
        "tiktok": "Link in bio — this is one of those practices that compounds over time. Start now.",
        "reels":  "Linked below. Ancient wisdom, modern results. Start the ritual.",
        "shorts": "Link in description. Start the practice. Feel the difference.",
    },
}

_DEFAULT_CTA: dict[str, str] = {
    "tiktok": "Link in bio — it keeps selling out for a reason.",
    "reels":  "I'll link it below. This one is genuinely worth it.",
    "shorts": "Link in description. Trust the process.",
}

# ------------------------------------------------------------------
# Visual direction notes per segment type
# ------------------------------------------------------------------

_VISUAL_NOTES: dict[str, str] = {
    "hook":       "Open on product close-up or hands-on reveal. No talking head.",
    "problem":    "Cut to relatable situation (messy drawer, tired face, boring space). Text overlay optional.",
    "demo":       "Show product in action — slow motion or split-screen before/after preferred.",
    "payoff_cta": "Final product shot with on-screen text. Soft background music fade. Link prompt visible.",
}


@dataclass
class ScriptSegment:
    """One segment of a video script."""

    segment_type: str  # "hook", "problem", "demo", "payoff_cta"
    text: str
    duration_seconds: float = 3.0
    visual_note: str = ""


@dataclass
class Script:
    """A complete short-form video script."""

    hook_text: str
    segments: list[ScriptSegment] = field(default_factory=list)
    total_duration_seconds: float = 0.0
    platform: str = "tiktok"
    canonical_name: str = ""
    narrative_archetype: str | None = None


def generate_script(
    canonical_name: str,
    narrative_archetype: str | None = None,
    hook_text: str = "",
    platform: Platform = "tiktok",
    purchase_intent: float = 0.0,
) -> Script:
    """Generate a deterministic 4-segment video script.

    Args:
        canonical_name:      Canonical product name (e.g. "jade roller").
        narrative_archetype: Niche archetype (e.g. "beauty_ritual") or None.
        hook_text:           The opening hook line. If empty, a default is used.
        platform:            Target platform ("tiktok" | "reels" | "shorts").
        purchase_intent:     Cluster purchase intent score [0, 1]. High scores
                             get a more direct CTA framing.

    Returns:
        A Script with 4 ScriptSegments and total_duration_seconds.
    """
    if not canonical_name or not canonical_name.strip():
        raise ValueError("canonical_name must be a non-empty string")

    name = canonical_name.strip()
    arch = narrative_archetype or ""
    plat = platform if platform in _DURATIONS else "tiktok"
    durations = _DURATIONS[plat]

    # Substitute product name into templates
    def _fill(template: str) -> str:
        return template.replace("{name}", name).replace("{material}", "premium materials")

    # --- Segment 1: Hook ---
    hook_line = hook_text.strip() if hook_text.strip() else f"Nobody is talking about the {name} — and that's exactly why you need to."
    hook_seg = ScriptSegment(
        segment_type="hook",
        text=hook_line,
        duration_seconds=durations["hook"],
        visual_note=_VISUAL_NOTES["hook"],
    )

    # --- Segment 2: Problem ---
    problem_text = _PROBLEM_FRAMES.get(arch, _DEFAULT_PROBLEM)
    problem_seg = ScriptSegment(
        segment_type="problem",
        text=_fill(problem_text),
        duration_seconds=durations["problem"],
        visual_note=_VISUAL_NOTES["problem"],
    )

    # --- Segment 3: Demonstration ---
    demo_by_platform = _DEMO_FRAMES.get(arch, _DEFAULT_DEMO)
    demo_template = demo_by_platform.get(plat, demo_by_platform.get("tiktok", ""))
    if not demo_template:
        demo_template = _DEFAULT_DEMO.get(plat, _DEFAULT_DEMO["tiktok"])
    demo_seg = ScriptSegment(
        segment_type="demo",
        text=_fill(demo_template),
        duration_seconds=durations["demo"],
        visual_note=_VISUAL_NOTES["demo"],
    )

    # --- Segment 4: Payoff + CTA ---
    # High purchase intent gets a more direct / urgent CTA
    if purchase_intent >= 0.5:
        cta_text = f"People are ordering this right now. Link in bio — the {name} is exactly what you need."
    else:
        cta_by_platform = _CTA_FRAMES.get(arch, _DEFAULT_CTA)
        cta_template = cta_by_platform.get(plat, cta_by_platform.get("tiktok", ""))
        if not cta_template:
            cta_template = _DEFAULT_CTA.get(plat, _DEFAULT_CTA["tiktok"])
        cta_text = _fill(cta_template)

    cta_seg = ScriptSegment(
        segment_type="payoff_cta",
        text=cta_text,
        duration_seconds=durations["payoff_cta"],
        visual_note=_VISUAL_NOTES["payoff_cta"],
    )

    segments = [hook_seg, problem_seg, demo_seg, cta_seg]
    total_duration = sum(s.duration_seconds for s in segments)

    script = Script(
        hook_text=hook_line,
        segments=segments,
        total_duration_seconds=total_duration,
        platform=plat,
        canonical_name=name,
        narrative_archetype=narrative_archetype,
    )

    logger.debug(
        "script generated name=%r arch=%s platform=%s duration=%.0fs",
        name, arch or "none", plat, total_duration,
    )
    return script
