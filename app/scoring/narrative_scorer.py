"""Narrative / niche-fit + dropship-viability scoring.

Determines how well a product can support a content identity or
audience niche AND whether it is practically sourceable for social
media affiliate / dropshipping businesses.

Scoring uses two complementary methods:

1. **Token matching** — single-keyword overlap against archetype keyword sets
2. **Phrase matching** — exact multi-word phrases (e.g. "gua sha", "air fryer")
   that are highly diagnostic of a niche. A phrase match is a much stronger
   signal than individual token overlap and gets a significant boost.

Scoring is purely deterministic — no DB access, no LLM calls.

Public API
----------
score_narrative(canonical_name: str) -> dict
    Returns::

        {
            "content_narrative_score": float,   # [0, 1]
            "narrative_archetype": str | None,
            "dropship_viability": float,        # [0, 1]
        }
"""

from __future__ import annotations

# ------------------------------------------------------------------
# Archetype keyword sets (single tokens)
# ------------------------------------------------------------------

ARCHETYPES: dict[str, frozenset[str]] = {
    "wellness_ritual": frozenset({
        "copper", "collagen", "jade", "mushroom", "adaptogen",
        "ashwagandha", "probiotic", "infrared", "sauna", "grounding",
        "detox", "alkaline", "electrolyte", "magnesium", "zinc",
        "shilajit", "matcha", "chlorophyll", "breathwork", "cryotherapy",
    }),
    "ancient_remedies": frozenset({
        "copper", "crystal", "turmeric", "incense", "sage",
        "ceremonial", "cacao", "mortar", "pestle", "herbal",
        "ayurvedic", "tibetan", "singing", "bowl", "gua", "sha",
        "moxibustion", "acupressure", "oil", "essential",
    }),
    "kitchen_hack": frozenset({
        "grinder", "slicer", "chopper", "peeler", "silicone",
        "spiralizer", "mandoline", "zester", "juicer", "infuser",
        "dehydrator", "smoker", "sous", "thermometer", "scale",
        "opener", "sealer", "sharpener", "lunch", "heated",
        "pepper", "spice", "herb", "garlic", "avocado",
        "fryer", "waffle", "stirrer", "cooker", "sandwich",
    }),
    "beauty_ritual": frozenset({
        "roller", "massager", "serum", "mist", "facial",
        "skincare", "glow", "derma", "microcurrent", "led",
        "mask", "exfoliate", "ice", "sculpt", "contour",
        "lip", "lash", "brow", "vitamin", "retinol",
        "hyaluronic", "niacinamide",
    }),
    "edc_gear": frozenset({
        "knife", "tactical", "carabiner", "magnetic", "titanium",
        "edc", "multitool", "flashlight", "paracord", "whistle",
        "compass", "firestarter", "pen", "wallet", "keychain",
        "holster", "sheath", "utility",
    }),
    "home_optimization": frozenset({
        "organizer", "rack", "holder", "mount", "tray",
        "cable", "shelf", "hook", "drawer", "bin",
        "stackable", "modular", "foldable", "collapsible",
        "hanger", "closet", "pantry", "label", "container",
        "humidifier", "purifier", "diffuser", "sensor", "smart",
        "lazy", "susan",
    }),
    "productivity_desk": frozenset({
        "desk", "stand", "monitor", "ergonomic", "keyboard",
        "mouse", "webcam", "headset", "whiteboard", "planner",
        "timer", "pomodoro", "notebook", "stylus", "hub",
        "dock", "riser", "footrest", "wrist",
    }),
    "novelty_wow": frozenset({
        "floating", "invisible", "levitating", "holographic",
        "color-changing", "glow", "galaxy", "sunset",
        "projection", "3d", "mini", "miniature", "tiny",
        "giant", "oversized", "retro", "vintage", "neon",
        "kinetic", "fidget", "infinity", "mirror",
    }),
}

# ------------------------------------------------------------------
# Archetype phrase dictionaries
#
# Multi-word phrases that are highly diagnostic of an archetype.
# A phrase match overrides weak token-only signals and gets a large
# boost because it removes ambiguity (e.g. "ice" alone could be many
# things; "ice roller" is unambiguously beauty_ritual).
# ------------------------------------------------------------------

