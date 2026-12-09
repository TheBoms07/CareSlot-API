
"""align subscription usage counter server default

Revision ID: c8f4a1d2e6b9
Revises: b7d9e2a6f410
Create Date: 2026-12-09
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c8f4a1d2e6b9"

down_revision: Union[str, Sequence[str], None] = "b7d9e2a6f410"

branch_labels: Union[str, Sequence[str], None] = None

depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add the missing database default."""

    op.alter_column(
        "subscriptions",
        "video_consultations_used",
        existing_type=sa.Integer(),
        existing_nullable=False,
        server_default=sa.text("0"),
    )


def downgrade() -> None:
    """Remove the database default if this migration is rolled back."""

    op.alter_column(
        "subscriptions",
        "video_consultations_used",
        existing_type=sa.Integer(),
        existing_nullable=False,
        server_default=None,
    )
