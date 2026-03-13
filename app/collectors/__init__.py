from app.collectors.amazon_bestseller_collector import AmazonBestsellerCollector
from app.collectors.base import AbstractCollector
from app.collectors.google_trends import GoogleTrendsCollector
from app.collectors.reddit import RedditCollector
from app.collectors.tiktok_creative_center import TikTokCreativeCenterCollector

ALL_COLLECTORS: list[type[AbstractCollector]] = [
    GoogleTrendsCollector,
    RedditCollector,
    TikTokCreativeCenterCollector,
    AmazonBestsellerCollector,
]

__all__ = [
    "AbstractCollector",
    "GoogleTrendsCollector",
    "RedditCollector",
    "TikTokCreativeCenterCollector",
    "AmazonBestsellerCollector",
    "ALL_COLLECTORS",
]
