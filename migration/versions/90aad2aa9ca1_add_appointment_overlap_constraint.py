"""add appointment overlap constraint

Revision ID: 90aad2aa9ca1
Revises: 2ed068c3293c
"""

from typing import Sequence, Union

from alembic import op


revision: str = '90aad2aa9ca1'
down_revision: Union[str, Sequence[str], None] = '2ed068c3293c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Enable the PostgreSQL extension required for the exclusion constraint.
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    # Prevent overlapping active appointments for the same doctor.
    op.execute("""
        ALTER TABLE appointments
        ADD CONSTRAINT ex_doctor_appointment_overlap
        EXCLUDE USING gist (
            doctor_id WITH =,
            tstzrange(starts_at, ends_at, '[)') WITH &&
        )
        WHERE (status IN ('booked', 'completed'))
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE appointments
        DROP CONSTRAINT ex_doctor_appointment_overlap
    """)