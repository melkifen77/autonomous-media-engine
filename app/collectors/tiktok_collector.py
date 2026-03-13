from __future__ import annotations

import logging
import re

import httpx
from bs4 import BeautifulSoup

from app.collectors.base import AbstractCollector
from app.models.signal import SignalSource
from app.schemas.signals import RawSignalCreate

logger = logging.getLogger(__name__)

DISCOVER_URL = "https://www.tiktok.com/discover"
CREATIVE_CENTER_URL = (
    "https://ads.tiktok.com/business/creativecenter/inspiration/popular/products"
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def _to_hashtag(text: str) -> str:
    cleaned = re.sub(r"[^\w]", "", text.lower())
    return f"#{cleaned}" if cleaned else ""


class TikTokCollector(AbstractCollector):
    """Scrape trending product keywords from TikTok discover and creative center.

    Both target pages are heavily JS-rendered, so the amount of data
    extractable from raw HTML varies. The collector degrades gracefully
    to an empty list when scraping yields nothing.
    """

    source = SignalSource.TIKTOK

    async def collect(self) -> list[RawSignalCreate]:
        signals: list[RawSignalCreate] = []
        seen: set[str] = set()

        async with httpx.AsyncClient(
            headers=HEADERS, timeout=20, follow_redirects=True
        ) as client:
            await self._collect_discover(client, signals, seen)
            await self._collect_creative_center(client, signals, seen)

        logger.info("TikTok collected %d signals", len(signals))
        return signals

    async def _collect_discover(
        self,
        client: httpx.AsyncClient,
        signals: list[RawSignalCreate],
        seen: set[str],
    ) -> None:
        try:
            resp = await client.get(DISCOVER_URL)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "lxml")

            for tag in soup.select("a[href*='/tag/'], a[href*='discover/']"):
                text = tag.get_text(strip=True)
                if not text or len(text) < 3:
                    continue
                key = text.lower()
                if key in seen:
                    continue
                seen.add(key)
                signals.append(
                    RawSignalCreate(
                        source=SignalSource.TIKTOK,
                        signal_type="trend_keyword",
                        raw_data={
                            "keyword": text,
                            "hashtag": _to_hashtag(text),
                            "source_page": "discover",
                        },
                        product_hint=text,
                    )
                )

            for h3 in soup.select("h3, h4, [data-e2e*='card-desc']"):
                text = h3.get_text(strip=True)
                if not text or len(text) < 3:
                    continue
                key = text.lower()
                if key in seen:
                    continue
                seen.add(key)
                signals.append(
                    RawSignalCreate(
                        source=SignalSource.TIKTOK,
                        signal_type="trend_keyword",
                        raw_data={
                            "keyword": text,
                            "hashtag": _to_hashtag(text),
                            "source_page": "discover",
                        },
                        product_hint=text,
                    )
                )
        except Exception:
            logger.warning("TikTok discover scrape failed — skipping")

    async def _collect_creative_center(
        self,
        client: httpx.AsyncClient,
        signals: list[RawSignalCreate],
        seen: set[str],
    ) -> None:
        try:
            resp = await client.get(CREATIVE_CENTER_URL)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "lxml")

            for el in soup.select(
                "[class*='product'], [class*='Product'], "
                "[class*='card-title'], [class*='CardTitle'], "
                "td, li, h3, h4"
            ):
                text = el.get_text(strip=True)
                if not text or len(text) < 3 or len(text) > 200:
                    continue
                key = text.lower()
                if key in seen:
                    continue
                seen.add(key)
                signals.append(
                    RawSignalCreate(
                        source=SignalSource.TIKTOK,
                        signal_type="trend_keyword",
                        raw_data={
                            "keyword": text,
                            "hashtag": _to_hashtag(text),
                            "source_page": "creative_center",
                        },
                        product_hint=text,
                    )
                )
        except Exception:
            logger.warning("TikTok creative center scrape failed — skipping")
