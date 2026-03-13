"""TikTok Trend Intelligence Collector.

Multi-source discovery of emerging product trends via:
  1. TikTok Creative Center — popular product listings
  2. TikTok search — seed-keyword based scraping
  3. Hashtag trend pages — view counts and video metadata

Each source is independent; failures are isolated and logged.
"""

from __future__ import annotations

import asyncio
import logging
import re
from urllib.parse import quote_plus

import httpx
from bs4 import BeautifulSoup

from app.collectors.base import AbstractCollector
from app.models.signal import SignalSource
from app.schemas.signals import RawSignalCreate

logger = logging.getLogger(__name__)

CREATIVE_CENTER_URL = (
    "https://ads.tiktok.com/business/creativecenter/inspiration/popular/products"
)
SEARCH_URL_TEMPLATE = "https://www.tiktok.com/search?q={query}"
HASHTAG_URL_TEMPLATE = "https://www.tiktok.com/tag/{tag}"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

SEED_QUERIES = [
    "viral product",
    "tiktok made me buy",
    "gadget hack",
    "beauty tool",
    "kitchen gadget",
    "home hack",
    "cleaning hack product",
    "viral amazon find",
    "utility tool tiktok",
    "aesthetic gadget",
]

PRODUCT_HASHTAGS = [
    "tiktokmademebuyit",
    "amazonfind",
    "viralgadget",
    "beautyhack",
    "kitchenhack",
    "homehack",
    "cleaningtiktok",
    "gadgettiktok",
]

CATEGORY_HINTS: dict[str, str] = {
    "kitchen": "Kitchen",
    "cook": "Kitchen",
    "blender": "Kitchen",
    "food": "Kitchen",
    "beauty": "Beauty",
    "skin": "Beauty",
    "makeup": "Beauty",
    "hair": "Beauty",
    "clean": "Home",
    "home": "Home",
    "lamp": "Home",
    "organiz": "Home",
    "gadget": "Tech",
    "phone": "Tech",
    "charger": "Tech",
    "wireless": "Tech",
    "fitness": "Fitness",
    "workout": "Fitness",
    "yoga": "Fitness",
}

MAX_RETRIES = 3
RETRY_BASE_DELAY = 1.0
REQUEST_TIMEOUT = 15


def _to_hashtag(text: str) -> str:
    cleaned = re.sub(r"[^\w]", "", text.lower())
    return f"#{cleaned}" if cleaned else ""


def _guess_category(text: str) -> str | None:
    lower = text.lower()
    for keyword, category in CATEGORY_HINTS.items():
        if keyword in lower:
            return category
    return None


def _parse_view_count(text: str) -> int | None:
    """Parse shorthand view counts like '5.4M', '320K', '12.1B'."""
    match = re.search(r"([\d.]+)\s*([KMBkmb])?", text.replace(",", ""))
    if not match:
        return None
    num = float(match.group(1))
    suffix = (match.group(2) or "").upper()
    multipliers = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}
    return int(num * multipliers.get(suffix, 1))


async def _fetch_with_retry(
    client: httpx.AsyncClient,
    url: str,
    max_retries: int = MAX_RETRIES,
) -> httpx.Response | None:
    """Fetch a URL with exponential backoff. Returns None on total failure."""
    for attempt in range(max_retries):
        try:
            resp = await client.get(url)
            resp.raise_for_status()
            return resp
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                delay = RETRY_BASE_DELAY * (2**attempt)
                logger.warning(
                    "Rate-limited on %s — retrying in %.1fs (attempt %d/%d)",
                    url, delay, attempt + 1, max_retries,
                )
                await asyncio.sleep(delay)
            else:
                logger.warning(
                    "HTTP %d fetching %s (attempt %d/%d)",
                    exc.response.status_code, url, attempt + 1, max_retries,
                )
                return None
        except (httpx.RequestError, httpx.TimeoutException):
            delay = RETRY_BASE_DELAY * (2**attempt)
            logger.warning(
                "Request failed for %s — retrying in %.1fs (attempt %d/%d)",
                url, delay, attempt + 1, max_retries,
            )
            await asyncio.sleep(delay)

    logger.warning("All %d retries exhausted for %s", max_retries, url)
    return None


