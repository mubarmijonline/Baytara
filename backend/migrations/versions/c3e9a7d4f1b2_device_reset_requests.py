"""Device requests from the sign-in refusal: kind and the asking device.

Someone the two-device cap keeps out of every device cannot ask from inside the account,
because they cannot get in (client, 2026-12-19). Their request is a reset, not a swap.

Revision ID: c3e9a7d4f1b2
Revises: b8d3f1a6c2e9
Create Date: 2026-12-20
"""
from alembic import op
import sqlalchemy as sa

revision = 'c3e9a7d4f1b2'
down_revision = 'b8d3f1a6c2e9'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('device_swap_requests') as batch:
        batch.add_column(sa.Column('kind', sa.String(length=16), nullable=False, server_default='swap'))
        batch.add_column(sa.Column('device_label', sa.String(length=160), nullable=False, server_default=''))


def downgrade():
    with op.batch_alter_table('device_swap_requests') as batch:
        batch.drop_column('device_label')
        batch.drop_column('kind')
