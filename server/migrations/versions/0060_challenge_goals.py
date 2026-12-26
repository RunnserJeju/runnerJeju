"""challenge_stamps.course_id, challenge_goal_achievements — 코스형 챌린지와 달성 목표

Revision ID: 0060_challenge_goals
Revises: 0059_challenge_stamps
Create Date: 2026-12-26 00:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0060_challenge_goals"
down_revision: Union[str, Sequence[str], None] = "0059_challenge_stamps"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "challenge_stamps",
        sa.Column(
            "course_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("courses.id"),
            nullable=True,
        ),
    )
    op.create_index(
        "uq_challenge_stamp_course",
        "challenge_stamps",
        ["challenge_run_id", "user_id", "course_id"],
        unique=True,
        postgresql_where=sa.text("course_id IS NOT NULL"),
    )
    op.create_table(
        "challenge_goal_achievements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "challenge_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("challenge_runs.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(length=100), nullable=False),
        sa.Column("goal_index", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=50), nullable=False),
        sa.Column("period_starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reward_type", sa.String(length=20), nullable=False),
        sa.Column(
            "user_coupon_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_coupons.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "achieved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "challenge_run_id",
            "user_id",
            "goal_index",
            "period_starts_at",
            name="uq_challenge_goal_achievement",
        ),
    )
    op.create_index(
        "ix_challenge_goal_achievements_challenge_run_id",
        "challenge_goal_achievements",
        ["challenge_run_id"],
    )
    # 새 테이블은 RLS를 켠다(0053).
    op.execute("ALTER TABLE challenge_goal_achievements ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "ix_challenge_goal_achievements_challenge_run_id", "challenge_goal_achievements"
    )
    op.drop_table("challenge_goal_achievements")
    op.drop_index("uq_challenge_stamp_course", "challenge_stamps")
    op.drop_column("challenge_stamps", "course_id")
