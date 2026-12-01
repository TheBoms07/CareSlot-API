"""add email verification fields

Revision ID: 187aaedfc2d9
Revises: 90aad2aa9ca1
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '187aaedfc2d9'
down_revision: Union[str, Sequence[str], None] = '90aad2aa9ca1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Existing users will be marked as verified.
    op.add_column(
        'users',
        sa.Column(
            'is_email_verified',
            sa.Boolean(),
            server_default=sa.text('true'),
            nullable=False
        )
    )

    # New users will default to unverified.
    op.alter_column(
        'users',
        'is_email_verified',
        server_default=sa.text('false')
    )

    op.add_column(
        'users',
        sa.Column(
            'email_verification_token_hash',
            sa.String(length=64),
            nullable=True
        )
    )

    op.add_column(
        'users',
        sa.Column(
            'email_verification_expires_at',
            sa.DateTime(timezone=True),
            nullable=True
        )
    )


def downgrade() -> None:
    op.drop_column(
        'users',
        'email_verification_expires_at'
    )

    op.drop_column(
        'users',
        'email_verification_token_hash'
    )

    op.drop_column(
        'users',
        'is_email_verified'
    )