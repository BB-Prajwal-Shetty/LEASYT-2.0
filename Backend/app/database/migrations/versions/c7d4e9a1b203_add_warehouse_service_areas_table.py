"""Add warehouse_service_areas table for PIN code mapping.

Revision ID: c7d4e9a1b203
Revises: b4e8c2d19a07
Create Date: 2026-12-27 19:07:21

"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "c7d4e9a1b203"
down_revision: str | Sequence[str] | None = "b4e8c2d19a07"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create warehouse_service_areas table, constraints, and indexes."""
    op.create_table(
        "warehouse_service_areas",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("warehouse_id", sa.String(length=36), nullable=False),
        sa.Column("postal_code", sa.String(length=6), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_warehouse_service_areas"),
        sa.ForeignKeyConstraint(
            ["warehouse_id"],
            ["warehouses.id"],
            ondelete="RESTRICT",
            name="fk_warehouse_service_areas_warehouse_id",
        ),
        sa.UniqueConstraint(
            "postal_code",
            name="uq_warehouse_service_areas_postal_code",
        ),
        sa.CheckConstraint(
            "length(postal_code) = 6 "
            "AND substr(postal_code, 1, 1) BETWEEN '0' AND '9' "
            "AND substr(postal_code, 2, 1) BETWEEN '0' AND '9' "
            "AND substr(postal_code, 3, 1) BETWEEN '0' AND '9' "
            "AND substr(postal_code, 4, 1) BETWEEN '0' AND '9' "
            "AND substr(postal_code, 5, 1) BETWEEN '0' AND '9' "
            "AND substr(postal_code, 6, 1) BETWEEN '0' AND '9'",
            name="ck_warehouse_service_areas_postal_code_six_digits",
        ),
    )
    op.create_index(
        "ix_warehouse_service_areas_warehouse_id",
        "warehouse_service_areas",
        ["warehouse_id"],
        unique=False,
    )
    op.create_index(
        "ix_warehouse_service_areas_is_active",
        "warehouse_service_areas",
        ["is_active"],
        unique=False,
    )


def downgrade() -> None:
    """Drop warehouse_service_areas indexes and table."""
    op.drop_index(
        "ix_warehouse_service_areas_is_active",
        table_name="warehouse_service_areas",
    )
    op.drop_index(
        "ix_warehouse_service_areas_warehouse_id",
        table_name="warehouse_service_areas",
    )
    op.drop_table("warehouse_service_areas")