"""TikTok Creative Center Collector.

Replaces the three broken JS-scraper TikTok collectors with a single
collector that targets TikTok's semi-public Creative Center JSON endpoints.
These endpoints return structured JSON without JS rendering.

Sources (in priority order):
  1. Creative Center trending hashtags API — JSON, no auth required
  2. Creative Center trending products API — JSON, may require app token
  3. Google Trends fallback — pytrends TikTok-themed seed queries

Each source is isolated; one failure never blocks the others.
"""

from __future__ import annotations

import asyncio
import logging
import re
from functools import partial

import httpx

from app.collectors.base import AbstractCollector
from app.models.signal import SignalSource
from app.schemas.signals import RawSignalCreate

logger = logging.getLogger(__name__)

# Creative Center JSON endpoints (no auth required for hashtags)
_CC_HASHTAGS_URL = (
    "https://ads.tiktok.com/business/creativecenter/inspiration/popular/hashtag/pc/en"
)
_CC_SONGS_URL = (
    "https://ads.tiktok.com/business/creativecenter/inspiration/popular/song/pc/en"
)

_CC_PARAMS = {
    "period": "7",
    "page": "1",
    "limit": "50",
}

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://ads.tiktok.com/business/creativecenter/",
    "Origin": "https://ads.tiktok.com",
}

# Product-adjacent hashtags that seed Google Trends when CC is blocked
_PRODUCT_SEED_KEYWORDS = [
    "tiktok viral product 2026",
    "tiktok made me buy it product",
    "viral gadget tiktok",
    "amazon find tiktok",
    "trending home gadget",
    "beauty tool tiktok viral",
    "kitchen gadget tiktok",
    "cleaning product tiktok",
]

_CATEGORY_HINTS: dict[str, str] = {
    "kitchen": "Kitchen",
    "cook": "Kitchen",
    "food": "Kitchen",
    "beauty": "Beauty",
    "skin": "Beauty",
    "makeup": "Beauty",
    "hair": "Beauty",
    "clean": "Home",
    "home": "Home",
    "organiz": "Home",
    "gadget": "Tech",
    "phone": "Tech",
    "wireless": "Tech",
    "fitness": "Fitness",
    "workout": "Fitness",
    "yoga": "Fitness",
}

_MAX_RETRIES = 3
_RETRY_DELAY = 1.0
_TIMEOUT = 20


def _guess_category(text: str) -> str | None:
    lower = text.lower()
    for kw, cat in _CATEGORY_HINTS.items():
        if kw in lower:
            return cat
    return None


def _parse_view_count(text: str) -> int | None:
    m = re.search(r"([\d.]+)\s*([KMBkmb])?", text.replace(",", ""))
    if not m:
        return None
    num = float(m.group(1))
    suffix = (m.group(2) or "").upper()
    multipliers = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}
    return int(num * multipliers.get(suffix, 1))


def _build_signal(
    keyword: str,
    discovery_method: str,
    metrics: dict | None = None,
    category: str | None = None,
) -> RawSignalCreate:
    raw_data: dict = {
        "keyword": keyword,
        "product_name": keyword,
        "discovery_method": discovery_method,
    }
    if category:
        raw_data["category"] = category
    elif (guessed := _guess_category(keyword)):
        raw_data["category"] = guessed
    if metrics:
        raw_data["metrics"] = metrics
    return RawSignalCreate(
        source=SignalSource.TIKTOK,
        signal_type="trend_intelligence",
        raw_data=raw_data,
        product_hint=keyword,
    )


async def _fetch_json(
    client: httpx.AsyncClient,
    url: str,
    params: dict | None = None,
) -> dict | None:
    """GET a JSON endpoint with exponential-backoff retry. Returns None on failure."""
    for attempt in range(_MAX_RETRIES):
        try:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                delay = _RETRY_DELAY * (2 ** attempt)
                logger.warning("Rate-limited on %s — retrying in %.1fs", url, delay)
                await asyncio.sleep(delay)
            else:
                logger.warning("HTTP %d from %s", exc.response.status_code, url)
                return None
        except Exception as exc:
            delay = _RETRY_DELAY * (2 ** attempt)
            logger.warning(
                "Request error for %s (attempt %d/%d): %s — retrying in %.1fs",
                url, attempt + 1, _MAX_RETRIES, exc, delay,
            )
            await asyncio.sleep(delay)
    logger.warning("All retries exhausted for %s", url)
    return None


