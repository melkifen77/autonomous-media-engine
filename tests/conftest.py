"""Shared pytest fixtures and factory helpers for the test suite.

API tests mock the database dependency rather than spinning up a real DB,
avoiding JSONB/SQLite incompatibility and keeping tests fast and hermetic.
Factory helpers return MagicMock objects that look like SQLAlchemy models.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.main import app
from app.models.opportunity import MarketStage


# ---------------------------------------------------------------------------
# Factory helpers — use MagicMock to avoid SQLAlchemy ORM initialization
# ---------------------------------------------------------------------------


def make_cluster(
    canonical_name: str = "electric lint remover",
    cluster_id: uuid.UUID | None = None,
) -> MagicMock:
    """Return a MagicMock that resembles a ProductCluster ORM object."""
    cluster = MagicMock()
    cluster.id = cluster_id or uuid.uuid4()
    cluster.canonical_name = canonical_name
    cluster.product_count = 5
    cluster.category = None
    cluster.first_seen = datetime.now(timezone.utc)
    cluster.last_seen = datetime.now(timezone.utc)
    cluster.created_at = datetime.now(timezone.utc)
    cluster.updated_at = datetime.now(timezone.utc)
    return cluster


def make_score(
    cluster: MagicMock,
    market_stage: MarketStage = MarketStage.EMERGING,
    composite_score: float = 0.6,
    score_breakdown: dict | None = None,
    score_id: uuid.UUID | None = None,
) -> MagicMock:
    """Return a MagicMock that resembles an OpportunityScore ORM object."""
    score = MagicMock()
    score.id = score_id or uuid.uuid4()
    score.cluster_id = cluster.id
    score.cluster = cluster
    score.signal_volume = 10.0
    score.signal_velocity = 2.0
    score.source_diversity = 0.5
    score.trend_acceleration = 0.4
    score.composite_score = composite_score
    score.market_stage = market_stage
    score.score_breakdown = score_breakdown or {
        "content_narrative_score": 0.6,
        "dropship_viability": 0.5,
        "purchase_intent_score": 0.4,
        "content_potential": 0.7,
        "evergreen_penalty": 0.1,
        "narrative_archetype": "kitchen_hack",
        "trend_acceleration": 0.4,
        "freshness": 0.7,
    }
    score.scored_at = datetime.now(timezone.utc)
    score.created_at = datetime.now(timezone.utc)
    score.updated_at = datetime.now(timezone.utc)
    score.brief = None
    return score


# ---------------------------------------------------------------------------
# Test client with mocked DB
# ---------------------------------------------------------------------------


def _make_mock_db() -> AsyncMock:
    """Return a minimal AsyncSession mock suitable for FastAPI dependency injection."""
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock()
    mock_db.get = AsyncMock(return_value=None)
    mock_db.add = MagicMock()
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()
    mock_db.flush = AsyncMock()
    return mock_db


@pytest.fixture
def mock_db() -> AsyncMock:
    return _make_mock_db()


@pytest.fixture
def test_client(mock_db: AsyncMock):
    """FastAPI TestClient with DB dependency mocked."""

    async def _override():
        yield mock_db

    app.dependency_overrides[get_db] = _override
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client
    app.dependency_overrides.clear()
