"""add appointment type

Revision ID: 7c2cc02edc74
Revises: 91f262cab9ec
Create Date: 2026-12-02 15:36:31.325314
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '7c2cc02edc74'
down_revision: Union[str, Sequence[str], None] = '91f262cab9ec'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'appointments',
        sa.Column(
            'appointment_type',
            sa.String(length=20),
            server_default='in_person',
            nullable=False
        )
    )

    op.create_check_constraint(
        'ck_appointments_type',
        'appointments',
        "appointment_type IN ('in_person', 'video')"
    )


def downgrade() -> None:
    op.drop_constraint(
        'ck_appointments_type',
        'appointments',
        type_='check'
    )

    op.drop_column(
        'appointments',
        'appointment_type'
    )