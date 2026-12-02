"""academy: video progress, assessments and certificates

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-02 12:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('academy_progress',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('username', sa.String(length=64), nullable=False),
    sa.Column('course_id', sa.String(length=48), nullable=False),
    sa.Column('verified_seconds', sa.Float(), nullable=False),
    sa.Column('position', sa.Float(), nullable=False),
    sa.Column('furthest', sa.Float(), nullable=False),
    sa.Column('video_done', sa.Boolean(), nullable=False),
    sa.Column('video_done_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_beat_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('username', 'course_id'))
    with op.batch_alter_table('academy_progress', schema=None) as batch_op:
        batch_op.create_index('ix_academy_progress_username', ['username'], unique=False)
    op.create_table('academy_attempts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('ref', sa.String(length=32), nullable=False),
    sa.Column('username', sa.String(length=64), nullable=False),
    sa.Column('display_name', sa.String(length=128), nullable=False),
    sa.Column('course_id', sa.String(length=48), nullable=False),
    sa.Column('kind', sa.String(length=8), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('plan', sa.JSON(), nullable=False),
    sa.Column('answers', sa.JSON(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('deadline', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('score', sa.Integer(), nullable=True),
    sa.Column('passed', sa.Boolean(), nullable=True),
    sa.Column('result', sa.JSON(), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('ref'))
    with op.batch_alter_table('academy_attempts', schema=None) as batch_op:
        batch_op.create_index('ix_academy_attempt_user', ['username', 'kind'], unique=False)
    op.create_table('academy_certificates',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=24), nullable=False),
    sa.Column('username', sa.String(length=64), nullable=False),
    sa.Column('display_name', sa.String(length=128), nullable=False),
    sa.Column('course_id', sa.String(length=48), nullable=False),
    sa.Column('course_title', sa.String(length=128), nullable=False),
    sa.Column('final_score', sa.Integer(), nullable=False),
    sa.Column('issued_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('code'),
    sa.UniqueConstraint('username', 'course_id'))
    with op.batch_alter_table('academy_certificates', schema=None) as batch_op:
        batch_op.create_index('ix_academy_certificates_username', ['username'], unique=False)


def downgrade() -> None:
    op.drop_table('academy_certificates')
    op.drop_table('academy_attempts')
    op.drop_table('academy_progress')
