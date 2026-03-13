from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.clustering.clusterer import ProductClusterer
from app.collectors import ALL_COLLECTORS
from app.models.signal import RawSignal
from app.normalization.normalizer import ProductNormalizer
from app.schemas.pipelines import PipelineRunResult
from app.scoring.scorer import OpportunityScorer
from app.scoring.trend_tracker import TrendTracker

logger = logging.getLogger(__name__)


class OpportunityPipeline:
    """End-to-end pipeline: collect → normalize → cluster → track history → score."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def run(self) -> PipelineRunResult:
        logger.info("=== Opportunity Pipeline: starting ===")

        signal_ids = await self._collect()
        products_count = await self._normalize(signal_ids)
        clusters_count = await self._cluster()
        history_count = await self._record_history()
        scored_count = await self._score()

        await self.db.commit()

        result = PipelineRunResult(
            signals_collected=len(signal_ids),
            products_normalized=products_count,
            clusters_formed=clusters_count,
            opportunities_scored=scored_count,
        )
        logger.info(
            "=== Opportunity Pipeline: done — %s (history_snapshots=%d) ===",
            result.model_dump(),
            history_count,
        )
        return result

    async def _collect(self) -> list:
        all_signal_ids = []

        for collector_cls in ALL_COLLECTORS:
            try:
                collector = collector_cls()
                raw_signals = await collector.collect()

                for raw in raw_signals:
                    record = RawSignal(**raw.model_dump())
                    self.db.add(record)
                    await self.db.flush()
                    all_signal_ids.append(record.id)

                logger.info(
                    "Collector %s: %d signals",
                    collector_cls.__name__,
                    len(raw_signals),
                )
            except Exception as exc:
                logger.warning(
                    "Collector %s failed — skipping: %s",
                    collector_cls.__name__,
                    exc,
                )
                continue

        logger.info("Collected %d total signals", len(all_signal_ids))
        return all_signal_ids

    async def _normalize(self, signal_ids: list) -> int:
        normalizer = ProductNormalizer()
        count = await normalizer.normalize(self.db, signal_ids=signal_ids)
        return count

    async def _cluster(self) -> int:
        clusterer = ProductClusterer()
        count = await clusterer.cluster(self.db)
        return count

    async def _record_history(self) -> int:
        tracker = TrendTracker()
        count = await tracker.record_snapshots(self.db)
        return count

    async def _score(self) -> int:
        scorer = OpportunityScorer()
        count = await scorer.score(self.db)
        return count
