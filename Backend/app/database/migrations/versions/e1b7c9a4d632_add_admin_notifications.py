"""Add persistent per-administrator order notifications.

Revision ID: e1b7c9a4d632
Revises: d3a9f1c82b45
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "e1b7c9a4d632"
down_revision: str | Sequence[str] | None = "d3a9f1c82b45"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "admin_notifications",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("recipient_admin_user_id", sa.String(length=36), nullable=False),
        sa.Column("order_id", sa.String(length=36), nullable=False),
        sa.Column(
            "notification_type",
            sa.String(length=40),
            server_default="new_order",
            nullable=False,
        ),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("message", sa.String(length=255), nullable=False),
        sa.Column(
            "is_read",
            sa.Boolean(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["recipient_admin_user_id"],
            ["admin_users.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "recipient_admin_user_id",
            "order_id",
            "notification_type",
            name="uq_admin_notifications_recipient_order_type",
        ),
    )
    op.create_index(
        "ix_admin_notifications_recipient_created",
        "admin_notifications",
        ["recipient_admin_user_id", "created_at"],
    )
    op.create_index(
        "ix_admin_notifications_recipient_read",
        "admin_notifications",
        ["recipient_admin_user_id", "is_read"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_admin_notifications_recipient_read",
        table_name="admin_notifications",
    )
    op.drop_index(
        "ix_admin_notifications_recipient_created",
        table_name="admin_notifications",
    )
    op.drop_table("admin_notifications")
