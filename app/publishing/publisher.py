"""Publisher — Distribution Layer (STUB).

Handles posting content to social media platforms (TikTok, Instagram
Reels, YouTube Shorts). Manages scheduling, rate-limiting, and
platform-specific formatting.

Future public API
-----------------
publish(asset, platform, schedule_at) -> PostResult
list_scheduled() -> list[ScheduledPost]
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class PostResult:
    """Result of a publishing operation."""

    platform: str
    post_id: str | None = None
    url: str | None = None
    status: str = "pending"
    published_at: datetime | None = None
    error: str | None = None


@dataclass
class ScheduledPost:
    """A post scheduled for future publishing."""

    asset_id: str
    platform: str
    scheduled_at: datetime
    status: str = "scheduled"


async def publish(
    asset_id: str,
    platform: str,
    schedule_at: datetime | None = None,
) -> PostResult:
    """Publish or schedule a content asset. NOT YET IMPLEMENTED."""
    raise NotImplementedError(
        "Publishing is not yet implemented. "
        "This will follow the creative pipeline."
    )
