"""momentum scoring engine: add early_viral/saturated enum values and score_breakdown column

Revision ID: b4f1c2d3e5a6
Revises: 289c07ebe752
Create Date: 2026-03-11 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b4f1c2d3e5a6"
down_revision: Union[str, None] = "289c07ebe752"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add new enum values to the marketstage PostgreSQL enum.
    # ALTER TYPE ... ADD VALUE cannot run inside a transaction in PostgreSQL,
    # so we execute outside any active transaction using COMMIT first.
    op.execute("COMMIT")
    op.execute("ALTER TYPE marketstage ADD VALUE IF NOT EXISTS 'early_viral'")
    op.execute("ALTER TYPE marketstage ADD VALUE IF NOT EXISTS 'saturated'")

    # Add score_breakdown JSONB column (nullable, so existing rows keep NULL)
    op.add_column(
        "opportunity_scores",
        sa.Column(
            "score_breakdown",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("opportunity_scores", "score_breakdown")

    # PostgreSQL does not support removing enum values.
    # To fully revert, recreate the enum without the new values.
    # This is a destructive operation: rows using early_viral/saturated
    # must be updated first.
    op.execute(
        """
        UPDATE opportunity_scores
        SET market_stage = 'emerging'
        WHERE market_stage IN ('early_viral', 'saturated')
        """
    )
    op.execute(
        """
        ALTER TABLE opportunity_scores
            ALTER COLUMN market_stage TYPE varchar(50)
        """
    )
    op.execute("DROP TYPE marketstage")
    op.execute(
        """
        CREATE TYPE marketstage AS ENUM (
            'emerging', 'growing', 'peaking', 'declining'
        )
        """
    )
    op.execute(
        """
        ALTER TABLE opportunity_scores
            ALTER COLUMN market_stage TYPE marketstage
            USING market_stage::marketstage
        """
    )
