"""question log for supervisor Insights

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-04 11:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('question_log',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('username', sa.String(length=64), nullable=False),
    sa.Column('role', sa.String(length=32), nullable=False),
    sa.Column('question', sa.String(length=1000), nullable=False),
    sa.Column('normalized', sa.String(length=200), nullable=False),
    sa.Column('outcome', sa.String(length=16), nullable=False),
    sa.Column('kc_id', sa.String(length=48), nullable=True),
    sa.Column('step', sa.Integer(), nullable=True),
    sa.Column('refs', sa.JSON(), nullable=False),
    sa.Column('flags', sa.JSON(), nullable=False),
    sa.Column('message_id', sa.Integer(), nullable=True),
    sa.Column('feedback', sa.String(length=8), nullable=True),
    sa.Column('reason', sa.String(length=16), nullable=True),
    sa.PrimaryKeyConstraint('id'))
    with op.batch_alter_table('question_log', schema=None) as b:
        for col in ('created_at', 'username', 'normalized', 'outcome', 'kc_id', 'message_id'):
            b.create_index(f'ix_question_log_{col}', [col], unique=False)


def downgrade() -> None:
    op.drop_table('question_log')
