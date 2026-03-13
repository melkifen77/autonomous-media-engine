"""Amazon / Shopping Trends Collector.

Amazon's bestseller pages are aggressively CAPTCHA-blocked, so this
collector uses two reliable alternatives:

  1. Google Shopping trending searches (pytrends top_charts / trending_searches)
     — returns real trending product categories and queries without bot-blocking.
  2. Amazon search endpoint as a fallback
     — search results pages (/s?k=...) are far less blocked than bestseller pages.
     Gracefully degrades to empty on block.

Both sources emit RawSignalCreate with source=AMAZON so they feed the same
entity-resolution and scoring pipeline as before.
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

# Amazon search — much less blocked than bestseller pages
_AMZN_SEARCH_URL = "https://www.amazon.com/s"
_AMZN_SEARCH_KEYWORDS = [
    "viral gadget",
    "trending kitchen tool",
    "portable beauty device",
    "home organization product",
    "tiktok product",
    "viral cleaning tool",
    "smart home gadget",
    "fitness tracker gadget",
]

_AMZN_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# pytrends seed queries for shopping-intent signals
_SHOPPING_SEEDS = [
    "buy viral product",
    "best trending gadget",
    "amazon must have",
    "top selling home gadget",
    "best beauty gadget",
]

_TIMEOUT = 20


def _parse_rank(text: str) -> int | None:
    m = re.search(r"\d+", text)
    return int(m.group()) if m else None


class AmazonBestsellerCollector(AbstractCollector):
    """Shopping trend signals from Google Trends + Amazon search.

    Replaces the CAPTCHA-blocked Amazon bestseller scraper with two
    bot-friendly alternatives: pytrends Google Shopping data (primary)
    and Amazon keyword-search results (secondary, graceful degradation).
    """

    source = SignalSource.AMAZON

    async def collect(self) -> list[RawSignalCreate]:
        signals: list[RawSignalCreate] = []
        seen: set[str] = set()

        # Primary: Google Shopping trending queries via pytrends
        google_signals = await self._collect_google_shopping(seen)
        signals.extend(google_signals)

        # Secondary: Amazon search results (less blocked than bestseller pages)
        if len(signals) < 10:
            amazon_signals = await self._collect_amazon_search(seen)
            signals.extend(amazon_signals)

        logger.info("Amazon/Shopping collector: %d signals", len(signals))
        return signals

    # ------------------------------------------------------------------
    # Source 1: Google Shopping via pytrends
    # ------------------------------------------------------------------

    async def _collect_google_shopping(self, seen: set[str]) -> list[RawSignalCreate]:
        loop = asyncio.get_running_loop()
        try:
            return await loop.run_in_executor(
                None, partial(self._fetch_shopping_sync, seen)
            )
        except Exception as exc:
            logger.warning("Google Shopping collection failed: %s", exc)
            return []

    def _fetch_shopping_sync(self, seen: set[str]) -> list[RawSignalCreate]:
        try:
            from pytrends.request import TrendReq
        except ImportError:
            logger.warning("pytrends not available for Google Shopping")
            return []

        signals: list[RawSignalCreate] = []
        pytrends = TrendReq(hl="en-US", tz=360)

        # Trending searches gives real-time breakout queries
        try:
            trending = pytrends.trending_searches(pn="united_states")
            if trending is not None and not trending.empty:
                for _, row in trending.iterrows():
                    keyword = str(row.iloc[0]).strip()
                    if not keyword or len(keyword) < 3:
                        continue
                    key = keyword.lower()
                    if key in seen:
                        continue
                    seen.add(key)
                    signals.append(RawSignalCreate(
                        source=SignalSource.AMAZON,
                        signal_type="google_shopping_trending",
                        raw_data={"keyword": keyword, "source": "google_trending_searches"},
                        product_hint=keyword,
                    ))
        except Exception:
            logger.warning("pytrends trending_searches failed")

        # Related rising queries for product-intent seeds
        for seed in _SHOPPING_SEEDS:
            try:
                pytrends.build_payload([seed], timeframe="now 7-d")
                related = pytrends.related_queries()
                rising = related.get(seed, {}).get("rising")
                if rising is None or rising.empty:
                    continue
                for _, row in rising.iterrows():
                    keyword = str(row.get("query", "")).strip()
                    if not keyword or len(keyword) < 3:
                        continue
                    key = keyword.lower()
                    if key in seen:
                        continue
                    seen.add(key)
                    signals.append(RawSignalCreate(
                        source=SignalSource.AMAZON,
                        signal_type="google_shopping_trending",
                        raw_data={
                            "keyword": keyword,
                            "seed": seed,
                            "trend_value": int(row.get("value", 0)),
                            "source": "google_related_rising",
                        },
                        product_hint=keyword,
                    ))
            except Exception:
                logger.warning("pytrends related queries failed for seed: %s", seed)
                continue

        logger.info("Google Shopping: %d signals", len(signals))
        return signals

    # ------------------------------------------------------------------
    # Source 2: Amazon keyword search results
    # ------------------------------------------------------------------

    async def _collect_amazon_search(self, seen: set[str]) -> list[RawSignalCreate]:
        signals: list[RawSignalCreate] = []

        async with httpx.AsyncClient(
            headers=_AMZN_HEADERS, timeout=_TIMEOUT, follow_redirects=True
        ) as client:
            for keyword in _AMZN_SEARCH_KEYWORDS:
                try:
                    resp = await client.get(_AMZN_SEARCH_URL, params={"k": keyword})
                    resp.raise_for_status()
                    self._parse_search_results(resp.text, keyword, signals, seen)
                    await asyncio.sleep(1.0)
                except Exception:
                    logger.warning("Amazon search failed for '%s' — skipping", keyword)
                    continue

        logger.info("Amazon search: %d signals", len(signals))
        return signals

    def _parse_search_results(
        self,
        html: str,
        search_keyword: str,
        signals: list[RawSignalCreate],
        seen: set[str],
    ) -> None:
        try:
            from bs4 import BeautifulSoup
        except ImportError:
            return

        soup = BeautifulSoup(html, "lxml")

        for el in soup.select(
            "span.a-text-normal, "
            "h2 a span, "
            "[data-cy='title-recipe'] span"
        ):
            title = el.get_text(strip=True)
            if not title or len(title) < 5 or len(title) > 200:
                continue
            key = title.lower()
            if key in seen:
                continue
            seen.add(key)
            signals.append(RawSignalCreate(
                source=SignalSource.AMAZON,
                signal_type="amazon_search_result",
                raw_data={
                    "title": title,
                    "search_keyword": search_keyword,
                    "source": "amazon_search",
                },
                product_hint=title,
            ))
