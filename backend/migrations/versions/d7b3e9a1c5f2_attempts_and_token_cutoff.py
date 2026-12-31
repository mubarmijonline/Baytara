"""Limits on guessing, and a way to end sessions that are already open.

attempts: one row per failed sign-in or document reading, kept a day (services/attempts.py).
users.tokens_valid_from: refresh tokens issued before it are refused. Set when the password
changes; until now somebody who had got in stayed in for up to thirty days.

Revision ID: d7b3e9a1c5f2
Revises: c2f6a8d1e4b7
Create Date: 2026-12-31
"""
from alembic import op
import sqlalchemy as sa

revision = 'd7b3e9a1c5f2'
down_revision = 'c2f6a8d1e4b7'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'attempts',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('key', sa.String(64), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_attempts_key_created_at', 'attempts', ['key', 'created_at'])
    op.create_index('ix_attempts_created_at', 'attempts', ['created_at'])
    with op.batch_alter_table('users') as batch:
        batch.add_column(sa.Column('tokens_valid_from', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    with op.batch_alter_table('users') as batch:
        batch.drop_column('tokens_valid_from')
    op.drop_index('ix_attempts_created_at', table_name='attempts')
    op.drop_index('ix_attempts_key_created_at', table_name='attempts')
    op.drop_table('attempts')
