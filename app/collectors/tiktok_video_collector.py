"""TikTok Video Trend Collector.

Emits video-level social signals (signal_type="tiktok_video_trend") by
scraping TikTok hashtag pages and keyword search results.

Unlike the TikTokTrendCollector, which treats keywords as the signal unit,
this collector treats each *video card* as a signal unit and extracts one
or more product candidates from its caption and hashtags.  This produces
richer engagement metadata (views, likes, creator, publish_time) that
feeds stronger velocity and acceleration signals into the scorer.

Each source runs independently; one failure does not prevent the others.
"""

from __future__ import annotations

import asyncio
import logging
import re
from urllib.parse import quote_plus

import httpx
from bs4 import BeautifulSoup

from app.collectors.base import AbstractCollector
from app.entity_resolution.canonicalizer import canonicalize
from app.entity_resolution.extractor import has_noise_patterns, is_product_candidate
from app.models.signal import SignalSource
from app.schemas.signals import RawSignalCreate

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------ #
# Constants                                                           #
# ------------------------------------------------------------------ #

HASHTAG_URL = "https://www.tiktok.com/tag/{tag}"
SEARCH_URL = "https://www.tiktok.com/search?q={query}"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

PRODUCT_HASHTAGS = [
    "tiktokmademebuyit",
    "amazonfind",
    "viralgadget",
    "beautyhack",
    "kitchengadget",
    "homehack",
    "gadgetreview",
    "productreview",
    "mustbuy",
    "viralproduct",
]

SEED_QUERIES = [
    "viral product 2024",
    "tiktok made me buy it",
    "best gadget",
    "beauty tool viral",
    "kitchen gadget hack",
    "home organizer viral",
    "cleaning gadget tiktok",
    "aesthetic room product",
]

MAX_RETRIES = 3
RETRY_BASE_DELAY = 1.0
REQUEST_TIMEOUT = 15
MAX_CANDIDATES_PER_VIDEO = 3

_VIDEO_ID_RE = re.compile(r"/video/(\d+)")
_CAMELCASE_RE = re.compile(r"(?<=[a-z])(?=[A-Z])")


# ------------------------------------------------------------------ #
# Helpers                                                             #
# ------------------------------------------------------------------ #

def _extract_video_id(url: str) -> str | None:
    """Return the TikTok video ID from a URL, or None."""
    m = _VIDEO_ID_RE.search(url)
    return m.group(1) if m else None


def _parse_count(text: str) -> int | None:
    """Parse shorthand counts like '5.4M', '320K', '12.1B'."""
    m = re.search(r"([\d.]+)\s*([KMBkmb])?", text.replace(",", ""))
    if not m:
        return None
    num = float(m.group(1))
    suffix = (m.group(2) or "").upper()
    multipliers = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}
    return int(num * multipliers.get(suffix, 1))


def _extract_candidates(caption: str, raw_hashtags: list[str]) -> list[str]:
    """Extract canonical product candidates from video caption and hashtag list.

    Hashtags are tried first (short, high signal); the caption is used as a
    fallback if no hashtag yields a valid product.
    """
    candidates: list[str] = []

    for tag in raw_hashtags:
        spaced = _CAMELCASE_RE.sub(" ", tag).lower().strip()
        canon = canonicalize(spaced)
        if canon and is_product_candidate(canon) and canon not in candidates:
            candidates.append(canon)
        if len(candidates) >= MAX_CANDIDATES_PER_VIDEO:
            return candidates

    if not candidates and caption and not has_noise_patterns(caption):
        canon = canonicalize(caption)
        if canon and is_product_candidate(canon):
            candidates.append(canon)

    return candidates[:MAX_CANDIDATES_PER_VIDEO]


async def _fetch_with_retry(
    client: httpx.AsyncClient,
    url: str,
    max_retries: int = MAX_RETRIES,
) -> httpx.Response | None:
    """GET *url* with exponential backoff. Returns None after all retries."""
    for attempt in range(max_retries):
        try:
            resp = await client.get(url)
            resp.raise_for_status()
            return resp
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                delay = RETRY_BASE_DELAY * (2 ** attempt)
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
            delay = RETRY_BASE_DELAY * (2 ** attempt)
            logger.warning(
                "Request failed for %s — retrying in %.1fs (attempt %d/%d)",
                url, delay, attempt + 1, max_retries,
            )
            await asyncio.sleep(delay)

    logger.warning("All %d retries exhausted for %s", max_retries, url)
    return None


# ------------------------------------------------------------------ #
# Video card parsing                                                  #
# ------------------------------------------------------------------ #

class _VideoCard:
    """Parsed data from a single TikTok video card element."""

    __slots__ = (
        "video_id", "caption", "hashtags",
        "views", "likes", "creator", "publish_time",
    )

    def __init__(self) -> None:
        self.video_id: str | None = None
        self.caption: str = ""
        self.hashtags: list[str] = []
        self.views: int | None = None
        self.likes: int | None = None
        self.creator: str | None = None
        self.publish_time: str | None = None


