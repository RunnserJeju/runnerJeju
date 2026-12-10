"""challenge_runs.apply_ends_at — 신청 마감(비면 챌린지 종료까지 받는다)

Revision ID: 0058_challenge_apply_ends
Revises: 0057_challenge_runs
Create Date: 2026-12-11 00:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0058_challenge_apply_ends"
down_revision: Union[str, Sequence[str], None] = "0057_challenge_runs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "challenge_runs", sa.Column("apply_ends_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("challenge_runs", "apply_ends_at")