def _build_signal(
    keyword: str,
    discovery_method: str,
    metrics: dict | None = None,
    category: str | None = None,
) -> RawSignalCreate:
    raw_data: dict = {
        "keyword": keyword,
        "product_name": keyword,
        "hashtag": _to_hashtag(keyword),
        "discovery_method": discovery_method,
    }
    if category:
        raw_data["category"] = category
    else:
        guessed = _guess_category(keyword)
        if guessed:
            raw_data["category"] = guessed
    if metrics:
        raw_data["metrics"] = metrics

    return RawSignalCreate(
        source=SignalSource.TIKTOK,
        signal_type="trend_intelligence",
        raw_data=raw_data,
        product_hint=keyword,
    )


class TikTokTrendCollector(AbstractCollector):
    """Multi-source TikTok trend intelligence collector.

    Discovers emerging product signals through three complementary
    channels: the TikTok Creative Center, keyword-based search scraping,
    and hashtag trend pages. Each channel runs independently so a failure
    in one does not block the others.
    """

    source = SignalSource.TIKTOK

    async def collect(self) -> list[RawSignalCreate]:
        signals: list[RawSignalCreate] = []
        seen: set[str] = set()

        async with httpx.AsyncClient(
            headers=HEADERS, timeout=REQUEST_TIMEOUT, follow_redirects=True
        ) as client:
            await self._collect_creative_center(client, signals, seen)
            await self._collect_search(client, signals, seen)
            await self._collect_hashtags(client, signals, seen)

        logger.info("TikTok trend intelligence collected %d signals", len(signals))
        return signals

    # ------------------------------------------------------------------
    # Source 1: Creative Center
    # ------------------------------------------------------------------

    async def _collect_creative_center(
        self,
        client: httpx.AsyncClient,
        signals: list[RawSignalCreate],
        seen: set[str],
    ) -> None:
        """Scrape the TikTok Creative Center popular products page."""
        try:
            resp = await _fetch_with_retry(client, CREATIVE_CENTER_URL)
            if resp is None:
                return

            soup = BeautifulSoup(resp.text, "lxml")

            for el in soup.select(
                "[class*='product'], [class*='Product'], "
                "[class*='card-title'], [class*='CardTitle'], "
                "[class*='item-name'], [class*='ItemName'], "
                "h3, h4"
            ):
                text = el.get_text(strip=True)
                if not text or len(text) < 3 or len(text) > 200:
                    continue
                key = text.lower()
                if key in seen:
                    continue
                seen.add(key)

                metrics = self._extract_sibling_metrics(el)
                signals.append(
                    _build_signal(text, "creative_center", metrics=metrics)
                )

        except Exception:
            logger.warning("TikTok Creative Center scrape failed — skipping")

    def _extract_sibling_metrics(self, element) -> dict | None:
        """Try to pull view/like counts from elements near the product name."""
        metrics: dict = {}
        parent = element.parent
        if parent is None:
            return None

        for sibling in parent.find_all(string=True):
            text = sibling.strip()
            if not text:
                continue
            if any(kw in text.lower() for kw in ("view", "play", "impression")):
                count = _parse_view_count(text)
                if count:
                    metrics["views"] = count
            elif any(kw in text.lower() for kw in ("like", "heart")):
                count = _parse_view_count(text)
                if count:
                    metrics["likes"] = count

        return metrics if metrics else None

    # ------------------------------------------------------------------
    # Source 2: Search-based keyword discovery
    # ------------------------------------------------------------------

    async def _collect_search(
        self,
        client: httpx.AsyncClient,
        signals: list[RawSignalCreate],
        seen: set[str],
    ) -> None:
        """Run seed-keyword searches on TikTok and extract product mentions."""
        for query in SEED_QUERIES:
            try:
                url = SEARCH_URL_TEMPLATE.format(query=quote_plus(query))
                resp = await _fetch_with_retry(client, url)
                if resp is None:
                    continue

                self._parse_search_results(resp.text, signals, seen)
                await asyncio.sleep(0.5)

            except Exception:
                logger.warning("TikTok search failed for query '%s' — skipping", query)

    def _parse_search_results(
        self,
        html: str,
        signals: list[RawSignalCreate],
        seen: set[str],
    ) -> None:
        """Extract product-related signals from TikTok search results HTML."""
        soup = BeautifulSoup(html, "lxml")

        for el in soup.select(
            "[data-e2e*='search-card-desc'], "
            "[class*='video-card'], [class*='VideoCard'], "
            "[class*='card-desc'], [class*='DivVideoCardDesc'], "
            "h3, h4, a[title]"
        ):
            text = el.get("title") or el.get_text(strip=True)
            if not text or len(text) < 5 or len(text) > 300:
                continue

            products = self._extract_product_mentions(text)
            for product in products:
                key = product.lower()
                if key in seen:
                    continue
                seen.add(key)

                metrics = self._extract_card_metrics(el)
                signals.append(
                    _build_signal(product, "search", metrics=metrics)
                )

    def _extract_product_mentions(self, text: str) -> list[str]:
        """Pull product-like phrases from a video description or title."""
        results: list[str] = []

        hashtags = re.findall(r"#(\w{4,})", text)
        for tag in hashtags:
            spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", tag)
            if len(spaced) >= 5:
                results.append(spaced.lower())

        cleaned = re.sub(r"#\w+", "", text).strip()
        if 5 <= len(cleaned) <= 120:
            results.append(cleaned)

        return results[:5]

    def _extract_card_metrics(self, element) -> dict | None:
        """Try to pull engagement numbers from a search result card."""
        metrics: dict = {}
        container = element.parent or element

        for span in container.select("strong, span, [class*='count'], [class*='Count']"):
            text = span.get_text(strip=True)
            count = _parse_view_count(text)
            if count is None:
                continue
            if "view" in (span.get("class", [""])[0] if span.get("class") else "").lower():
                metrics["views"] = count
            elif "like" in (span.get("class", [""])[0] if span.get("class") else "").lower():
                metrics["likes"] = count
            elif "comment" in (span.get("class", [""])[0] if span.get("class") else "").lower():
                metrics["comments"] = count
            elif "views" not in metrics:
                metrics["views"] = count

        return metrics if metrics else None

    # ------------------------------------------------------------------
    # Source 3: Hashtag trend pages
    # ------------------------------------------------------------------

    async def _collect_hashtags(
        self,
        client: httpx.AsyncClient,
        signals: list[RawSignalCreate],
        seen: set[str],
    ) -> None:
        """Scrape TikTok hashtag pages for view counts and related products."""
        for tag in PRODUCT_HASHTAGS:
            try:
                url = HASHTAG_URL_TEMPLATE.format(tag=tag)
                resp = await _fetch_with_retry(client, url)
                if resp is None:
                    continue

                self._parse_hashtag_page(resp.text, tag, signals, seen)
                await asyncio.sleep(0.5)

            except Exception:
                logger.warning("TikTok hashtag scrape failed for #%s — skipping", tag)

    def _parse_hashtag_page(
        self,
        html: str,
        tag: str,
        signals: list[RawSignalCreate],
        seen: set[str],
    ) -> None:
        """Extract signals from a TikTok hashtag page."""
        soup = BeautifulSoup(html, "lxml")

        view_count = None
        for el in soup.select(
            "[data-e2e*='challenge-vvcount'], "
            "[class*='view-count'], [class*='ViewCount'], "
            "strong, h2"
        ):
            text = el.get_text(strip=True)
            parsed = _parse_view_count(text)
            if parsed and parsed > 1000:
                view_count = parsed
                break

        spaced_tag = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", tag).lower()
        key = spaced_tag
        if key not in seen:
            seen.add(key)
            metrics: dict = {}
            if view_count:
                metrics["views"] = view_count
            signals.append(
                _build_signal(
                    spaced_tag,
                    "hashtag",
                    metrics=metrics if metrics else None,
                )
            )

        for el in soup.select(
            "[data-e2e*='search-card-desc'], "
            "[class*='video-card'], [class*='VideoCard'], "
            "[class*='card-desc'], h3, h4, a[title]"
        ):
            text = el.get("title") or el.get_text(strip=True)
            if not text or len(text) < 5 or len(text) > 300:
                continue
            for mention in self._extract_product_mentions(text):
                mk = mention.lower()
                if mk in seen:
                    continue
                seen.add(mk)
                signals.append(_build_signal(mention, "hashtag"))
