"""Saved per-attempt and per-test analytics (fast progress pages)

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-02 15:00:00

Empty on creation: rows are built automatically the first time a progress page
needs them (and on every new submission afterwards).
"""
from alembic import op
import sqlalchemy as sa

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "attempt_stats" not in tables:
        op.create_table(
            "attempt_stats",
            sa.Column("attempt_id", sa.String(36), sa.ForeignKey("attempts.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("quiz_id", sa.String(36), sa.ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False),
            sa.Column("student_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("session_id", sa.String(36), nullable=False),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("submitted_at", sa.DateTime(), nullable=True),
            sa.Column("score", sa.Float(), nullable=False, server_default="0"),
            sa.Column("total_marks", sa.Float(), nullable=False, server_default="0"),
            sa.Column("score_pct", sa.Float(), nullable=False, server_default="0"),
            sa.Column("time_taken_sec", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("auto_submitted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("subjects", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("data", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("computed_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_attempt_stats_quiz_id", "attempt_stats", ["quiz_id"])
        op.create_index("ix_attempt_stats_student_id", "attempt_stats", ["student_id"])
    if "quiz_stats" not in tables:
        op.create_table(
            "quiz_stats",
            sa.Column("quiz_id", sa.String(36), sa.ForeignKey("quizzes.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("data", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("computed_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        )


def downgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "quiz_stats" in tables:
        op.drop_table("quiz_stats")
    if "attempt_stats" in tables:
        op.drop_table("attempt_stats")
