"""Payments + test categories: quizzes.category, users.access_until / advanced_until / reminder_sent_for, payments table,
questions.chapter_confidence / tag_text, quizzes.audience / paper_group / paper_no, test_plans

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
    if "advanced_until" not in cols:
        op.add_column("users", sa.Column("advanced_until", sa.DateTime(), nullable=True))
    if "category" not in {c["name"] for c in insp.get_columns("quizzes")}:
        op.add_column("quizzes", sa.Column("category", sa.String(30), nullable=False, server_default="jee_main"))
    if "audience" not in {c["name"] for c in insp.get_columns("quizzes")}:
        op.add_column("quizzes", sa.Column("audience", sa.String(20), nullable=False, server_default="all"))
    if "paper_group" not in {c["name"] for c in insp.get_columns("quizzes")}:
        op.add_column("quizzes", sa.Column("paper_group", sa.String(36), nullable=True))
        op.add_column("quizzes", sa.Column("paper_no", sa.Integer(), nullable=True))
        op.create_index("ix_quizzes_paper_group", "quizzes", ["paper_group"])
    if "test_plans" not in set(insp.get_table_names()):
        op.create_table(
            "test_plans",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("title", sa.String(200), nullable=False),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column("audience", sa.String(20), nullable=False, server_default="all"),
            sa.Column("file_name", sa.String(255), nullable=True),
            sa.Column("file_type", sa.String(100), nullable=True),
            sa.Column("file_data", sa.Text(), nullable=True),
            sa.Column("creator_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_test_plans_created_at", "test_plans", ["created_at"])
    qcols = {c["name"] for c in insp.get_columns("questions")}
    if "chapter_confidence" not in qcols:
        op.add_column("questions", sa.Column("chapter_confidence", sa.Float(), nullable=True))
    if "tag_text" not in qcols:
        op.add_column("questions", sa.Column("tag_text", sa.Text(), nullable=True))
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
            sa.Column("plan", sa.String(20), nullable=False, server_default="main"),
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
    for c in ("advanced_until", "reminder_sent_for", "access_until"):
        if c in cols:
            op.drop_column("users", c)
    if "test_plans" in set(insp.get_table_names()):
        op.drop_table("test_plans")
    for c in ("paper_no", "paper_group", "audience", "category"):
        if c in {x["name"] for x in insp.get_columns("quizzes")}:
            op.drop_column("quizzes", c)
    qcols = {c["name"] for c in insp.get_columns("questions")}
    for c in ("tag_text", "chapter_confidence"):
        if c in qcols:
            op.drop_column("questions", c)
