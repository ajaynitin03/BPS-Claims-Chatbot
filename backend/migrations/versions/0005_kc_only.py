"""remove the old SOP, claims and underwriting-application tables

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-01 14:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None

OLD_TABLES = ['risk_flags', 'worksheets', 'human_reviews', 'underwriting_decisions', 'workflow_transitions',
              'scenario_executions', 'workflow_runs', 'document_extractions', 'documents', 'rule_config_versions',
              'evidence_requests', 'approval_requests', 'claims', 'applications', 'applicants', 'jobs']
OLD_COLUMNS = {'users': ['authority_level'], 'conversations': ['case_ref', 'worksheet_id'],
               'chat_messages': ['action']}


def upgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    for table in OLD_TABLES:
        if table in existing:
            op.drop_table(table)
    for table, columns in OLD_COLUMNS.items():
        present = {c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}
        with op.batch_alter_table(table, schema=None) as batch_op:
            for column in columns:
                if column in present:
                    batch_op.drop_column(column)


def downgrade() -> None:
    raise NotImplementedError("The old SOP and claims tables were removed for good; restore from a backup.")
