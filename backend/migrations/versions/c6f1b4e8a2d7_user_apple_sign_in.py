"""Sign in with Apple: the stable subject id, and the token that undoes the link.

Revision ID: c6f1b4e8a2d7
Revises: b8d3f1a6c2e9
Create Date: 2026-12-17
"""
from alembic import op
import sqlalchemy as sa

revision = 'c6f1b4e8a2d7'
down_revision = 'b8d3f1a6c2e9'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users') as batch:
        batch.add_column(sa.Column('apple_sub', sa.String(length=64), nullable=True))
        batch.add_column(sa.Column('apple_refresh_token', sa.String(length=512), nullable=True))
        batch.create_index('ix_users_apple_sub', ['apple_sub'], unique=True)


def downgrade():
    with op.batch_alter_table('users') as batch:
        batch.drop_index('ix_users_apple_sub')
        batch.drop_column('apple_refresh_token')
        batch.drop_column('apple_sub')
