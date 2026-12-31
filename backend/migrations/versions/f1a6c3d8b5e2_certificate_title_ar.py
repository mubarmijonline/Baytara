"""courses.certificate_title_ar: the Arabic course name printed on certificates.

Some courses are titled in English on the site on purpose, so their Arabic name has nowhere
else to live. Empty means the course's own title is used when it is in Arabic.

Revision ID: f1a6c3d8b5e2
Revises: e8c1f5a7b2d4
Create Date: 2026-12-31
"""
from alembic import op
import sqlalchemy as sa

revision = 'f1a6c3d8b5e2'
down_revision = 'e8c1f5a7b2d4'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('courses') as batch:
        batch.add_column(sa.Column('certificate_title_ar', sa.String(200), nullable=True))


def downgrade():
    with op.batch_alter_table('courses') as batch:
        batch.drop_column('certificate_title_ar')
