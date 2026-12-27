"""Allow multiple converted carts per customer via active_user_id.

Revision ID: b4e8c2d19a07
Revises: ac897ed9623d
Create Date: 2026-12-27 17:56:54

"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "b4e8c2d19a07"
down_revision: str | Sequence[str] | None = "ac897ed9623d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add active_user_id virtual column and replace unconditional user_id uniqueness."""
    op.add_column(
        "carts",
        sa.Column(
            "active_user_id",
            sa.String(length=36),
            sa.Computed(
                "CASE WHEN status = 'active' THEN user_id ELSE NULL END",
                persisted=False,
            ),
            nullable=True,
        ),
    )
    op.create_index(
        "uq_carts_active_user_id",
        "carts",
        ["active_user_id"],
        unique=True,
    )
    op.create_index(
        "ix_carts_user_id",
        "carts",
        ["user_id"],
        unique=False,
    )
    op.drop_index("user_id", table_name="carts")


def downgrade() -> None:
    """Restore single-cart-per-user schema when no customer has multiple carts."""
    bind = op.get_bind()
    carts_table = sa.table(
        "carts",
        sa.column("user_id", sa.String(length=36)),
    )
    duplicate_user = bind.execute(
        sa.select(carts_table.c.user_id)
        .group_by(carts_table.c.user_id)
        .having(sa.func.count() > 1)
        .limit(1)
    ).first()
    if duplicate_user is not None:
        raise RuntimeError(
            "Cannot downgrade carts schema: one or more customers have multiple "
            "carts, which violates the previous unique constraint on carts.user_id."
        )

    op.drop_index("uq_carts_active_user_id", table_name="carts")
    # Recreate unique index `user_id` before dropping `ix_carts_user_id` so
    # foreign key `carts_ibfk_1` always retains a supporting index in MySQL.
    op.create_index(
        "user_id",
        "carts",
        ["user_id"],
        unique=True,
    )
    op.drop_index("ix_carts_user_id", table_name="carts")
    op.drop_column("carts", "active_user_id")