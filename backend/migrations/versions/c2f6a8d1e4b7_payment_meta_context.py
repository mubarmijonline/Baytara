"""The buyer's browser, kept from checkout until the payment is confirmed.

Meta's Conversions API wants the browser that made a purchase, and the gateway's notice does
not carry it (milestone 54). NULL when the buyer is not tracked; emptied once sent.

Revision ID: c2f6a8d1e4b7
Revises: a9c4e7f2b1d6
Create Date: 2026-12-29
"""
from alembic import op
import sqlalchemy as sa

revision = 'c2f6a8d1e4b7'
down_revision = 'a9c4e7f2b1d6'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('payments') as batch:
        batch.add_column(sa.Column('meta_context', sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table('payments') as batch:
        batch.drop_column('meta_context')
