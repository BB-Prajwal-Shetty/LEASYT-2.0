"""Add inventory_reservations table for date-scoped stock reservations.

Revision ID: d3a9f1c82b45
Revises: c7d4e9a1b203
Create Date: 2026-12-27 23:33:23

"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "d3a9f1c82b45"
down_revision: str | Sequence[str] | None = "c7d4e9a1b203"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create inventory_reservations table, constraints, and indexes."""
    op.create_table(
        "inventory_reservations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("inventory_id", sa.String(length=36), nullable=False),
        sa.Column("order_item_id", sa.String(length=36), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("rental_start_date", sa.Date(), nullable=False),
        sa.Column("rental_end_date", sa.Date(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "active",
                "released",
                name="reservation_status",
                native_enum=False,
            ),
            server_default=sa.text("'active'"),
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
        sa.PrimaryKeyConstraint("id", name="pk_inventory_reservations"),
        sa.ForeignKeyConstraint(
            ["inventory_id"],
            ["inventory.id"],
            ondelete="RESTRICT",
            name="fk_inventory_reservations_inventory_id",
        ),
        sa.ForeignKeyConstraint(
            ["order_item_id"],
            ["order_items.id"],
            ondelete="RESTRICT",
            name="fk_inventory_reservations_order_item_id",
        ),
        sa.UniqueConstraint(
            "order_item_id",
            name="uq_inventory_reservations_order_item_id",
        ),
        sa.CheckConstraint(
            "quantity >= 1",
            name="ck_inventory_reservations_quantity_positive",
        ),
        sa.CheckConstraint(
            "rental_end_date >= rental_start_date",
            name="ck_inventory_reservations_date_order",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'released')",
            name="ck_inventory_reservations_status_valid",
        ),
    )
    op.create_index(
        "ix_inventory_reservations_inventory_id",
        "inventory_reservations",
        ["inventory_id"],
        unique=False,
    )
    op.create_index(
        "ix_inventory_reservations_status",
        "inventory_reservations",
        ["status"],
        unique=False,
    )
    op.create_index(
        "ix_inventory_reservations_inv_status_dates",
        "inventory_reservations",
        ["inventory_id", "status", "rental_start_date", "rental_end_date"],
        unique=False,
    )


def downgrade() -> None:
    """Drop inventory_reservations indexes and table."""
    op.drop_index(
        "ix_inventory_reservations_inv_status_dates",
        table_name="inventory_reservations",
    )
    op.drop_index(
        "ix_inventory_reservations_status",
        table_name="inventory_reservations",
    )
    op.drop_index(
        "ix_inventory_reservations_inventory_id",
        table_name="inventory_reservations",
    )
    op.drop_table("inventory_reservations")