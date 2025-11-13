"""add sku_lower generated column and staging_products

Revision ID: 20251113_add_sku_lower_and_staging
Revises: 
Create Date: 2025-11-13 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20251113_add_sku_lower_and_staging"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    # Add generated column sku_lower (Postgres GENERATED ALWAYS AS (lower(sku)) STORED)
    # Use op.execute for DDL that Alembic does not directly model.
    op.execute(
        """
        ALTER TABLE products
          ADD COLUMN IF NOT EXISTS sku_lower text GENERATED ALWAYS AS (lower(sku)) STORED;
        """
    )

    # Add unique constraint on sku_lower (for ON CONFLICT target)
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (
            SELECT 1 FROM pg_constraint WHERE conname = 'products_sku_lower_key'
          ) THEN
            ALTER TABLE products
              ADD CONSTRAINT products_sku_lower_key UNIQUE (sku_lower);
          END IF;
        END
        $$;
        """
    )

    # Create staging table for COPY imports
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS staging_products (
          id bigserial PRIMARY KEY,
          sku text,
          name text,
          description text,
          price numeric,
          created_at timestamptz DEFAULT now()
        );
        """
    )

    # Create expression index on lower(sku) in staging for possible performance (optional)
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_staging_sku_lower ON staging_products ((lower(sku)));
        """
    )


def downgrade():
    # Drop staging index and table
    op.execute("DROP INDEX IF EXISTS idx_staging_sku_lower;")
    op.execute("DROP TABLE IF EXISTS staging_products;")

    # Drop unique constraint and generated column
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (
            SELECT 1 FROM pg_constraint WHERE conname = 'products_sku_lower_key'
          ) THEN
            ALTER TABLE products DROP CONSTRAINT products_sku_lower_key;
          END IF;
        END
        $$;
        """
    )
    op.execute("ALTER TABLE products DROP COLUMN IF EXISTS sku_lower;")
