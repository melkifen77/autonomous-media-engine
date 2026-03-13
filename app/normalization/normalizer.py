from __future__ import annotations

import logging
import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.entity_resolution.extractor import extract_product_entity
from app.models.product import NormalizedProduct
from app.models.signal import RawSignal, SignalSource

logger = logging.getLogger(__name__)

BRAND_PATTERNS = re.compile(
    r"\b(Apple|Samsung|Sony|Anker|Dyson|Ninja|Bose|JBL|Philips|Logitech|Belkin"
    r"|Stanley|Yeti|Hydro Flask|Nike|Adidas|Lululemon)\b",
    re.IGNORECASE,
)

CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "Kitchen": ["blender", "waffle", "air fryer", "tumbler", "bottle"],
    "Beauty": ["whitening", "massager", "roller", "skincare", "serum", "brush"],
    "Tech": ["earbuds", "wireless", "charger", "plug", "smart", "phone", "mount", "usb"],
    "Home": ["lamp", "light", "vacuum", "organizer", "led"],
    "Fitness": ["resistance", "band", "posture", "corrector", "yoga"],
    "Lifestyle": ["slides", "slippers", "water bottle", "aesthetic"],
    "Content Creation": ["ring light", "tripod", "microphone"],
}


def _clean_text(text: str) -> str:
    text = re.sub(r"[^\w\s\-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _extract_brand(text: str) -> str | None:
    match = BRAND_PATTERNS.search(text)
    return match.group(0).title() if match else None


def _classify_category(text: str) -> str | None:
    lower = text.lower()
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            return category
    return None


def _extract_product_name(signal: RawSignal) -> str | None:
    """Pull a product name from raw_data depending on signal source."""
    data = signal.raw_data or {}

    if signal.source == SignalSource.TIKTOK:
        return data.get("product_name") or data.get("keyword")
    if signal.source == SignalSource.AMAZON:
        return data.get("title")
    if signal.source == SignalSource.GOOGLE_TRENDS:
        return data.get("query")
    if signal.source == SignalSource.REDDIT:
        return data.get("title")

    return signal.product_hint


class ProductNormalizer:
    async def normalize(self, db: AsyncSession, signal_ids: list[uuid.UUID] | None = None) -> int:
        """Normalize raw signals into NormalizedProduct records.

        Returns the number of new products created.
        """
        query = select(RawSignal)
        if signal_ids:
            query = query.where(RawSignal.id.in_(signal_ids))

        result = await db.execute(query)
        signals = result.scalars().all()

        existing_pairs_q = select(NormalizedProduct.raw_signal_id)
        existing_pairs = set((await db.execute(existing_pairs_q)).scalars().all())

        created = 0

        for signal in signals:
            if signal.id in existing_pairs:
                continue

            raw_name = _extract_product_name(signal)
            if not raw_name:
                continue

            clean_name = extract_product_entity(raw_name)
            logger.debug("entity_extraction raw=%r entity=%r", raw_name, clean_name)
            if not clean_name:
                continue

            brand = _extract_brand(clean_name)
            category = _classify_category(clean_name)

            # TikTok mock data includes a category in raw_data
            if not category and signal.source == SignalSource.TIKTOK:
                category = signal.raw_data.get("category")
            if not category and signal.source == SignalSource.AMAZON:
                category = signal.raw_data.get("category")

            product = NormalizedProduct(
                name=clean_name,
                brand=brand,
                category=category,
                raw_signal_id=signal.id,
            )
            db.add(product)
            created += 1

        if created:
            await db.flush()

        logger.info("Normalized %d new products from %d signals", created, len(signals))
        return created
