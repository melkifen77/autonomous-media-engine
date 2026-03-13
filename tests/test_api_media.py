"""API tests for the /api/media endpoints.

Tests:
  - /top-opportunities returns 200 with a list
  - limit=0 returns 422
  - /opportunities/{id}/hooks returns 404 for unknown id
  - /opportunities/{id}/hooks returns hooks for a valid opportunity
  - max_hooks limit is respected
  - max_hooks=0 returns 422
  - platform param sets target_platform on hooks
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.models.opportunity import MarketStage
from tests.conftest import make_cluster, make_score


def _empty_execute():
    r = MagicMock()
    r.scalar_one_or_none.return_value = None
    r.scalars.return_value.all.return_value = []
    return r


class TestTopOpportunities:
    def test_returns_200_list(self, test_client, mock_db):
        with patch(
            "app.api.media.select_top_media_opportunities",
            new_callable=AsyncMock,
            return_value=[],
        ):
            resp = test_client.get("/api/media/top-opportunities")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_limit_zero_returns_422(self, test_client):
        resp = test_client.get("/api/media/top-opportunities?limit=0")
        assert resp.status_code == 422

    def test_server_error_returns_500(self, test_client, mock_db):
        with patch(
            "app.api.media.select_top_media_opportunities",
            new_callable=AsyncMock,
            side_effect=RuntimeError("DB exploded"),
        ):
            resp = test_client.get("/api/media/top-opportunities")
        assert resp.status_code == 500


class TestOpportunityHooks:
    def test_unknown_id_returns_404(self, test_client, mock_db):
        mock_db.execute.return_value = _empty_execute()

        resp = test_client.get(f"/api/media/opportunities/{uuid.uuid4()}/hooks")
        assert resp.status_code == 404

    def test_happy_path_returns_hooks(self, test_client, mock_db):
        cluster = make_cluster("jade roller massager")
        score = make_score(
            cluster,
            market_stage=MarketStage.EARLY_VIRAL,
            composite_score=0.78,
        )

        result = MagicMock()
        result.scalar_one_or_none.return_value = score
        mock_db.execute.return_value = result

        resp = test_client.get(f"/api/media/opportunities/{score.id}/hooks")
        assert resp.status_code == 200
        data = resp.json()
        assert data["opportunity_id"] == str(score.id)
        assert data["canonical_name"] == "jade roller massager"
        assert isinstance(data["hooks"], list)
        assert len(data["hooks"]) > 0

    def test_max_hooks_respected(self, test_client, mock_db):
        cluster = make_cluster("portable neck fan")
        score = make_score(cluster)

        result = MagicMock()
        result.scalar_one_or_none.return_value = score
        mock_db.execute.return_value = result

        resp = test_client.get(
            f"/api/media/opportunities/{score.id}/hooks?max_hooks=3"
        )
        assert resp.status_code == 200
        assert len(resp.json()["hooks"]) <= 3

    def test_max_hooks_zero_returns_422(self, test_client, mock_db):
        cluster = make_cluster("heated eye mask")
        score = make_score(cluster)

        result = MagicMock()
        result.scalar_one_or_none.return_value = score
        mock_db.execute.return_value = result

        resp = test_client.get(
            f"/api/media/opportunities/{score.id}/hooks?max_hooks=0"
        )
        assert resp.status_code == 422

    def test_platform_reels_sets_target_platform(self, test_client, mock_db):
        cluster = make_cluster("smart ring fitness tracker")
        score = make_score(cluster)

        result = MagicMock()
        result.scalar_one_or_none.return_value = score
        mock_db.execute.return_value = result

        resp = test_client.get(
            f"/api/media/opportunities/{score.id}/hooks?platform=reels"
        )
        assert resp.status_code == 200
        for hook in resp.json()["hooks"]:
            assert hook["target_platform"] == "reels"

    def test_hooks_all_have_valid_styles(self, test_client, mock_db):
        cluster = make_cluster("electric lint remover")
        score = make_score(cluster)

        result = MagicMock()
        result.scalar_one_or_none.return_value = score
        mock_db.execute.return_value = result

        valid_styles = {
            "curiosity", "problem_solution", "ritual", "identity",
            "warning", "transformation", "social_proof",
            "listicle", "question", "urgency",
        }
        resp = test_client.get(f"/api/media/opportunities/{score.id}/hooks")
        assert resp.status_code == 200
        for hook in resp.json()["hooks"]:
            assert hook["style"] in valid_styles
