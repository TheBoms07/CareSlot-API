
"""add slot duration to availability rules

Revision ID: b7d9e2a6f410
Revises: e1ad250eca03
Create Date: 2026-12-09
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7d9e2a6f410"

down_revision: Union[str, Sequence[str], None] = "e1ad250eca03"

branch_labels: Union[str, Sequence[str], None] = None

depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    # 1. Add the new column as nullable temporarily.
    op.add_column(
        "availability_rules",
        sa.Column(
            "slot_minutes",
            sa.Integer(),
            nullable=True,
        ),
    )

    # 2. Copy each doctor's existing slot duration
    # into their existing availability records.
    op.execute(
        """
        UPDATE availability_rules
        SET slot_minutes = COALESCE(
            (
                SELECT doctors.slot_minutes
                FROM doctors
                WHERE doctors.id = availability_rules.doctor_id
            ),
            30
        )
        """
    )

    # 3. Make the column mandatory and give it a default.
    op.alter_column(
        "availability_rules",
        "slot_minutes",
        existing_type=sa.Integer(),
        nullable=False,
        server_default=sa.text("30"),
    )

    # 4. Allow only supported appointment durations.
    op.create_check_constraint(
        "ck_availability_slot_minutes",
        "availability_rules",
        "slot_minutes IN (15, 30, 60)",
    )


def downgrade() -> None:

    # Remove the constraint first.
    op.drop_constraint(
        "ck_availability_slot_minutes",
        "availability_rules",
        type_="check",
    )

    # Remove the new column.
    op.drop_column(
        "availability_rules",
        "slot_minutes",
    )
