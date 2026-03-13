"""content performance feedback: add content_performance table

Revision ID: c1d2e3f4a5b6
Revises: b4f1c2d3e5a6
Create Date: 2026-03-11 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c1d2e3f4a5b6"
down_revision: Union[str, None] = "b4f1c2d3e5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "content_performance",
        sa.Column("id", sa.UUID(), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("cluster_id", sa.UUID(), nullable=False),
        sa.Column("platform", sa.String(length=50), nullable=False),
        sa.Column("hook_style", sa.String(length=100), nullable=True),
        sa.Column("narrative_archetype", sa.String(length=100), nullable=True),
        sa.Column("views", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("likes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("comments", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("shares", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("watch_time_seconds", sa.Float(), nullable=True),
        sa.Column("conversion_estimate", sa.Float(), nullable=True),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["product_clusters.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_content_performance_cluster_id",
        "content_performance",
        ["cluster_id"],
        unique=False,
    )
    op.create_index(
        "ix_content_performance_recorded_at",
        "content_performance",
        ["recorded_at"],
        unique=False,
    )
    op.create_index(
        "ix_content_performance_cluster_recorded",
        "content_performance",
        ["cluster_id", "recorded_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_content_performance_cluster_recorded", table_name="content_performance")
    op.drop_index("ix_content_performance_recorded_at", table_name="content_performance")
    op.drop_index("ix_content_performance_cluster_id", table_name="content_performance")
    op.drop_table("content_performance")
