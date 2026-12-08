"""add scheduled subscription status

Revision ID: 91f262cab9ec
Revises: ea8bb186a8bd
Create Date: 2026-12-02 14:14:02.901620
"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "91f262cab9ec"
down_revision: Union[str, Sequence[str], None] = "ea8bb186a8bd"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_subscriptions_status",
        "subscriptions",
        type_="check"
    )

    op.create_check_constraint(
        "ck_subscriptions_status",
        "subscriptions",
        "status IN ('pending', 'scheduled', 'active', 'expired', 'cancelled')"
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_subscriptions_status",
        "subscriptions",
        type_="check"
    )

    op.create_check_constraint(
        "ck_subscriptions_status",
        "subscriptions",
        "status IN ('pending', 'active', 'expired', 'cancelled')"
    )
