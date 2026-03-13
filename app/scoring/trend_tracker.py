"""Time-series trend tracker.

Records per-cluster signal snapshots every pipeline run and computes
growth metrics from the accumulated history.  These metrics feed into
the scorer so that opportunity ranking reflects true temporal momentum
rather than a single-run snapshot.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.product import NormalizedProduct, ProductCluster
from app.models.signal import RawSignal
from app.models.trend import TrendSignalHistory

logger = logging.getLogger(__name__)

HISTORY_WINDOW = 10  # max snapshots to consider for growth calculation


class TrendTracker:
    async def record_snapshots(self, db: AsyncSession) -> int:
        """Append one TrendSignalHistory row per cluster with current metrics.

        Returns the number of snapshots recorded.
        """
        result = await db.execute(select(ProductCluster))
        clusters = result.scalars().all()

        if not clusters:
            return 0

        now = datetime.now(timezone.utc)
        recorded = 0

        for cluster in clusters:
            signal_count, engagement_sum, source_count = await self._cluster_snapshot(
                db, cluster
            )
            snapshot = TrendSignalHistory(
                cluster_id=cluster.id,
                recorded_at=now,
                signal_count=signal_count,
                engagement_sum=engagement_sum,
                source_count=source_count,
            )
            db.add(snapshot)
            recorded += 1

        await db.flush()
        logger.info("Recorded %d trend history snapshots", recorded)
        return recorded

    async def compute_growth_metrics(
        self, db: AsyncSession, cluster_id
    ) -> dict:
        """Compute growth metrics from the last N history snapshots.

        Returns:
            signal_growth_rate:        change ratio of signal_count
            signal_acceleration:       change in growth rate (2nd derivative)
            engagement_growth:         change ratio of engagement_sum
            source_diversity_change:   delta in source_count
            history_depth:             number of snapshots available
        """
        q = (
            select(TrendSignalHistory)
            .where(TrendSignalHistory.cluster_id == cluster_id)
            .order_by(TrendSignalHistory.recorded_at.desc())
            .limit(HISTORY_WINDOW)
        )
        rows = list((await db.execute(q)).scalars().all())

        default = {
            "signal_growth_rate": 0.0,
            "signal_acceleration": 0.0,
            "engagement_growth": 0.0,
            "source_diversity_change": 0.0,
            "history_depth": len(rows),
        }

        if len(rows) < 2:
            return default

        # Rows are newest-first; reverse for chronological order
        rows.reverse()

        latest = rows[-1]
        previous = rows[-2]

        prev_signal = max(previous.signal_count, 1)
        signal_growth_rate = (latest.signal_count - previous.signal_count) / prev_signal

        prev_eng = max(previous.engagement_sum, 1.0)
        engagement_growth = (latest.engagement_sum - previous.engagement_sum) / prev_eng

        source_diversity_change = latest.source_count - previous.source_count

        # Acceleration: compare the two most recent growth deltas
        signal_acceleration = 0.0
        if len(rows) >= 3:
            even_older = rows[-3]
            older_growth = (
                (previous.signal_count - even_older.signal_count)
                / max(even_older.signal_count, 1)
            )
            signal_acceleration = signal_growth_rate - older_growth

        return {
            "signal_growth_rate": round(signal_growth_rate, 4),
            "signal_acceleration": round(signal_acceleration, 4),
            "engagement_growth": round(engagement_growth, 4),
            "source_diversity_change": source_diversity_change,
            "history_depth": len(rows),
        }

    async def _cluster_snapshot(
        self, db: AsyncSession, cluster: ProductCluster
    ) -> tuple[int, float, int]:
        """Return (signal_count, engagement_sum, source_count) for a cluster."""
        product_signal_ids_q = select(NormalizedProduct.raw_signal_id).where(
            NormalizedProduct.cluster_id == cluster.id
        )
        product_signal_ids = set(
            (await db.execute(product_signal_ids_q)).scalars().all()
        )

        signal_count = len(product_signal_ids)

        if not product_signal_ids:
            return 0, 0.0, 0

        # Source count
        sources_q = (
            select(RawSignal.source)
            .where(RawSignal.id.in_(product_signal_ids))
            .distinct()
        )
        source_count = len(
            list((await db.execute(sources_q)).scalars().all())
        )

        # Engagement sum: extract numeric engagement metrics from raw_data
        signals_q = select(RawSignal.raw_data).where(
            RawSignal.id.in_(product_signal_ids)
        )
        raw_data_rows = (await db.execute(signals_q)).scalars().all()

        engagement_sum = 0.0
        for data in raw_data_rows:
            if not data:
                continue
            for key in ("video_views", "video_likes", "views", "likes", "rank"):
                val = data.get(key)
                if isinstance(val, (int, float)):
                    engagement_sum += val

        # If no explicit engagement data, use signal_count as a proxy
        if engagement_sum == 0.0:
            engagement_sum = float(signal_count)

        return signal_count, engagement_sum, source_count
