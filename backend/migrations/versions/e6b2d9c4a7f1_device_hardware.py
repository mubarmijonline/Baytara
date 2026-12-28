"""What a computer is, beyond its screen: hardware id and reported signature.

A computer was recognised by its screen size, so one laptop on its own screen and on an
external monitor counted as two devices (milestone 52). Both columns are optional: rows get
them the next time their browser signs in or refreshes its session.

Revision ID: e6b2d9c4a7f1
Revises: d4f1a8b6c2e3
Create Date: 2026-12-28
"""
from alembic import op
import sqlalchemy as sa

revision = 'e6b2d9c4a7f1'
down_revision = 'd4f1a8b6c2e3'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('user_devices') as batch:
        batch.add_column(sa.Column('device_hardware', sa.String(length=32), nullable=True))
        batch.add_column(sa.Column('device_signature', sa.String(length=64), nullable=True))


def downgrade():
    with op.batch_alter_table('user_devices') as batch:
        batch.drop_column('device_signature')
        batch.drop_column('device_hardware')
