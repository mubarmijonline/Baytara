"""English name, headline and bio for instructors.

The profile was Arabic only, so an English reader saw Arabic on every instructor page
(client, 2026-12-16). The Arabic columns stay the base; these are shown for lang=en when set.

Revision ID: b8d3f1a6c2e9
Revises: a4e7c2d9b1f3
Create Date: 2026-12-16
"""
from alembic import op
import sqlalchemy as sa

revision = 'b8d3f1a6c2e9'
down_revision = 'a4e7c2d9b1f3'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users') as batch:
        batch.add_column(sa.Column('name_en', sa.String(length=120), nullable=True))
        batch.add_column(sa.Column('headline_en', sa.String(length=200), nullable=True))
        batch.add_column(sa.Column('bio_en', sa.Text(), nullable=True))


def downgrade():
    with op.batch_alter_table('users') as batch:
        batch.drop_column('bio_en')
        batch.drop_column('headline_en')
        batch.drop_column('name_en')
