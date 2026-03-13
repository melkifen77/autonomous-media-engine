"""Purchase-intent scoring for product clusters.

Estimates how strongly a cluster's signals indicate real buying behaviour.

Two complementary detection methods:

1. **Hashtag signals** — TikTok hashtags like ``#tiktokmademebuyit``,
   ``#addtocart``, or ``#amazonfind`` that appear in ``raw_data["hashtags"]``
2. **Natural-language phrase signals** — Buying-intent phrases found in
   ``product_hint`` text (Reddit post titles, TikTok video descriptions).
   Phrases like *"where can I buy"*, *"just ordered"*, *"link?"*.

Both methods contribute to the same normalised score in [0, 1].

Public API
----------
score_cluster_intent(db, cluster_id, product_signal_ids) -> float
    Returns ``purchase_intent_score`` in [0, 1].
"""

from __future__ import annotations

import logging
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.signal import RawSignal

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# Intent keyword buckets (all lowercased, no '#' prefix)
# ------------------------------------------------------------------

_STRONG_INTENT: frozenset[str] = frozenset({
    "tiktokmademebuyit", "mustbuy", "musthave", "wantthis",
    "needthis", "buyingthis", "boughtit", "boughtthis",
    "takemymoney", "shutupandtakemymoney", "ineedthis",
    "addtocart", "addedtocart", "justordered", "orderingnow",
    "sendlink", "linkinbio", "linkplease",
})

_COMMERCIAL_INTENT: frozenset[str] = frozenset({
    "amazonfind", "amazonfinds", "amazonmusthaves",
    "shopnow", "shoptiktok", "tiktokshop",
    "affiliatelink", "dealoftheday", "flashsale",
    "foundamazon", "founditonamazon",
})

_DISCOVERY_INTENT: frozenset[str] = frozenset({
    "viralgadget", "viralproduct", "gadgetreview",
    "productreview", "unboxing", "firstimpression",
    "trythis", "tryitwithme", "testandreview",
    "worthit", "gamechanger", "lifehack",
})

_STRONG_WEIGHT = 1.0
_COMMERCIAL_WEIGHT = 0.7
_DISCOVERY_WEIGHT = 0.4

_HASHTAG_STRIP_RE = re.compile(r"^#")

# ------------------------------------------------------------------
# Natural-language buying-intent phrases (phrase → weight)
# Scanned against product_hint text (Reddit titles, video captions)
# Ordered from strongest to weakest intent signal.
# ------------------------------------------------------------------

_PURCHASE_PHRASES: dict[str, float] = {
    # Direct ordering / purchase confirmation
    "just ordered": 1.0,
    "ordered this": 1.0,
    "already ordered": 1.0,
    "bought this": 1.0,
    "just bought": 1.0,
    "purchased this": 0.9,
    "ordered one": 0.9,
    # Request for purchase info
    "where can i buy": 1.0,
    "where to buy": 0.9,
    "where do i get": 0.9,
    "amazon link": 0.9,
    "link?": 0.8,
    "link please": 0.8,
    "send link": 0.8,
    "drop the link": 0.8,
    "anyone know where": 0.7,
    "can i get this": 0.7,
    "how do i get": 0.7,
    "where can i get": 0.8,
    # Price / value signals
    "how much": 0.5,
    "price?": 0.5,
    "is it worth it": 0.5,
    "worth buying": 0.6,
    # Wishlist / desire signals
    "need this": 0.7,
    "want this": 0.6,
    "i need this": 0.8,
    "i want this": 0.6,
    "adding to cart": 0.9,
    "take my money": 0.9,
    # Social proof signals
    "it works": 0.4,
    "highly recommend": 0.5,
    "love this": 0.4,
    "obsessed with": 0.5,
    "game changer": 0.5,
    "changed my life": 0.4,
}

# Pre-compiled: list of (compiled_regex, weight) sorted by phrase length (longest first
# to avoid partial-match clobbering)
_COMPILED_PHRASES: list[tuple[re.Pattern, float]] = [
    (re.compile(re.escape(phrase), re.IGNORECASE), weight)
    for phrase, weight in sorted(
        _PURCHASE_PHRASES.items(), key=lambda kv: len(kv[0]), reverse=True
    )
]

_PHRASE_WEIGHT_CONTRIBUTION = 0.7  # max phrase contribution per signal text


def _normalise_tag(tag: str) -> str:
    """Strip '#', lowercase, remove underscores."""
    return _HASHTAG_STRIP_RE.sub("", tag).lower().replace("_", "").replace("-", "")


def _score_signal_hashtags(raw_data: dict) -> float:
    """Score a single signal's hashtags against intent buckets."""
    tags = raw_data.get("hashtags")
    if not tags:
        return 0.0

    total = 0.0
    for tag in tags:
        norm = _normalise_tag(tag)
        if norm in _STRONG_INTENT:
            total += _STRONG_WEIGHT
        elif norm in _COMMERCIAL_INTENT:
            total += _COMMERCIAL_WEIGHT
        elif norm in _DISCOVERY_INTENT:
            total += _DISCOVERY_WEIGHT

    return total


def _score_text_phrases(text: str) -> float:
    """Score free-text for natural-language buying-intent phrases.

    Returns a raw score (not normalised). Capped at _PHRASE_WEIGHT_CONTRIBUTION
    per signal to prevent a single very intent-rich post from dominating.
    """
    if not text:
        return 0.0

    total = 0.0
    for pattern, weight in _COMPILED_PHRASES:
        if pattern.search(text):
            total += weight

    return min(total, _PHRASE_WEIGHT_CONTRIBUTION)


def _score_signal_type_bonus(signal_type: str) -> float:
    """Small bonus for signal types that inherently carry buying context."""
    if signal_type == "bestseller":
        return 0.3
    if signal_type == "tiktok_video_trend":
        return 0.1
    if signal_type == "google_shopping_trending":
        return 0.2
    return 0.0


async def score_cluster_intent(
    db: AsyncSession,
    cluster_id,
    product_signal_ids: set,
) -> float:
    """Compute purchase_intent_score in [0, 1] for a cluster.

    Combines hashtag-based intent detection, natural-language phrase
    scanning of product_hint text, and signal-type bonuses.
    """
    if not product_signal_ids:
        return 0.0

    q = select(
        RawSignal.raw_data,
        RawSignal.signal_type,
        RawSignal.product_hint,
    ).where(RawSignal.id.in_(product_signal_ids))
    rows = (await db.execute(q)).all()

    if not rows:
        return 0.0

    intent_score_sum = 0.0
    for raw_data, signal_type, product_hint in rows:
        intent_score_sum += _score_signal_hashtags(raw_data or {})
        intent_score_sum += _score_text_phrases(product_hint or "")
        # Also check title field in raw_data (Reddit posts store it there)
        rd = raw_data or {}
        if rd.get("title"):
            intent_score_sum += _score_text_phrases(rd["title"])
        intent_score_sum += _score_signal_type_bonus(signal_type or "")

    # Normalise: divide by (signal_count * 2) so a cluster needs roughly
    # 2 intent hits per signal to reach 1.0
    normalised = intent_score_sum / (len(rows) * 2)
    result = min(max(normalised, 0.0), 1.0)

    logger.debug(
        "purchase_intent cluster=%s signals=%d raw_sum=%.2f score=%.4f",
        cluster_id, len(rows), intent_score_sum, result,
    )
    return round(result, 4)
