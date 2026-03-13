"""Performance Tracker — Analytics Layer (STUB).

Reads performance metrics from social media platforms for published
content and aggregates them into actionable signals.

Tracks metrics like:
  - views, likes, comments, shares, saves
  - click-through rate to product links
  - follower growth attributed to content
  - revenue / affiliate conversion (if trackable)

Future public API
-----------------
fetch_metrics(post_id, platform) -> PostMetrics
aggregate_campaign_metrics(campaign_id) -> CampaignMetrics
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class PostMetrics:
    """Performance metrics for a single published post."""

    post_id: str
    platform: str
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    saves: int = 0
    click_through_rate: float = 0.0
    engagement_rate: float = 0.0


@dataclass
class CampaignMetrics:
    """Aggregated metrics across all posts in a campaign."""

    campaign_id: str
    total_views: int = 0
    total_engagement: int = 0
    avg_engagement_rate: float = 0.0
    top_performing_post: str | None = None
    posts: list[PostMetrics] = field(default_factory=list)


async def fetch_metrics(post_id: str, platform: str) -> PostMetrics:
    """Fetch performance metrics for a post. NOT YET IMPLEMENTED."""
    raise NotImplementedError(
        "Performance tracking is not yet implemented. "
        "This will follow the publishing layer."
    )


async def aggregate_campaign_metrics(campaign_id: str) -> CampaignMetrics:
    """Aggregate metrics for a campaign. NOT YET IMPLEMENTED."""
    raise NotImplementedError(
        "Campaign aggregation is not yet implemented."
    )
