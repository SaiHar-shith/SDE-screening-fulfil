from alembic import op
import sqlalchemy as sa

revision = '0001_init'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        'products',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('sku', sa.String(128), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text, nullable=True),
        sa.Column('price', sa.Numeric(12,2), nullable=False),
        sa.Column('active', sa.Boolean, nullable=False, server_default=sa.sql.expression.true()),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.TIMESTAMP(), server_default=sa.func.now(), nullable=False),
    )
    # case-insensitive unique index on lower(sku)
    op.create_index('uniq_products_sku_ci', 'products', [sa.text('lower(sku)')], unique=True)

    op.create_table(
        'import_jobs',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('filename', sa.String(255), nullable=False),
        sa.Column('status', sa.Enum('queued','parsing','validating','importing','complete','failed', name='jobstatus'), nullable=False, server_default='queued'),
        sa.Column('total_rows', sa.Integer, nullable=True),
        sa.Column('processed_rows', sa.Integer, nullable=True),
        sa.Column('phase', sa.String(64), nullable=True),
        sa.Column('error', sa.Text, nullable=True),
        sa.Column('started_at', sa.TIMESTAMP(), server_default=sa.func.now(), nullable=False),
        sa.Column('finished_at', sa.TIMESTAMP(), nullable=True),
    )

    op.create_table(
        'webhooks',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('url', sa.String(500), nullable=False),
        sa.Column('event_type', sa.String(100), nullable=False),
        sa.Column('secret', sa.String(128), nullable=True),
        sa.Column('enabled', sa.Boolean, nullable=False, server_default=sa.sql.expression.true()),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.TIMESTAMP(), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        'webhook_attempts',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('webhook_id', sa.Integer, sa.ForeignKey('webhooks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('event_type', sa.String(100), nullable=False),
        sa.Column('payload', sa.Text, nullable=False),
        sa.Column('response_code', sa.Integer, nullable=True),
        sa.Column('response_ms', sa.Integer, nullable=True),
        sa.Column('status', sa.String(32), nullable=False, server_default='pending'),
        sa.Column('attempt_no', sa.Integer, nullable=False, server_default='1'),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.func.now(), nullable=False),
    )

def downgrade():
    op.drop_table('webhook_attempts')
    op.drop_table('webhooks')
    op.drop_table('import_jobs')
    op.drop_index('uniq_products_sku_ci', table_name='products')
    op.drop_table('products')