class TikTokCreativeCenterCollector(AbstractCollector):
    """Single consolidated TikTok collector using the Creative Center JSON API.

    Replaces TikTokCollector, TikTokTrendCollector, and TikTokVideoCollector.

    Strategy:
      1. Query Creative Center trending-hashtag JSON API (no auth, returns product names)
      2. Fall back to pytrends Google Trends for TikTok-themed seed queries when CC
         returns no results or is blocked.
    """

    source = SignalSource.TIKTOK

    async def collect(self) -> list[RawSignalCreate]:
        signals: list[RawSignalCreate] = []
        seen: set[str] = set()

        async with httpx.AsyncClient(
            headers=_HEADERS, timeout=_TIMEOUT, follow_redirects=True
        ) as client:
            await self._collect_cc_hashtags(client, signals, seen)

        if not signals:
            logger.info("Creative Center returned nothing — falling back to Google Trends")
            signals = await self._collect_google_trends_fallback(seen)

        logger.info("TikTok Creative Center collected %d signals", len(signals))
        return signals

    # ------------------------------------------------------------------
    # Source 1: Creative Center trending hashtags JSON API
    # ------------------------------------------------------------------

    async def _collect_cc_hashtags(
        self,
        client: httpx.AsyncClient,
        signals: list[RawSignalCreate],
        seen: set[str],
    ) -> None:
        data = await _fetch_json(client, _CC_HASHTAGS_URL, params=_CC_PARAMS)
        if not data:
            return

        # The CC API wraps results under data.list or data.data
        items = (
            data.get("data", {}).get("list")
            or data.get("data", {}).get("data")
            or data.get("list")
            or []
        )

        if not isinstance(items, list):
            logger.warning("Unexpected CC hashtag response shape — skipping")
            return

        for item in items:
            hashtag = (
                item.get("hashtag_name")
                or item.get("name")
                or item.get("keyword")
                or ""
            )
            if not hashtag or len(hashtag) < 3:
                continue

            # Convert hashtag to spaced form (e.g. tiktokmademebuyit → tiktok made me buy it)
            spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", hashtag).lower()
            key = spaced
            if key in seen:
                continue
            seen.add(key)

            views = item.get("view_sum") or item.get("video_views") or item.get("views")
            metrics = {"views": int(views)} if views else None
            signals.append(_build_signal(spaced, "creative_center_hashtag", metrics=metrics))

        logger.info("CC hashtag API: %d items processed", len(items))

    # ------------------------------------------------------------------
    # Source 2: Google Trends fallback (TikTok-themed seed queries)
    # ------------------------------------------------------------------

    async def _collect_google_trends_fallback(
        self, seen: set[str]
    ) -> list[RawSignalCreate]:
        loop = asyncio.get_running_loop()
        try:
            signals = await loop.run_in_executor(
                None, partial(self._fetch_trends_sync, seen)
            )
            return signals
        except Exception as exc:
            logger.warning("Google Trends TikTok fallback failed: %s", exc)
            return []

    def _fetch_trends_sync(self, seen: set[str]) -> list[RawSignalCreate]:
        try:
            from pytrends.request import TrendReq
        except ImportError:
            logger.warning("pytrends not available for TikTok fallback")
            return []

        signals: list[RawSignalCreate] = []
        pytrends = TrendReq(hl="en-US", tz=360)

        for seed in _PRODUCT_SEED_KEYWORDS:
            try:
                pytrends.build_payload([seed], timeframe="now 7-d")
                related = pytrends.related_queries()
                rising = related.get(seed, {}).get("rising")
                if rising is None or rising.empty:
                    continue
                for _, row in rising.iterrows():
                    keyword = str(row.get("query", "")).strip()
                    if not keyword or len(keyword) < 4:
                        continue
                    key = keyword.lower()
                    if key in seen:
                        continue
                    seen.add(key)
                    signals.append(
                        _build_signal(
                            keyword,
                            "google_trends_tiktok_fallback",
                            metrics={"trend_value": int(row.get("value", 0))},
                        )
                    )
            except Exception:
                logger.warning("Google Trends query failed for seed: %s", seed)
                continue

        logger.info("Google Trends TikTok fallback: %d signals", len(signals))
        return signals
