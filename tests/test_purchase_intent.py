"""Tests for the enhanced purchase intent scorer with phrase detection."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.scoring.purchase_intent import (
    _score_signal_hashtags,
    _score_text_phrases,
    score_cluster_intent,
)


class TestScoreTextPhrases:
    def test_where_can_i_buy_detected(self):
        score = _score_text_phrases("Where can I buy this?")
        assert score > 0.5

    def test_ordered_this_detected(self):
        score = _score_text_phrases("Just ordered this yesterday")
        assert score > 0.5

    def test_link_detected(self):
        score = _score_text_phrases("Can you drop the link?")
        assert score > 0.0

    def test_amazon_link_detected(self):
        score = _score_text_phrases("What's the amazon link for this?")
        assert score > 0.5

    def test_need_this_detected(self):
        score = _score_text_phrases("I need this in my life")
        assert score > 0.0

    def test_empty_text_returns_zero(self):
        assert _score_text_phrases("") == 0.0

    def test_irrelevant_text_returns_zero(self):
        assert _score_text_phrases("The weather is nice today") == 0.0

    def test_case_insensitive(self):
        lower = _score_text_phrases("where can i buy this")
        upper = _score_text_phrases("WHERE CAN I BUY THIS")
        assert lower > 0.0
        assert upper > 0.0

    def test_score_capped_at_contribution_limit(self):
        # Even with many phrases, the per-signal score should be bounded
        text = "where can i buy this amazon link just ordered need this i need this"
        score = _score_text_phrases(text)
        assert score <= 0.7  # _PHRASE_WEIGHT_CONTRIBUTION cap

    def test_adding_to_cart_detected(self):
        score = _score_text_phrases("adding to cart right now")
        assert score > 0.5


class TestScoreSignalHashtags:
    def test_strong_hashtag(self):
        score = _score_signal_hashtags({"hashtags": ["#tiktokmademebuyit"]})
        assert score >= 1.0

    def test_commercial_hashtag(self):
        score = _score_signal_hashtags({"hashtags": ["#amazonfind"]})
        assert score == pytest.approx(0.7)

    def test_discovery_hashtag(self):
        score = _score_signal_hashtags({"hashtags": ["#unboxing"]})
        assert score == pytest.approx(0.4)

    def test_no_hashtags_returns_zero(self):
        assert _score_signal_hashtags({}) == 0.0

    def test_multiple_hashtags_accumulate(self):
        score = _score_signal_hashtags({"hashtags": ["#tiktokmademebuyit", "#amazonfind"]})
        assert score >= 1.7


def _make_db_with_rows(rows):
    mock_db = AsyncMock()
    mock_result = MagicMock()
    mock_result.all.return_value = rows
    mock_db.execute.return_value = mock_result
    return mock_db


@pytest.mark.asyncio
async def test_score_cluster_intent_phrase_detection():
    """Phrases in product_hint should boost the intent score above zero."""
    rows = [
        ({"hashtags": []}, "subreddit_post", "where can I buy this jade roller"),
    ]
    db = _make_db_with_rows(rows)
    score = await score_cluster_intent(db, uuid.uuid4(), {uuid.uuid4()})
    assert score > 0.0


@pytest.mark.asyncio
async def test_score_cluster_intent_empty_ids():
    db = AsyncMock()
    score = await score_cluster_intent(db, uuid.uuid4(), set())
    assert score == 0.0
    db.execute.assert_not_called()


@pytest.mark.asyncio
async def test_score_cluster_intent_capped_at_one():
    rows = [
        (
            {"hashtags": ["#tiktokmademebuyit", "#addtocart", "#amazonfind"]},
            "tiktok_video_trend",
            "where can I buy this? just ordered. amazon link please. need this.",
        )
    ]
    db = _make_db_with_rows(rows)
    score = await score_cluster_intent(db, uuid.uuid4(), {uuid.uuid4()})
    assert 0.0 <= score <= 1.0
