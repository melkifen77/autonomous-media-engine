"""Product quality qualification.

Scores each canonical product name on three axes:
  - entity_confidence:       how likely this is a real product entity
  - content_potential_score:  how suitable for viral short-form content
  - evergreen_penalty:        penalty for boring commodity / catalog staples
"""

from __future__ import annotations

from app.entity_resolution.extractor import PRODUCT_SIGNAL_WORDS

HIGH_CONTENT_POTENTIAL_WORDS = frozenset({
    "roller", "diffuser", "organizer", "gadget", "launcher", "holder",
    "sprayer", "mount", "tripod", "light", "lamp", "massager",
    "steamer", "warmer", "humidifier", "purifier", "projector",
    "cutter", "peeler", "sharpener", "sealer", "grinder", "mixer",
    "fryer", "maker", "opener", "shaker", "drone", "tracker",
    "tumbler", "cleaner", "dispenser", "brush", "device",
    "earbuds", "speaker", "camera", "watch", "scale",
})

MEDIUM_CONTENT_POTENTIAL_WORDS = frozenset({
    "bottle", "bag", "case", "stand", "kit", "pad", "mat",
    "tray", "rack", "hook", "mug", "box", "plug", "adapter",
    "charger", "tool", "blender", "timer", "thermometer",
})

EVERGREEN_COMMODITY_WORDS = frozenset({
    "filter", "filters", "gloves", "sheets", "bedsheets", "bedsheet",
    "paper", "towel", "towels", "battery", "batteries", "bulb", "bulbs",
    "cable", "cables", "cord", "cords", "tape", "tapes",
    "sponge", "sponges", "trash", "garbage", "liner", "liners",
    "detergent", "soap", "wipes", "tissue", "tissues",
    "bag", "bags",
    "disposable", "replacement", "refill", "refills",
    "cover", "covers", "protector", "protectors",
    "stick", "sticks",
    # bedding / generic home
    "pillow", "pillows", "mattress", "topper", "bedding",
    "inserts", "foundation", "duvet", "comforter",
    # generic electronics (saturated categories, not dropshippable)
    "headphones", "earbuds", "earphones", "earphone",
    "charger", "surge",
})

EVERGREEN_PRODUCT_PHRASES = frozenset({
    "air filter", "water filter", "coffee filter",
    "disposable gloves", "bed sheets", "power strip",
    "fire tv stick", "trash bags", "garbage bags",
    "paper towels", "toilet paper",
    "extension cord", "hdmi cable", "usb cable",
    "light bulb", "aa batteries", "aaa batteries",
    # bedding
    "noise cancelling headphones", "bluetooth headphones",
    "wireless earbuds", "mattress topper", "pillow cases",
    "pillow inserts", "mattress foundation", "mattress protector",
    "down alternative pillow", "fluffy pillow", "silk pillow",
    "bedding pillow", "queen size mattress",
})


def qualify_product(name: str) -> dict:
    """Score a canonical product name on quality axes.

    Returns a dict with:
      - entity_confidence (float, 0-1)
      - content_potential_score (float, 0-1)
      - evergreen_penalty (float, 0-1)
    """
    lower = name.lower()
    tokens = set(lower.split())

    entity_confidence = _compute_entity_confidence(tokens)
    content_potential_score = _compute_content_potential(tokens)
    evergreen_penalty = _compute_evergreen_penalty(lower, tokens)

    return {
        "entity_confidence": round(entity_confidence, 4),
        "content_potential_score": round(content_potential_score, 4),
        "evergreen_penalty": round(evergreen_penalty, 4),
    }


def _compute_entity_confidence(tokens: set[str]) -> float:
    if tokens & PRODUCT_SIGNAL_WORDS:
        return 0.9
    if tokens & HIGH_CONTENT_POTENTIAL_WORDS:
        return 0.85
    if tokens & MEDIUM_CONTENT_POTENTIAL_WORDS:
        return 0.7
    return 0.5


def _compute_content_potential(tokens: set[str]) -> float:
    if tokens & HIGH_CONTENT_POTENTIAL_WORDS:
        return 0.9
    if tokens & MEDIUM_CONTENT_POTENTIAL_WORDS:
        return 0.6
    if tokens & PRODUCT_SIGNAL_WORDS:
        return 0.5
    return 0.3


def _compute_evergreen_penalty(name: str, tokens: set[str]) -> float:
    """Higher values = more evergreen / less interesting for content."""
    if name in EVERGREEN_PRODUCT_PHRASES:
        return 0.7

    overlap = tokens & EVERGREEN_COMMODITY_WORDS
    if overlap:
        if "disposable" in tokens or "replacement" in tokens or "refill" in tokens:
            return 0.7
        return 0.5

    return 0.0
