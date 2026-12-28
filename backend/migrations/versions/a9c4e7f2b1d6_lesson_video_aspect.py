"""The shape of a lesson's video, so a phone can open an upright one upright.

Width over height, read from the provider the first time the lesson is played (milestone
53). NULL means not known yet, and the player then assumes 16:9 as it always did.

Revision ID: a9c4e7f2b1d6
Revises: e6b2d9c4a7f1
Create Date: 2026-12-28
"""
from alembic import op
import sqlalchemy as sa

revision = 'a9c4e7f2b1d6'
down_revision = 'e6b2d9c4a7f1'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('lessons') as batch:
        batch.add_column(sa.Column('video_aspect', sa.Float(), nullable=True))


def downgrade():
    with op.batch_alter_table('lessons') as batch:
        batch.drop_column('video_aspect')
