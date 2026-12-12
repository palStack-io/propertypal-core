"""Add the contractors table.

Revision ID: 0002_contractors
Revises: 0001_baseline
Create Date: 2026-12-12

Contractors were added to the models in mid-2026, but installs created before
then never got the table because tables were only created on an empty
database. Created here if missing.
"""
from alembic import op
import sqlalchemy as sa


revision = '0002_contractors'
down_revision = '0001_baseline'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table('contractors'):
        op.create_table('contractors',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('company', sa.String(length=100), nullable=True),
            sa.Column('phone', sa.String(length=50), nullable=True),
            sa.Column('email', sa.String(length=255), nullable=True),
            sa.Column('trade', sa.String(length=100), nullable=True),
            sa.Column('rating', sa.Integer(), nullable=True),
            sa.Column('notes', sa.Text(), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.Column('updated_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id')
        )
    indexes = {ix['name'] for ix in sa.inspect(op.get_bind()).get_indexes('contractors')}
    if 'ix_contractors_user_id' not in indexes:
        op.create_index('ix_contractors_user_id', 'contractors', ['user_id'], unique=False)


def downgrade():
    op.drop_index('ix_contractors_user_id', table_name='contractors')
    op.drop_table('contractors')
