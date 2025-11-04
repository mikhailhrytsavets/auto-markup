"""Add TaskRecord, JobRecord, and BillingRecord models

Revision ID: c3ad9738ffab
Revises: a2319e5be78b
Create Date: 2025-11-04 18:25:06.491621

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3ad9738ffab'
down_revision: Union[str, Sequence[str], None] = 'a2319e5be78b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
