"""add warehouse data table

Revision ID: 469b9fc69726
Revises: c78140f21820
Create Date: 2026-08-19 14:38:04.573250
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# Revision identifiers, used by Alembic.
revision: str = "469b9fc69726"
down_revision: Union[str, Sequence[str], None] = "c78140f21820"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create warehouse_data table."""

    op.create_table(
        "warehouse_data",

        sa.Column(
            "id",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "source_id",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "record_name",
            sa.String(length=100),
            nullable=False
        ),

        sa.Column(
            "value",
            sa.String(length=255),
            nullable=True
        ),

        sa.Column(
            "status",
            sa.String(length=30),
            nullable=True,
            server_default="valid"
        ),

        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=True,
            server_default=sa.func.now()
        ),

        sa.PrimaryKeyConstraint("id")
    )

    op.create_index(
        "ix_warehouse_data_id",
        "warehouse_data",
        ["id"],
        unique=False
    )


def downgrade() -> None:
    """Remove warehouse_data table."""

    op.drop_index(
        "ix_warehouse_data_id",
        table_name="warehouse_data"
    )

    op.drop_table("warehouse_data")