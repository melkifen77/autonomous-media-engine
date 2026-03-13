from __future__ import annotations

import asyncio
import logging
from functools import partial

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

SEED_KEYWORDS = [
    "viral product",
    "tiktok made me buy",
    "amazon finds",
    "trending gadget",
    "must have product",
]


class GoogleTrendsCollector(AbstractCollector):
    source = SignalSource.GOOGLE_TRENDS

    async def collect(self) -> list[RawSignalCreate]:
        loop = asyncio.get_running_loop()
        try:
            results = await loop.run_in_executor(None, partial(self._fetch_trends))
        except Exception:
            logger.exception("Google Trends collection failed — returning empty")
            return []
        return results

    def _fetch_trends(self) -> list[RawSignalCreate]:
        from pytrends.request import TrendReq

        signals: list[RawSignalCreate] = []
        pytrends = TrendReq(hl="en-US", tz=360)

        for keyword in SEED_KEYWORDS:
            try:
                results = self._fetch_keyword(pytrends, keyword)
                signals.extend(results)
            except Exception:
                logger.warning("Failed to fetch trends for keyword: %s", keyword)
                continue

        logger.info("Google Trends collected %d signals", len(signals))
        return signals

    @retry(
        retry=retry_if_exception_type(Exception),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=8),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    def _fetch_keyword(self, pytrends, keyword: str) -> list[RawSignalCreate]:
        pytrends.build_payload([keyword], timeframe="now 7-d")
        related = pytrends.related_queries()
        signals: list[RawSignalCreate] = []
        rising = related.get(keyword, {}).get("rising")
        if rising is not None and not rising.empty:
            for _, row in rising.iterrows():
                signals.append(
                    RawSignalCreate(
                        source=SignalSource.GOOGLE_TRENDS,
                        signal_type="rising_query",
                        raw_data={
                            "seed_keyword": keyword,
                            "query": row["query"],
                            "value": int(row["value"]),
                        },
                        product_hint=row["query"],
                    )
                )
        return signals
