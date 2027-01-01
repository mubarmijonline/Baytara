"""video_traffic_days: bytes sent for self-hosted videos, by day, video and viewer.

Revision ID: b7d4e1a9c3f5
Revises: a3d9b7e2c4f6
Create Date: 2027-01-01
"""
from alembic import op
import sqlalchemy as sa

revision = 'b7d4e1a9c3f5'
down_revision = 'a3d9b7e2c4f6'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'video_traffic_days',
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('lesson_id', sa.Integer(), autoincrement=False, nullable=False),
        sa.Column('user_id', sa.Integer(), autoincrement=False, nullable=False),
        sa.Column('bytes', sa.BigInteger(), nullable=False),
        sa.Column('estimated', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.PrimaryKeyConstraint('day', 'lesson_id', 'user_id'),
    )


def downgrade():
    op.drop_table('video_traffic_days')