_ARCHETYPE_PHRASES: dict[str, list[str]] = {
    "wellness_ritual": [
        "gua sha", "ice roller", "grounding mat", "red light therapy",
        "cold plunge", "dry brush", "tongue scraper", "moringa powder",
        "blue light glasses", "magnesium spray", "collagen peptides",
        "matcha whisk", "infrared lamp", "sauna blanket", "nasal rinse",
        "breathwork timer", "berberine supplement", "lions mane",
    ],
    "beauty_ritual": [
        "jade roller", "vitamin c serum", "led face mask", "microneedling roller",
        "double cleanse", "snail mucin", "hyaluronic acid serum",
        "face sculptor", "facial massager", "eye cream roller",
        "skin barrier cream", "niacinamide serum", "peptide serum",
        "derma roller", "ice globe", "face lifting", "glow serum",
        "lash serum", "brow lamination", "lip plumper",
    ],
    "kitchen_hack": [
        "air fryer", "mini waffle maker", "automatic stirrer", "egg cooker",
        "breakfast sandwich maker", "food dehydrator", "sous vide",
        "avocado slicer", "herb stripper", "garlic rocker", "mango cutter",
        "pineapple corer", "salad spinner", "electric can opener",
        "butter spreader", "cheese grater", "pasta measurer",
        "silicone lid", "oil dispenser", "coffee tamper",
    ],
    "novelty_wow": [
        "magnetic charging", "3d printer", "uv sterilizer", "levitating speaker",
        "projection alarm", "gravity knife", "sand art", "kinetic sculpture",
        "infinity mirror", "holographic fan", "color changing mug",
        "magnetic hourglass", "liquid timer", "glow in the dark",
        "reversible octopus", "mini drone", "pocket projector",
    ],
    "edc_gear": [
        "titanium spork", "carbon fiber wallet", "magnetic clasp", "edc pen",
        "pocket tool", "paracord bracelet", "tactical pen", "mini flashlight",
        "fire starter", "survival bracelet", "key organizer",
        "slim wallet", "airtag wallet", "utility carabiner",
    ],
    "home_optimization": [
        "cable management", "drawer organizer", "lazy susan", "under shelf basket",
        "wall mounted", "closet organizer", "spice rack", "over door organizer",
        "bed frame rail", "under bed storage", "pantry organizer",
        "pot lid holder", "cable box cover", "magnetic knife strip",
        "mounted paper towel", "floating shelf", "bathroom organizer",
        "charging station organizer",
    ],
    "ancient_remedies": [
        "copper tongue scraper", "neti pot", "oil pulling", "castor oil pack",
        "fire cider", "herbal tincture", "crystal healing", "singing bowl",
        "smudge stick", "cacao ceremony", "ayurvedic oil",
        "turmeric golden milk", "chaga mushroom",
    ],
    "productivity_desk": [
        "monitor riser", "keyboard stand", "cable management tray",
        "desk pad", "ergonomic chair", "laptop stand", "dual monitor",
        "document holder", "wrist rest", "standing desk converter",
        "desk organizer", "pomodoro timer",
    ],
}

_NOVELTY_BOOSTERS: frozenset[str] = frozenset({
    "viral", "hack", "ritual", "aesthetic", "asmr",
    "satisfying", "transformation", "before", "after",
    "unboxing", "oddly", "cozy", "minimal", "luxury",
})

_NARRATIVE_DAMPENERS: frozenset[str] = frozenset({
    "filter", "filters", "replacement", "refill", "disposable",
    "generic", "bulk", "pack", "count", "sheets", "gloves",
    "tape", "cord", "cable", "battery", "batteries",
    "liner", "liners", "trash", "garbage",
    # bedding / generic categories
    "pillow", "pillows", "mattress", "topper", "bedding",
    "foundation", "comforter", "duvet", "inserts",
    # generic electronics
    "headphones", "earbuds", "earphones", "bluetooth",
    "charger", "surge", "streaming",
})

_BASE_SCORE = 0.10
_NOVELTY_BOOST = 0.12
_DAMPENER_PENALTY = 0.35
_PHRASE_BOOST = 0.40  # added when a diagnostic phrase matches

# ------------------------------------------------------------------
# Dropship viability indicators
# Products that are sourceable on AliExpress, demonstrable in a
# 15-second video, and sell in the $15-60 impulse-buy range.
# ------------------------------------------------------------------

