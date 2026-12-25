"""Outside-Egypt price in dollars, and what a dollar purchase was worth when charged.

The client wants a different price for buyers outside Egypt, set in dollars (2026-12-25).
Kashier charges pounds, so a payment also keeps the dollar figure and the rate used.

Revision ID: d4f1a8b6c2e3
Revises: c3e9a7d4f1b2
Create Date: 2026-12-25
"""
from alembic import op
import sqlalchemy as sa

revision = 'd4f1a8b6c2e3'
down_revision = 'c3e9a7d4f1b2'
branch_labels = None
depends_on = None

ITEMS = ('courses', 'bundles', 'lessons')


def upgrade():
    for table in ITEMS:
        op.add_column(table, sa.Column('price_usd', sa.Numeric(10, 2), nullable=True))
    op.add_column('payments', sa.Column('usd_amount', sa.Numeric(10, 2), nullable=True))
    op.add_column('payments', sa.Column('usd_rate', sa.Numeric(10, 4), nullable=True))


def downgrade():
    op.drop_column('payments', 'usd_rate')
    op.drop_column('payments', 'usd_amount')
    for table in ITEMS:
        op.drop_column(table, 'price_usd')
