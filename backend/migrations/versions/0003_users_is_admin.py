"""Add users.is_admin where it is missing.

Revision ID: 0003_users_is_admin
Revises: 0002_contractors
Create Date: 2026-12-12

Installs created before February 2026 have a users table without is_admin.
Every Core account is the owner, so existing rows get true.
"""
from alembic import op
import sqlalchemy as sa


revision = '0003_users_is_admin'
down_revision = '0002_contractors'
branch_labels = None
depends_on = None


def upgrade():
    columns = {col['name'] for col in sa.inspect(op.get_bind()).get_columns('users')}
    if 'is_admin' not in columns:
        with op.batch_alter_table('users') as batch_op:
            batch_op.add_column(sa.Column('is_admin', sa.Boolean(), nullable=True,
                                          server_default=sa.true()))


def downgrade():
    # The column belongs to the baseline schema; leave it in place.
    pass
