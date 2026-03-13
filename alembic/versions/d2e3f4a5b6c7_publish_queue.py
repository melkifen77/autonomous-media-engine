"""publish queue: add publish_queue table

Revision ID: d2e3f4a5b6c7
Revises: c1d2e3f4a5b6
Create Date: 2026-03-12 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d2e3f4a5b6c7"
down_revision: Union[str, None] = "c1d2e3f4a5b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "publish_queue",
        sa.Column("id", sa.UUID(), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("opportunity_id", sa.UUID(), nullable=True),
        sa.Column("platform", sa.String(length=50), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False, server_default="short_video"),
        sa.Column("hook_style", sa.String(length=100), nullable=True),
        sa.Column("hook_text", sa.Text(), nullable=True),
        sa.Column("narrative_archetype", sa.String(length=100), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="pending"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["opportunity_id"],
            ["opportunity_scores.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_publish_queue_opportunity_id", "publish_queue", ["opportunity_id"])
    op.create_index("ix_publish_queue_status", "publish_queue", ["status"])
    op.create_index("ix_publish_queue_created_at", "publish_queue", ["created_at"])
    op.create_index("ix_publish_queue_platform_status", "publish_queue", ["platform", "status"])


def downgrade() -> None:
    op.drop_index("ix_publish_queue_platform_status", table_name="publish_queue")
    op.drop_index("ix_publish_queue_created_at", table_name="publish_queue")
    op.drop_index("ix_publish_queue_status", table_name="publish_queue")
    op.drop_index("ix_publish_queue_opportunity_id", table_name="publish_queue")
    op.drop_table("publish_queue")