def _parse_video_cards(html: str, source_url: str) -> list[_VideoCard]:
    """Extract video card metadata from a TikTok search/hashtag HTML page."""
    soup = BeautifulSoup(html, "lxml")
    cards: list[_VideoCard] = []

    # TikTok is heavily JS-rendered; we fish for any card-like containers
    containers = soup.select(
        "[data-e2e*='search-card'], "
        "[data-e2e*='video-card'], "
        "[class*='DivVideoCard'], "
        "[class*='video-card'], "
        "[class*='VideoCard'], "
        "article"
    ) or soup.select("div[class]")

    for container in containers:
        card = _VideoCard()

        # Video ID / dedup key from any /video/ID link
        for a in container.select("a[href*='/video/']"):
            href = a.get("href", "")
            vid = _extract_video_id(href)
            if vid:
                card.video_id = vid
                break

        # Caption / title text
        for sel in (
            "[data-e2e*='desc']",
            "[class*='video-desc']",
            "[class*='VideoDesc']",
            "a[title]",
            "h3",
            "h4",
        ):
            el = container.select_one(sel)
            if el:
                text = el.get("title") or el.get_text(strip=True)
                if text and 4 < len(text) < 300:
                    card.caption = text
                    break

        # Hashtags from caption
        card.hashtags = re.findall(r"#(\w{3,})", card.caption)

        # View count
        for sel in (
            "[data-e2e='video-views']",
            "[class*='video-count']",
            "[class*='PlayCount']",
            "[class*='play-count']",
        ):
            el = container.select_one(sel)
            if el:
                count = _parse_count(el.get_text(strip=True))
                if count:
                    card.views = count
                    break

        # Like count
        for sel in (
            "[data-e2e='video-likes']",
            "[class*='like-count']",
            "[class*='LikeCount']",
            "[class*='DiggCount']",
        ):
            el = container.select_one(sel)
            if el:
                count = _parse_count(el.get_text(strip=True))
                if count:
                    card.likes = count
                    break

        # Creator username
        for sel in (
            "[data-e2e='video-author-uniqueid']",
            "[class*='author-uniqueid']",
            "[class*='AuthorUniqueId']",
            "[class*='author-name']",
        ):
            el = container.select_one(sel)
            if el:
                name = el.get_text(strip=True)
                if name:
                    card.creator = name if name.startswith("@") else f"@{name}"
                    break

        # Publish time
        time_el = container.select_one("time[datetime]")
        if time_el:
            card.publish_time = time_el.get("datetime")

        # Only keep cards that have at least a caption
        if card.caption:
            cards.append(card)

    return cards


# ------------------------------------------------------------------ #
# Collector                                                           #
# ------------------------------------------------------------------ #

class TikTokVideoCollector(AbstractCollector):
    """Video-level TikTok trend signal collector.

    Scrapes TikTok hashtag pages and keyword search results.  For each
    video card found, it extracts product candidates from the caption and
    hashtag list using the entity resolution layer, then emits one
    RawSignal per candidate carrying the full video engagement metadata.

    signal_type = "tiktok_video_trend"
    """

    source = SignalSource.TIKTOK

    async def collect(self) -> list[RawSignalCreate]:
        signals: list[RawSignalCreate] = []
        seen_video_ids: set[str] = set()

        async with httpx.AsyncClient(
            headers=HEADERS, timeout=REQUEST_TIMEOUT, follow_redirects=True
        ) as client:
            await self._collect_from_hashtags(client, signals, seen_video_ids)
            await self._collect_from_search(client, signals, seen_video_ids)

        logger.info("TikTok video collector produced %d signals", len(signals))
        return signals

    # ------------------------------------------------------------------
    # Source 1: Hashtag trend pages
    # ------------------------------------------------------------------

    async def _collect_from_hashtags(
        self,
        client: httpx.AsyncClient,
        signals: list[RawSignalCreate],
        seen_video_ids: set[str],
    ) -> None:
        for tag in PRODUCT_HASHTAGS:
            try:
                url = HASHTAG_URL.format(tag=tag)
                resp = await _fetch_with_retry(client, url)
                if resp is None:
                    continue
                self._process_page(resp.text, url, "hashtag", signals, seen_video_ids)
                await asyncio.sleep(0.5)
            except Exception:
                logger.warning("TikTok hashtag page failed for #%s — skipping", tag)

    # ------------------------------------------------------------------
    # Source 2: Keyword search pages
    # ------------------------------------------------------------------

    async def _collect_from_search(
        self,
        client: httpx.AsyncClient,
        signals: list[RawSignalCreate],
        seen_video_ids: set[str],
    ) -> None:
        for query in SEED_QUERIES:
            try:
                url = SEARCH_URL.format(query=quote_plus(query))
                resp = await _fetch_with_retry(client, url)
                if resp is None:
                    continue
                self._process_page(resp.text, url, "search", signals, seen_video_ids)
                await asyncio.sleep(0.5)
            except Exception:
                logger.warning("TikTok search failed for %r — skipping", query)

    # ------------------------------------------------------------------
    # Shared page processor
    # ------------------------------------------------------------------

    def _process_page(
        self,
        html: str,
        source_url: str,
        discovery_method: str,
        signals: list[RawSignalCreate],
        seen_video_ids: set[str],
    ) -> None:
        cards = _parse_video_cards(html, source_url)

        for card in cards:
            # Dedup by video ID; fall back to a hash of the caption
            dedup_key = card.video_id or str(hash(card.caption))
            if dedup_key in seen_video_ids:
                continue
            seen_video_ids.add(dedup_key)

            candidates = _extract_candidates(card.caption, card.hashtags)
            if not candidates:
                continue

            for product in candidates:
                signals.append(
                    self._build_signal(card, product, discovery_method)
                )

    def _build_signal(
        self,
        card: _VideoCard,
        product: str,
        discovery_method: str,
    ) -> RawSignalCreate:
        raw_data: dict = {
            "product_name": product,
            "keyword": product,
            "discovery_method": discovery_method,
            "hashtags": [f"#{t}" for t in card.hashtags],
        }
        if card.views is not None:
            raw_data["video_views"] = card.views
        if card.likes is not None:
            raw_data["video_likes"] = card.likes
        if card.creator:
            raw_data["creator"] = card.creator
        if card.publish_time:
            raw_data["publish_time"] = card.publish_time

        return RawSignalCreate(
            source=SignalSource.TIKTOK,
            signal_type="tiktok_video_trend",
            raw_data=raw_data,
            product_hint=product,
        )