_DROPSHIP_POSITIVE: frozenset[str] = frozenset({
    # gadget / novelty indicators
    "gadget", "portable", "mini", "wireless", "rechargeable",
    "foldable", "collapsible", "magnetic", "led", "solar", "usb",
    # visual demo potential
    "organizer", "cleaner", "roller", "massager", "grinder",
    "slicer", "lamp", "light", "holder", "mount", "tripod",
    "sharpener", "peeler", "sprayer", "steamer", "warmer",
    "humidifier", "diffuser", "dispenser", "opener",
    # niche material markers (AliExpress staples)
    "copper", "bamboo", "silicone", "titanium", "ceramic",
    "stainless", "steel",
    # problem-solution / transformation products
    "heated", "cooling", "ice", "grounding", "posture",
    "resistance", "scalp", "facial",
})

_DROPSHIP_NEGATIVE: frozenset[str] = frozenset({
    # can't source / not physical
    "software", "app", "download", "subscription", "plan",
    # brand-dominated categories
    "headphones", "earbuds", "earphones", "bluetooth",
    "streaming", "smartwatch",
    # commodity / boring
    "pillow", "mattress", "sheets", "bedding", "topper",
    "filter", "filters", "gloves", "trash", "garbage",
    "battery", "batteries", "cord", "cable",
    # too vague / unactionable
    "series", "generation", "edition", "version",
})

_VIABILITY_BASE = 0.20


def _check_phrase_matches(name_lower: str) -> tuple[str | None, float]:
    """Check all archetype phrase dictionaries against the product name.

    Returns (best_archetype, phrase_boost) where phrase_boost is added
    to the narrative score when a phrase match is found.
    """
    best_archetype: str | None = None
    best_boost = 0.0

    for archetype, phrases in _ARCHETYPE_PHRASES.items():
        for phrase in phrases:
            if phrase in name_lower:
                # Longer phrases are more diagnostic — scale boost by length
                boost = min(_PHRASE_BOOST * (1.0 + len(phrase.split()) * 0.1), 0.60)
                if boost > best_boost:
                    best_boost = boost
                    best_archetype = archetype

    return best_archetype, best_boost


def score_narrative(canonical_name: str) -> dict:
    """Score narrative fit and dropship viability.

    Returns:
        content_narrative_score: float in [0, 1]
        narrative_archetype:     best-fit niche label, or None
        dropship_viability:      float in [0, 1]
    """
    name_lower = canonical_name.lower()
    tokens = set(name_lower.split())

    # --- Step 1: Phrase matching (highest precision) ---
    phrase_archetype, phrase_boost = _check_phrase_matches(name_lower)

    # --- Step 2: Token matching ---
    best_token_score = 0.0
    best_token_archetype: str | None = None

    for archetype, keywords in ARCHETYPES.items():
        overlap = tokens & keywords
        if not overlap:
            continue
        raw = len(overlap) / max(len(tokens), 1)
        boosted = min(raw * 1.5, 1.0)
        if boosted > best_token_score:
            best_token_score = boosted
            best_token_archetype = archetype

    # --- Step 3: Combine phrase + token signals ---
    if phrase_boost > 0.0:
        # Phrase match wins on archetype classification; token match may add
        # additional score on top
        best_archetype = phrase_archetype
        score = max(_BASE_SCORE, best_token_score) + phrase_boost
    else:
        best_archetype = best_token_archetype
        score = max(best_token_score, _BASE_SCORE)

    score = min(score, 1.0)

    if tokens & _NOVELTY_BOOSTERS:
        score = min(score + _NOVELTY_BOOST, 1.0)

    if tokens & _NARRATIVE_DAMPENERS:
        score = max(score - _DAMPENER_PENALTY, 0.0)

    # --- Dropship viability ---
    pos_hits = len(tokens & _DROPSHIP_POSITIVE)
    neg_hits = len(tokens & _DROPSHIP_NEGATIVE)

    # Phrase-matched products get a viability bonus — they're known viral products
    phrase_viability_bonus = 0.15 if phrase_boost > 0 else 0.0

    viability = (
        _VIABILITY_BASE
        + (pos_hits * 0.25)
        - (neg_hits * 0.30)
        + phrase_viability_bonus
    )
    # Having an archetype is itself a positive viability signal
    if best_archetype:
        viability += 0.10
    viability = max(0.0, min(viability, 1.0))

    return {
        "content_narrative_score": round(score, 4),
        "narrative_archetype": best_archetype,
        "dropship_viability": round(viability, 4),
    }
