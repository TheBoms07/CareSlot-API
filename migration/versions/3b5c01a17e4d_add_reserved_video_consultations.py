"""add reserved video consultations

Revision ID: 3b5c01a17e4d
Revises: 7c2cc02edc74
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '3b5c01a17e4d'
down_revision: Union[str, Sequence[str], None] = '7c2cc02edc74'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add the reservation counter.
    op.add_column(
        'subscriptions',
        sa.Column(
            'video_consultations_reserved',
            sa.Integer(),
            server_default='0',
            nullable=False
        )
    )

    # Remove the old usage constraint.
    op.drop_constraint(
        'ck_subscriptions_consultations_used',
        'subscriptions',
        type_='check'
    )

    # Add the new combined usage and reservation constraint.
    op.create_check_constraint(
        'ck_subscriptions_consultations_balance',
        'subscriptions',
        'video_consultations_used >= 0 '
        'AND video_consultations_reserved >= 0 '
        'AND video_consultations_used + video_consultations_reserved '
        '<= video_consultations_included'
    )


def downgrade() -> None:
    op.drop_constraint(
        'ck_subscriptions_consultations_balance',
        'subscriptions',
        type_='check'
    )

    op.create_check_constraint(
        'ck_subscriptions_consultations_used',
        'subscriptions',
        'video_consultations_used >= 0 '
        'AND video_consultations_used <= video_consultations_included'
    )

    op.drop_column(
        'subscriptions',
        'video_consultations_reserved'
    )