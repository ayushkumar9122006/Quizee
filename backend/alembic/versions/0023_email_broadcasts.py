"""Admin emails to students: email_broadcasts table + users.email_opt_out (unsubscribe link)

Revision ID: 0023
Revises: 0022
"""
import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade():
    insp = sa.inspect(op.get_bind())
    if "email_opt_out" not in {c["name"] for c in insp.get_columns("users")}:
        op.add_column("users", sa.Column("email_opt_out", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    tables = insp.get_table_names()
    if "email_broadcasts" not in tables:
        op.create_table(
            "email_broadcasts",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("admin_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            # "notices" is made at start-up (create_all) on a brand-new database, so the link is only added when it exists
            sa.Column("notice_id", sa.String(36),
                      *([sa.ForeignKey("notices.id", ondelete="SET NULL")] if "notices" in tables else []), nullable=True),
            sa.Column("subject", sa.String(200), nullable=False),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("audience", sa.String(20), nullable=False),
            sa.Column("recipients", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("sent", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("failed", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("skipped", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("opted_out", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(20), nullable=False, server_default="sending"),
            sa.Column("error", sa.String(500), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_email_broadcasts_admin_id", "email_broadcasts", ["admin_id"])
        op.create_index("ix_email_broadcasts_notice_id", "email_broadcasts", ["notice_id"])
        op.create_index("ix_email_broadcasts_created_at", "email_broadcasts", ["created_at"])


def downgrade():
    insp = sa.inspect(op.get_bind())
    if "email_broadcasts" in insp.get_table_names():
        op.drop_table("email_broadcasts")
    if "email_opt_out" in {c["name"] for c in insp.get_columns("users")}:
        op.drop_column("users", "email_opt_out")
