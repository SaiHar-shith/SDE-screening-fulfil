"""add webhooks and webhook_attempts tables

Revision ID: 20251113_add_webhooks
Revises: 
Create Date: 2025-11-13 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "20251113_add_webhooks"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        'webhooks',
        sa.Column('id', sa.Integer(), primary_key=True, nullable=False),
        sa.Column('url', sa.Text(), nullable=False),
        sa.Column('secret', sa.Text(), nullable=True),
        sa.Column('events', sa.JSON(), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('last_status', sa.Integer(), nullable=True),
        sa.Column('failure_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )

    op.create_table(
        'webhook_attempts',
        sa.Column('id', sa.Integer(), primary_key=True, nullable=False),
        sa.Column('webhook_id', sa.Integer(), sa.ForeignKey('webhooks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('event', sa.String(length=100), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=True),
        sa.Column('status_code', sa.Integer(), nullable=True),
        sa.Column('response_text', sa.Text(), nullable=True),
        sa.Column('response_headers', sa.JSON(), nullable=True),
        sa.Column('attempt_number', sa.Integer(), nullable=False),
        sa.Column('success', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('attempted_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
    op.create_index(op.f('ix_webhook_attempts_webhook_id'), 'webhook_attempts', ['webhook_id'], unique=False)

def downgrade():
    op.drop_index(op.f('ix_webhook_attempts_webhook_id'), table_name='webhook_attempts')
    op.drop_table('webhook_attempts')
    op.drop_table('webhooks')
