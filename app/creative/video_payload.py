"""Video Payload Generator.

Produces structured creative specifications / payloads that downstream
video-creation tools (Remotion, Creatomate, or AI video generators) can
consume to produce the final video asset.

The payload is deterministic — it converts a script and product context
into a machine-readable spec without requiring any external API calls.
The actual video rendering happens when this spec is submitted to a
provider via app/providers/video/.

Public API
----------
generate_payload(script, canonical_name, platform, narrative_archetype) -> VideoPayload
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# Visual style palette per archetype — maps to Remotion/Creatomate theme names
_VISUAL_STYLES: dict[str, dict] = {
    "wellness_ritual": {
        "theme": "calm_natural",
        "color_palette": ["#F5F0E8", "#8DB5A5", "#2D4A3E"],
        "font": "serif",
        "music_style": "ambient_nature",
        "b_roll_keywords": ["morning routine", "nature", "wellness", "meditation"],
    },
    "beauty_ritual": {
        "theme": "clean_luxury",
        "color_palette": ["#FFF5F5", "#E8C4B8", "#8B4B6B"],
        "font": "elegant_sans",
        "music_style": "soft_pop",
        "b_roll_keywords": ["skincare", "glow", "mirror", "bathroom"],
    },
    "kitchen_hack": {
        "theme": "bright_kitchen",
        "color_palette": ["#FFFBE6", "#FF9500", "#1A1A1A"],
        "font": "rounded_bold",
        "music_style": "upbeat_cooking",
        "b_roll_keywords": ["kitchen", "food prep", "cooking", "gadget demo"],
    },
    "novelty_wow": {
        "theme": "dark_neon",
        "color_palette": ["#0D0D0D", "#00F5FF", "#FF00FF"],
        "font": "techy_bold",
        "music_style": "electronic_hype",
        "b_roll_keywords": ["gadget", "tech", "unboxing", "wow reaction"],
    },
    "edc_gear": {
        "theme": "dark_tactical",
        "color_palette": ["#1C1C1C", "#8B7355", "#C0A882"],
        "font": "industrial",
        "music_style": "cinematic_bass",
        "b_roll_keywords": ["edc", "pocket", "everyday carry", "outdoor"],
    },
    "home_optimization": {
        "theme": "clean_minimal",
        "color_palette": ["#FFFFFF", "#F0F0F0", "#2C3E50"],
        "font": "clean_sans",
        "music_style": "satisfying_ambient",
        "b_roll_keywords": ["organized home", "before after", "clean space", "drawer"],
    },
    "productivity_desk": {
        "theme": "focused_dark",
        "color_palette": ["#1A1A2E", "#16213E", "#0F3460"],
        "font": "monospace_clean",
        "music_style": "lofi_focus",
        "b_roll_keywords": ["desk setup", "work from home", "monitor", "keyboard"],
    },
    "ancient_remedies": {
        "theme": "earthy_mystic",
        "color_palette": ["#3D1C02", "#C8956C", "#F5DEB3"],
        "font": "organic_serif",
        "music_style": "tribal_ambient",
        "b_roll_keywords": ["ancient", "herbs", "ritual", "ceremonial"],
    },
}

_DEFAULT_VISUAL_STYLE = {
    "theme": "modern_minimal",
    "color_palette": ["#FFFFFF", "#F5F5F5", "#333333"],
    "font": "clean_sans",
    "music_style": "upbeat_neutral",
    "b_roll_keywords": ["product demo", "lifestyle", "unboxing"],
}

# Total duration budgets by platform (must match script_generator.py durations)
_PLATFORM_DURATIONS: dict[str, float] = {
    "tiktok": 30.0,
    "reels": 35.0,
    "shorts": 30.0,
}


@dataclass
class VideoScene:
    """One rendered scene in the video."""

    scene_index: int
    segment_type: str       # "hook" | "problem" | "demo" | "payoff_cta"
    text: str
    duration_seconds: float
    visual_note: str = ""
    text_overlay: str = ""  # Short on-screen text (if different from voiceover)


@dataclass
class VideoPayload:
    """Structured specification for a video creation tool."""

    product_name: str
    hook_text: str
    platform: str
    narrative_archetype: str | None
    visual_style: dict = field(default_factory=dict)
    scenes: list[VideoScene] = field(default_factory=list)
    total_duration_seconds: float = 30.0
    aspect_ratio: str = "9:16"  # vertical by default (TikTok / Reels / Shorts)
    music_style: str = "upbeat_neutral"
    text_overlays: list[str] = field(default_factory=list)
    recommended_provider: str = "remotion"  # or "creatomate"
    output_format: str = "mp4"
    render_config: dict = field(default_factory=dict)


def generate_payload(
    canonical_name: str,
    hook_text: str,
    platform: str = "tiktok",
    narrative_archetype: str | None = None,
    script_segments: list[dict] | None = None,
) -> VideoPayload:
    """Generate a structured video payload from a product + hook + script.

    Args:
        canonical_name:       Product name (e.g. "jade roller").
        hook_text:            The opening hook line for the video.
        platform:             Target platform ("tiktok" | "reels" | "shorts").
        narrative_archetype:  Niche archetype (drives visual style selection).
        script_segments:      Optional list of segment dicts from generate_script().
                              Each dict should have: segment_type, text, duration_seconds.
                              If not provided, a minimal 1-scene payload is returned.

    Returns:
        VideoPayload with full scene breakdown, visual style, and render config.
    """
    if not canonical_name or not canonical_name.strip():
        raise ValueError("canonical_name must be a non-empty string")

    name = canonical_name.strip()
    plat = platform if platform in _PLATFORM_DURATIONS else "tiktok"
    visual_style = _VISUAL_STYLES.get(narrative_archetype or "", _DEFAULT_VISUAL_STYLE)
    total_duration = _PLATFORM_DURATIONS[plat]

    # Build scenes from script segments (or create a minimal single-scene payload)
    scenes: list[VideoScene] = []
    if script_segments:
        for i, seg in enumerate(script_segments):
            scenes.append(VideoScene(
                scene_index=i,
                segment_type=seg.get("segment_type", "body"),
                text=seg.get("text", ""),
                duration_seconds=float(seg.get("duration_seconds", total_duration / len(script_segments))),
                visual_note=seg.get("visual_note", ""),
                text_overlay=_make_text_overlay(seg.get("text", ""), seg.get("segment_type", "")),
            ))
    else:
        scenes = [VideoScene(
            scene_index=0,
            segment_type="hook",
            text=hook_text,
            duration_seconds=total_duration,
            text_overlay=_make_text_overlay(hook_text, "hook"),
        )]

    text_overlays = [s.text_overlay for s in scenes if s.text_overlay]

    # Render config for Remotion / Creatomate
    render_config = {
        "composition": "ShortFormVideo",
        "product_name": name,
        "platform": plat,
        "theme": visual_style.get("theme", "modern_minimal"),
        "color_palette": visual_style.get("color_palette", ["#FFFFFF", "#333333"]),
        "font": visual_style.get("font", "clean_sans"),
        "total_duration_seconds": total_duration,
        "aspect_ratio": "9:16",
        "fps": 30,
        "scenes": [
            {
                "index": s.scene_index,
                "type": s.segment_type,
                "text": s.text,
                "duration": s.duration_seconds,
                "overlay": s.text_overlay,
            }
            for s in scenes
        ],
    }

    payload = VideoPayload(
        product_name=name,
        hook_text=hook_text,
        platform=plat,
        narrative_archetype=narrative_archetype,
        visual_style=visual_style,
        scenes=scenes,
        total_duration_seconds=total_duration,
        aspect_ratio="9:16",
        music_style=visual_style.get("music_style", "upbeat_neutral"),
        text_overlays=text_overlays,
        recommended_provider="remotion",
        output_format="mp4",
        render_config=render_config,
    )

    logger.debug(
        "video_payload generated name=%r arch=%s platform=%s scenes=%d",
        name, narrative_archetype or "none", plat, len(scenes),
    )
    return payload


def _make_text_overlay(text: str, segment_type: str) -> str:
    """Create a short on-screen text overlay from the segment text."""
    if not text:
        return ""
    if segment_type == "hook":
        # Hook overlays are the full text (short)
        return text[:80]
    if segment_type == "payoff_cta":
        return "Link in bio"
    # For body segments, take the first sentence
    first_sentence = text.split(".")[0].strip()
    return first_sentence[:60] if len(first_sentence) > 60 else first_sentence
