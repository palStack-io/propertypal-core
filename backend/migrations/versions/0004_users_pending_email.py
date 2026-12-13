"""Add users.pending_email and its confirmation token.

Revision ID: 0004_users_pending_email
Revises: 0003_users_is_admin
Create Date: 2026-12-12

A changed sign-in address is kept here until its confirmation link is opened,
so the old address keeps working until then. Its token has its own columns:
a link for the current address must not confirm the pending one.
"""
from alembic import op
import sqlalchemy as sa


revision = '0004_users_pending_email'
down_revision = '0003_users_is_admin'
branch_labels = None
depends_on = None


def upgrade():
    columns = {col['name'] for col in sa.inspect(op.get_bind()).get_columns('users')}
    new_columns = [
        sa.Column('pending_email', sa.String(length=255), nullable=True),
        sa.Column('pending_email_token', sa.String(length=255), nullable=True),
        sa.Column('pending_email_token_expiry', sa.DateTime(), nullable=True),
    ]
    missing = [col for col in new_columns if col.name not in columns]
    if missing:
        with op.batch_alter_table('users') as batch_op:
            for col in missing:
                batch_op.add_column(col)


def downgrade():
    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_column('pending_email_token_expiry')
        batch_op.drop_column('pending_email_token')
        batch_op.drop_column('pending_email')
