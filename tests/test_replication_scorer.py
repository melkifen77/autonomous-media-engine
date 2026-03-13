"""Tests for the creator replication scorer."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.signal import SignalSource
from app.scoring.replication_scorer import score_cluster_replication


def _make_db_with_rows(rows: list[tuple]) -> AsyncMock:
    """Return an AsyncSession mock that returns the given rows from execute()."""
    mock_db = AsyncMock()
    mock_result = MagicMock()
    mock_result.all.return_value = rows
    mock_db.execute.return_value = mock_result
    return mock_db


@pytest.mark.asyncio
async def test_no_signals_returns_zero():
    db = _make_db_with_rows([])
    score = await score_cluster_replication(db, uuid.uuid4(), set())
    assert score == 0.0


@pytest.mark.asyncio
async def test_empty_product_signal_ids():
    db = AsyncMock()
    score = await score_cluster_replication(db, uuid.uuid4(), set())
    assert score == 0.0
    db.execute.assert_not_called()


@pytest.mark.asyncio
async def test_single_reddit_author():
    rows = [
        (SignalSource.REDDIT, {"author": "user1"}, "subreddit_post"),
    ]
    db = _make_db_with_rows(rows)
    score = await score_cluster_replication(db, uuid.uuid4(), {uuid.uuid4()})
    # 1 creator / 5 target = 0.2, no cross-platform bonus
    assert score == pytest.approx(0.2, abs=0.05)


@pytest.mark.asyncio
async def test_three_reddit_authors():
    rows = [
        (SignalSource.REDDIT, {"author": "user1"}, "subreddit_post"),
        (SignalSource.REDDIT, {"author": "user2"}, "subreddit_post"),
        (SignalSource.REDDIT, {"author": "user3"}, "subreddit_post"),
    ]
    db = _make_db_with_rows(rows)
    score = await score_cluster_replication(db, uuid.uuid4(), {uuid.uuid4(), uuid.uuid4(), uuid.uuid4()})
    # 3 / 5 = 0.6, no cross-platform
    assert score == pytest.approx(0.6, abs=0.05)


@pytest.mark.asyncio
async def test_five_plus_creators_returns_max():
    rows = [
        (SignalSource.REDDIT, {"author": f"user{i}"}, "subreddit_post")
        for i in range(6)
    ]
    db = _make_db_with_rows(rows)
    signal_ids = {uuid.uuid4() for _ in range(6)}
    score = await score_cluster_replication(db, uuid.uuid4(), signal_ids)
    # 6 / 5 = 1.2 → capped at 1.0
    assert score == 1.0


@pytest.mark.asyncio
async def test_cross_platform_bonus_applied():
    rows = [
        (SignalSource.REDDIT, {"author": "user1"}, "subreddit_post"),
        (SignalSource.TIKTOK, {"discovery_method": "hashtag", "keyword": "jade roller"}, "tiktok_video"),
    ]
    db = _make_db_with_rows(rows)
    signal_ids = {uuid.uuid4(), uuid.uuid4()}
    score = await score_cluster_replication(db, uuid.uuid4(), signal_ids)
    # 2 creators → 0.4 base, then * 1.2 (cross-platform) * 1.1 (TikTok+Reddit) = 0.528
    assert score > 0.4
    assert score <= 1.0


@pytest.mark.asyncio
async def test_duplicate_authors_not_double_counted():
    rows = [
        (SignalSource.REDDIT, {"author": "user1"}, "subreddit_post"),
        (SignalSource.REDDIT, {"author": "user1"}, "subreddit_post"),
        (SignalSource.REDDIT, {"author": "user1"}, "subreddit_post"),
    ]
    db = _make_db_with_rows(rows)
    signal_ids = {uuid.uuid4()}
    score = await score_cluster_replication(db, uuid.uuid4(), signal_ids)
    # Still only 1 unique creator
    assert score == pytest.approx(0.2, abs=0.05)


@pytest.mark.asyncio
async def test_deleted_author_excluded():
    rows = [
        (SignalSource.REDDIT, {"author": "[deleted]"}, "subreddit_post"),
        (SignalSource.REDDIT, {"author": "AutoModerator"}, "subreddit_post"),
    ]
    db = _make_db_with_rows(rows)
    # Both authors are filtered out — score should be 0 or close to 0
    score = await score_cluster_replication(db, uuid.uuid4(), {uuid.uuid4()})
    # May use permalink fallback if available, but these have none
    assert score == 0.0


@pytest.mark.asyncio
async def test_google_trends_signal_counted():
    rows = [
        (SignalSource.GOOGLE_TRENDS, {"query": "air fryer"}, "google_trends"),
    ]
    db = _make_db_with_rows(rows)
    score = await score_cluster_replication(db, uuid.uuid4(), {uuid.uuid4()})
    # 1 creator signal → 0.2, no cross-platform
    assert score == pytest.approx(0.2, abs=0.05)


@pytest.mark.asyncio
async def test_score_capped_at_one():
    rows = [
        (SignalSource.REDDIT, {"author": f"user{i}"}, "subreddit_post")
        for i in range(10)
    ] + [
        (SignalSource.TIKTOK, {"discovery_method": "hashtag", "keyword": f"kw{i}"}, "tiktok")
        for i in range(10)
    ]
    db = _make_db_with_rows(rows)
    signal_ids = {uuid.uuid4() for _ in range(20)}
    score = await score_cluster_replication(db, uuid.uuid4(), signal_ids)
    assert score == 1.0
