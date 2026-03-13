"""API tests for the /api/opportunities endpoints.

Tests:
  - Duplicate brief creation returns 409
  - Missing opportunity returns 404
  - Happy-path brief creation returns 200
  - list_opportunities returns 200 with list
  - limit=0 returns 422 (validation error)
  - get_opportunity_detail with missing id returns 404
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from unittest.mock import MagicMock

from app.models.opportunity import MarketStage
from tests.conftest import make_cluster, make_score


def _mock_result(value):
    """Wrap a value in a mock that mimics sqlalchemy ScalarResult."""
    r = MagicMock()
    r.scalars.return_value.all.return_value = [value] if value is not None else []
    r.scalar_one_or_none.return_value = value
    r.scalars.return_value.first.return_value = value
    return r


class TestListOpportunities:
    def test_returns_200_list(self, test_client, mock_db):
        mock_db.execute.return_value = _mock_result(None)
        mock_db.execute.return_value.scalars.return_value.all.return_value = []

        resp = test_client.get("/api/opportunities")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_limit_zero_returns_422(self, test_client):
        resp = test_client.get("/api/opportunities?limit=0")
        assert resp.status_code == 422


class TestGetOpportunityDetail:
    def test_missing_id_returns_404(self, test_client, mock_db):
        # execute returns empty
        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = result

        resp = test_client.get(f"/api/opportunities/{uuid.uuid4()}")
        assert resp.status_code == 404


class TestCreateBrief:
    def test_missing_opportunity_returns_404(self, test_client, mock_db):
        mock_db.get.return_value = None

        resp = test_client.post(
            f"/api/opportunities/{uuid.uuid4()}/brief",
            json={
                "summary": "Test",
                "rationale": "Test rationale",
                "recommended_action": "Do it",
                "confidence": 0.8,
            },
        )
        assert resp.status_code == 404

    def test_duplicate_brief_returns_409(self, test_client, mock_db):
        cluster = make_cluster("portable juicer")
        score = make_score(cluster)
        mock_db.get.return_value = score

        # Simulate existing brief found
        existing_result = MagicMock()
        existing_brief = MagicMock()
        existing_result.scalar_one_or_none.return_value = existing_brief
        mock_db.execute.return_value = existing_result

        resp = test_client.post(
            f"/api/opportunities/{score.id}/brief",
            json={
                "summary": "Duplicate",
                "rationale": "Already exists",
                "recommended_action": "Skip",
                "confidence": 0.7,
            },
        )
        assert resp.status_code == 409
        assert "already exists" in resp.json()["detail"].lower()

    def test_happy_path_returns_200(self, test_client, mock_db):
        from datetime import datetime, timezone

        cluster = make_cluster("electric pepper grinder")
        score = make_score(cluster)
        mock_db.get.return_value = score

        # No existing brief
        no_brief_result = MagicMock()
        no_brief_result.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = no_brief_result

        brief_id = uuid.uuid4()

        async def _refresh(obj):
            obj.id = brief_id
            obj.score_id = score.id
            obj.summary = "Trending kitchen gadget"
            obj.rationale = "High social velocity"
            obj.recommended_action = "Create TikTok video"
            obj.confidence = 0.85
            obj.generated_at = datetime.now(timezone.utc)

        mock_db.refresh.side_effect = _refresh

        resp = test_client.post(
            f"/api/opportunities/{score.id}/brief",
            json={
                "summary": "Trending kitchen gadget",
                "rationale": "High social velocity",
                "recommended_action": "Create TikTok video",
                "confidence": 0.85,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["confidence"] == 0.85
