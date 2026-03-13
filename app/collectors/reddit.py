from __future__ import annotations

import logging

import httpx
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.collectors.base import AbstractCollector
from app.models.signal import SignalSource
from app.schemas.signals import RawSignalCreate

logger = logging.getLogger(__name__)

SUBREDDITS = [
    "BuyItForLife",
    "shutupandtakemymoney",
    "gadgets",
    "ProductPorn",
    "cooltools",
]

REDDIT_JSON_HEADERS = {"User-Agent": "ame-collector/0.1"}


class RedditCollector(AbstractCollector):
    source = SignalSource.REDDIT

    async def collect(self) -> list[RawSignalCreate]:
        signals: list[RawSignalCreate] = []

        async with httpx.AsyncClient(headers=REDDIT_JSON_HEADERS, timeout=15) as client:
            for sub in SUBREDDITS:
                try:
                    data = await self._fetch_subreddit(client, sub)
                    for child in data.get("data", {}).get("children", []):
                        post = child.get("data", {})
                        title = post.get("title", "")
                        signals.append(
                            RawSignalCreate(
                                source=SignalSource.REDDIT,
                                signal_type="subreddit_post",
                                raw_data={
                                    "subreddit": sub,
                                    "title": title,
                                    "score": post.get("score", 0),
                                    "num_comments": post.get("num_comments", 0),
                                    "url": post.get("url", ""),
                                    "permalink": post.get("permalink", ""),
                                    "created_utc": post.get("created_utc"),
                                    "author": post.get("author", ""),
                                },
                                product_hint=title,
                            )
                        )
                except Exception as exc:
                    logger.warning("Failed to fetch r/%s after retries: %s", sub, exc)
                    continue

        logger.info("Reddit collected %d signals", len(signals))
        return signals

    @retry(
        retry=retry_if_exception_type((httpx.RequestError, httpx.TimeoutException)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=8),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    async def _fetch_subreddit(self, client: httpx.AsyncClient, sub: str) -> dict:
        resp = await client.get(
            f"https://www.reddit.com/r/{sub}/hot.json",
            params={"limit": 25},
        )
        resp.raise_for_status()
        return resp.json()
