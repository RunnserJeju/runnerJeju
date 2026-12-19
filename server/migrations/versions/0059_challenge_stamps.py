"""challenge_runs.rules, challenge_stamps — 챌린지런 러닝 인증

0056·0057에서 만든 테이블에 RLS가 빠져 있어 같이 켠다(0053 참고). 특히
challenge_run_applications는 이름·연락처가 들어 있다.

Revision ID: 0059_challenge_stamps
Revises: 0058_challenge_apply_ends
Create Date: 2026-12-19 00:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0059_challenge_stamps"
down_revision: Union[str, Sequence[str], None] = "0058_challenge_apply_ends"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_RLS_TABLES = (
    "challenge_stamps",
    "app_settings",
    "community_banners",
    "challenge_runs",
    "challenge_run_applications",
)


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("challenge_runs", sa.Column("rules", postgresql.JSONB(), nullable=True))
    op.create_table(
        "challenge_stamps",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "challenge_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("challenge_runs.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(length=100), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column(
            "run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("activity_id", sa.String(length=100), nullable=True),
        sa.Column("url", sa.String(length=500), nullable=True),
        sa.Column("run_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("period_starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("distance_meters", sa.Float(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index(
        "ix_challenge_stamps_challenge_user", "challenge_stamps", ["challenge_run_id", "user_id"]
    )
    op.create_index(
        "uq_challenge_stamp_run",
        "challenge_stamps",
        ["challenge_run_id", "run_id"],
        unique=True,
        postgresql_where=sa.text("run_id IS NOT NULL"),
    )
    op.create_index(
        "uq_challenge_stamp_activity",
        "challenge_stamps",
        ["challenge_run_id", "source", "activity_id"],
        unique=True,
        postgresql_where=sa.text("activity_id IS NOT NULL"),
    )
    # 새 테이블은 RLS를 켠다(0053). Supabase 공개 키로 읽고 쓰지 못하게 — 서버는 소유자라 영향 없다.
    for table in _RLS_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    """Downgrade schema. RLS는 켠 채로 둔다 — 끄면 공개 키로 열린다."""
    op.drop_index("uq_challenge_stamp_activity", "challenge_stamps")
    op.drop_index("uq_challenge_stamp_run", "challenge_stamps")
    op.drop_index("ix_challenge_stamps_challenge_user", "challenge_stamps")
    op.drop_table("challenge_stamps")
    op.drop_column("challenge_runs", "rules")
