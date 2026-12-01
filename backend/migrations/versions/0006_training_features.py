"""randomised attempts, assignments and the KC gap log

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-01 16:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    present = {c['name'] for c in sa.inspect(op.get_bind()).get_columns('sim_sessions')}
    with op.batch_alter_table('sim_sessions', schema=None) as batch_op:
        if 'seed' not in present:
            batch_op.add_column(sa.Column('seed', sa.Integer(), nullable=False, server_default='0'))
        if 'kc_version' not in present:
            batch_op.add_column(sa.Column('kc_version', sa.String(length=16), nullable=False, server_default=''))
    op.create_table('sim_assignments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('username', sa.String(length=64), nullable=False),
    sa.Column('scenario_id', sa.String(length=48), nullable=False),
    sa.Column('mode', sa.String(length=12), nullable=False),
    sa.Column('due_date', sa.Date(), nullable=True),
    sa.Column('assigned_by', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'))
    with op.batch_alter_table('sim_assignments', schema=None) as batch_op:
        batch_op.create_index('ix_sim_assignments_username', ['username'], unique=False)
    op.create_table('kc_gaps',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('question', sa.Text(), nullable=False),
    sa.Column('normalized', sa.String(length=200), nullable=False),
    sa.Column('username', sa.String(length=64), nullable=False),
    sa.Column('conversation_id', sa.Integer(), nullable=True),
    sa.Column('handled', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'))
    with op.batch_alter_table('kc_gaps', schema=None) as batch_op:
        batch_op.create_index('ix_kc_gaps_normalized', ['normalized'], unique=False)


def downgrade() -> None:
    op.drop_table('kc_gaps')
    op.drop_table('sim_assignments')
    with op.batch_alter_table('sim_sessions', schema=None) as batch_op:
        batch_op.drop_column('kc_version')
        batch_op.drop_column('seed')
