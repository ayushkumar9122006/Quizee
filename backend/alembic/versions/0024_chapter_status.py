"""Student syllabus map: chapter_status (current) + chapter_status_log (dated history)

Revision ID: 0024
Revises: 0023
"""
import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade():
    tables = sa.inspect(op.get_bind()).get_table_names()
    if "chapter_status" not in tables:
        op.create_table(
            "chapter_status",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("student_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("subject", sa.String(40), nullable=False),
            sa.Column("chapter", sa.String(120), nullable=False),
            sa.Column("status", sa.String(20), nullable=False),
            sa.Column("source", sa.String(20), nullable=False, server_default="student"),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("student_id", "subject", "chapter", name="uq_chapter_status_student_chapter"),
        )
        op.create_index("ix_chapter_status_student_id", "chapter_status", ["student_id"])
    if "chapter_status_log" not in tables:
        op.create_table(
            "chapter_status_log",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("student_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("subject", sa.String(40), nullable=False),
            sa.Column("chapter", sa.String(120), nullable=False),
            sa.Column("status", sa.String(20), nullable=False),
            sa.Column("source", sa.String(20), nullable=False, server_default="student"),
            sa.Column("changed_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_chapter_status_log_student_id", "chapter_status_log", ["student_id"])


def downgrade():
    tables = sa.inspect(op.get_bind()).get_table_names()
    for t in ("chapter_status_log", "chapter_status"):
        if t in tables:
            op.drop_table(t)
