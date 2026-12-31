"""What a certificate's verification page says about the course and the learner.

courses.acquired_competencies_en / _ar: the clinical competencies, one per item.
users.name_ar: the Arabic spelling when `name` is in English letters (name_en is the other
way round and already exists). Both are printed on the certificate.

Revision ID: e8c1f5a7b2d4
Revises: d7b3e9a1c5f2
Create Date: 2026-12-31
"""
from alembic import op
import sqlalchemy as sa

revision = 'e8c1f5a7b2d4'
down_revision = 'd7b3e9a1c5f2'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('courses') as batch:
        batch.add_column(sa.Column('acquired_competencies_en', sa.JSON(), nullable=True))
        batch.add_column(sa.Column('acquired_competencies_ar', sa.JSON(), nullable=True))
    with op.batch_alter_table('users') as batch:
        batch.add_column(sa.Column('name_ar', sa.String(120), nullable=True))


def downgrade():
    with op.batch_alter_table('users') as batch:
        batch.drop_column('name_ar')
    with op.batch_alter_table('courses') as batch:
        batch.drop_column('acquired_competencies_ar')
        batch.drop_column('acquired_competencies_en')
