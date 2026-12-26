"""challenge_runs.form — 챌린지마다 신청 폼 항목 고르기

Revision ID: 0061_challenge_form
Revises: 0060_challenge_goals
Create Date: 2026-12-26 00:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0061_challenge_form"
down_revision: Union[str, Sequence[str], None] = "0060_challenge_goals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema. 비어 있으면 기본 항목(이름·연락처·성별·나이·지역)이라 기존 챌린지는 그대로다."""
    op.add_column("challenge_runs", sa.Column("form", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("challenge_runs", "form")
