"""community_banners, challenge_runs, challenge_run_applications

커뮤니티 상단 배너를 기능과 떼어 독립 테이블로 두고, 챌린지런과 그 참가 신청을 추가한다.

Revision ID: 0057_challenge_runs
Revises: 0056_app_settings
Create Date: 2026-12-10 00:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0057_challenge_runs"
down_revision: Union[str, Sequence[str], None] = "0056_app_settings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "community_banners",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("image_url", sa.String(length=500), nullable=True),
        sa.Column("link_url", sa.String(length=500), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("visibility", sa.String(length=20), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )

    op.create_table(
        "challenge_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("purchase_url", sa.String(length=500), nullable=True),
        sa.Column("apply_starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("visibility", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )

    op.create_table(
        "challenge_run_applications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "challenge_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("challenge_runs.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(length=100), nullable=False),
        sa.Column("answers", postgresql.JSONB(), nullable=False),
        sa.Column("agreements", postgresql.JSONB(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "challenge_run_id", "user_id", name="uq_challenge_run_application_user"
        ),
    )
    op.create_index(
        "ix_challenge_run_applications_challenge_run_id",
        "challenge_run_applications",
        ["challenge_run_id"],
    )
    op.create_index(
        "ix_challenge_run_applications_user_id", "challenge_run_applications", ["user_id"]
    )
    op.create_index(
        "ix_challenge_run_applications_expires_at", "challenge_run_applications", ["expires_at"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_challenge_run_applications_expires_at", "challenge_run_applications")
    op.drop_index("ix_challenge_run_applications_user_id", "challenge_run_applications")
    op.drop_index("ix_challenge_run_applications_challenge_run_id", "challenge_run_applications")
    op.drop_table("challenge_run_applications")
    op.drop_table("challenge_runs")
    op.drop_table("community_banners")
