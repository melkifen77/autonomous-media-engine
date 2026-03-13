"""Canonical product name resolution.

Deterministic text cleaning that maps messy product-name variants
into a single clean, consumer-friendly canonical label.

Processing order:
  1. Lowercase
  2. Strip dimensions  (20x20x1, 16oz, 2L, 3.5")
  3. Strip quantities  (6-Pack, 3 Count, 12PK)
  4. Strip known brands
  5. Strip punctuation (keep hyphens)
  6. Remove filler tokens
  7. Trim to MAX_TOKENS
"""

from __future__ import annotations

import re

# ------------------------------------------------------------------ #
# Patterns removed before tokenisation                                #
# ------------------------------------------------------------------ #

# Dimensions: 20x20x1, 3.5", 16oz, 2L, 150ml, 5ft, etc.
_DIMENSIONS = re.compile(
    r"\b\d+[\.\d]*(?:\s*x\s*\d+[\.\d]*)*(?:\s*(?:in|inch|inches|oz|lb|lbs|ml|l|cm|mm|ft|\"|\'))?\b",
    re.IGNORECASE,
)

# Quantities: 6-Pack, 6 Pack, 3 Count, 12PK, 2 Piece Set, etc.
_QUANTITIES = re.compile(
    r"\b\d+\s*[-]?\s*(?:pack|packs|count|ct|pk|piece|pieces|set|sets)\b",
    re.IGNORECASE,
)

# Known brand tokens to remove
_BRANDS = re.compile(
    r"\b(?:BNX|TruFilter|Filtrete|Honeywell|Winix|Levoit|Dyson|Samsung|Apple|Sony"
    r"|Anker|Ninja|Bose|JBL|Philips|Logitech|Belkin|Stanley|Yeti"
    r"|Nike|Adidas|Lululemon|Instant\s*Pot|Cuisinart|KitchenAid)\b",
    re.IGNORECASE,
)

# ------------------------------------------------------------------ #
# Post-tokenisation filters                                           #
# ------------------------------------------------------------------ #

FILLER_TOKENS = frozenset({
    "the", "a", "an", "for", "with", "by", "of", "and", "or",
    "in", "on", "at", "to", "from", "that", "this", "your",
    "new", "best", "top", "great", "amazing", "perfect", "ultimate",
    "super", "pro", "premium", "original", "genuine", "official",
    # words that survive dimension/quantity stripping but add no meaning
    "made", "usa", "usa-made", "merv", "hvac", "allergen",
    "pleated", "electrostatic", "defense", "true",
    # action/adjective words that leak from titles
    "recommend", "designed", "vibrant", "sounding", "without",
    "up", "down", "me", "my", "lf",
})

_PUNCT = re.compile(r"[^\w\s\-]")
_MULTI_SPACE = re.compile(r"\s+")

MAX_TOKENS = 5


def canonicalize(text: str) -> str:
    """Return a clean, lowercased canonical product name (≤5 meaningful tokens)."""
    if not text:
        return ""

    result = text.lower()
    # Quantities must be stripped before dimensions so "6-Pack" is removed
    # as a unit rather than having its digit eaten first, leaving "-pack"
    result = _QUANTITIES.sub(" ", result)
    result = _DIMENSIONS.sub(" ", result)
    result = _BRANDS.sub(" ", result)
    result = _PUNCT.sub(" ", result)

    tokens = result.split()
    tokens = [t for t in tokens if t not in FILLER_TOKENS and len(t) > 1]
    tokens = tokens[:MAX_TOKENS]

    result = " ".join(tokens)
    result = _MULTI_SPACE.sub(" ", result).strip()
    return result
