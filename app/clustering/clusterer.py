"""Product cluster resolution.

Clusters are keyed by Jaccard token-similarity rather than exact canonical
name.  Any unassigned NormalizedProduct whose token set overlaps an existing
cluster's token set by >= SIMILARITY_THRESHOLD is merged into that cluster.
Otherwise a new cluster is created, keyed by the product's canonical name.

This ensures that near-synonyms like:
    "portable heated lunch box"
    "electric lunch heater"
    "self heating lunch box"
all collapse into a single cluster.
"""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.product import NormalizedProduct, ProductCluster

logger = logging.getLogger(__name__)

SIMILARITY_THRESHOLD = 0.5


# ------------------------------------------------------------------ #
# Helpers                                                             #
# ------------------------------------------------------------------ #

def _tokens(name: str) -> frozenset[str]:
    """Return the lowercased token set for a canonical product name."""
    return frozenset(name.lower().split())


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    """Jaccard similarity between two token sets."""
    union = a | b
    if not union:
        return 1.0
    return len(a & b) / len(union)


def _best_match(
    product_tokens: frozenset[str],
    index: list[tuple[frozenset[str], ProductCluster]],
) -> ProductCluster | None:
    """Return the highest-scoring cluster with similarity >= SIMILARITY_THRESHOLD."""
    best_score, best_cluster = 0.0, None
    for cluster_tokens, cluster in index:
        score = _jaccard(product_tokens, cluster_tokens)
        if score >= SIMILARITY_THRESHOLD and score > best_score:
            best_score = score
            best_cluster = cluster
    return best_cluster


# ------------------------------------------------------------------ #
# Clusterer                                                           #
# ------------------------------------------------------------------ #

class ProductClusterer:
    async def cluster(self, db: AsyncSession) -> int:
        """Assign unassigned NormalizedProducts to ProductClusters.

        Uses Jaccard token-similarity (threshold = 0.5) to merge products
        that represent the same concept into an existing cluster.  Creates
        a new cluster only when no sufficiently similar cluster exists.

        Returns the number of *new* clusters created.
        """
        result = await db.execute(
            select(NormalizedProduct).where(NormalizedProduct.cluster_id.is_(None))
        )
        unassigned = result.scalars().all()

        if not unassigned:
            logger.info("No unassigned products to cluster")
            return 0

        # Build a similarity index from all existing clusters
        all_clusters_q = await db.execute(select(ProductCluster))
        cluster_index: list[tuple[frozenset[str], ProductCluster]] = [
            (_tokens(c.canonical_name), c)
            for c in all_clusters_q.scalars().all()
        ]

        new_clusters = 0
        for product in unassigned:
            product_tokens = _tokens(product.name)
            matched = _best_match(product_tokens, cluster_index)

            if matched:
                cluster = matched
            else:
                cluster = ProductCluster(
                    canonical_name=product.name,
                    category=product.category,
                    product_count=0,
                )
                db.add(cluster)
                await db.flush()
                cluster_index.append((_tokens(cluster.canonical_name), cluster))
                new_clusters += 1

            product.cluster_id = cluster.id

        await self._refresh_cluster_counts(db)
        logger.info(
            "Assigned %d products across clusters (%d new clusters created)",
            len(unassigned),
            new_clusters,
        )
        return new_clusters

    async def _refresh_cluster_counts(self, db: AsyncSession) -> None:
        """Recompute product_count for every cluster that has members."""
        subq = (
            select(
                NormalizedProduct.cluster_id,
                func.count().label("cnt"),
            )
            .where(NormalizedProduct.cluster_id.is_not(None))
            .group_by(NormalizedProduct.cluster_id)
            .subquery()
        )
        result = await db.execute(select(subq.c.cluster_id, subq.c.cnt))
        for cluster_id, count in result.all():
            cluster = await db.get(ProductCluster, cluster_id)
            if cluster:
                cluster.product_count = count
