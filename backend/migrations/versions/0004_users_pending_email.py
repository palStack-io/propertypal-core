"""Add users.pending_email.

Revision ID: 0004_users_pending_email
Revises: 0003_users_is_admin
Create Date: 2026-12-12

A changed sign-in address is kept here until its confirmation link is opened,
so the old address keeps working until then.
"""
from alembic import op
import sqlalchemy as sa


revision = '0004_users_pending_email'
down_revision = '0003_users_is_admin'
branch_labels = None
depends_on = None


def upgrade():
    columns = {col['name'] for col in sa.inspect(op.get_bind()).get_columns('users')}
    if 'pending_email' not in columns:
        with op.batch_alter_table('users') as batch_op:
            batch_op.add_column(sa.Column('pending_email', sa.String(length=255), nullable=True))


def downgrade():
    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_column('pending_email')
