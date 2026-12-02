"""Payments: users.access_until, users.reminder_sent_for, payments table

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-02 18:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    cols = {c["name"] for c in insp.get_columns("users")}
    if "access_until" not in cols:
        op.add_column("users", sa.Column("access_until", sa.DateTime(), nullable=True))
    if "reminder_sent_for" not in cols:
        op.add_column("users", sa.Column("reminder_sent_for", sa.DateTime(), nullable=True))
    if "payments" not in set(insp.get_table_names()):
        op.create_table(
            "payments",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("razorpay_order_id", sa.String(64), nullable=True, unique=True),
            sa.Column("razorpay_payment_id", sa.String(64), nullable=True, unique=True),
            sa.Column("amount_paise", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("currency", sa.String(8), nullable=False, server_default="INR"),
            sa.Column("days", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("status", sa.String(20), nullable=False, server_default="created"),
            sa.Column("note", sa.String(255), nullable=True),
            sa.Column("access_until", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("paid_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_payments_user_id", "payments", ["user_id"])


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "payments" in set(insp.get_table_names()):
        op.drop_table("payments")
    cols = {c["name"] for c in insp.get_columns("users")}
    for c in ("reminder_sent_for", "access_until"):
        if c in cols:
            op.drop_column("users", c)
