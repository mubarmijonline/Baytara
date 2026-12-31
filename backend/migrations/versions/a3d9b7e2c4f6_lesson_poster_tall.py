"""lessons.poster_tall: the still of an upright video at its own shape.

`poster` is always 16:9, so a reel sits in it between two navy bars. The home page's reel
strip shows tall cards and needs the picture without them.

Revision ID: a3d9b7e2c4f6
Revises: f1a6c3d8b5e2
Create Date: 2026-12-31
"""
from alembic import op
import sqlalchemy as sa

revision = 'a3d9b7e2c4f6'
down_revision = 'f1a6c3d8b5e2'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('lessons') as batch:
        batch.add_column(sa.Column('poster_tall', sa.String(1000), nullable=True))


def downgrade():
    with op.batch_alter_table('lessons') as batch:
        batch.drop_column('poster_tall')
