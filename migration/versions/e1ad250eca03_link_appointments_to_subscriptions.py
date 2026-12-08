"""link appointments to subscriptions

Revision ID: e1ad250eca03
Revises: 3b5c01a17e4d
Create Date: 2026-12-02 16:02:39.505778

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e1ad250eca03'
down_revision: Union[str, Sequence[str], None] = '3b5c01a17e4d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'appointments',
        sa.Column('subscription_id', sa.Integer(), nullable=True)
    )

    op.create_foreign_key(
        'fk_appointments_subscription_id_subscriptions',
        'appointments',
        'subscriptions',
        ['subscription_id'],
        ['id']
    )


def downgrade() -> None:
    op.drop_constraint(
        'fk_appointments_subscription_id_subscriptions',
        'appointments',
        type_='foreignkey'
    )

    op.drop_column('appointments', 'subscription_id')