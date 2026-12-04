"""Free tests for trial (unpaid) students: quizzes.is_free

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-04 18:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "is_free" not in {c["name"] for c in insp.get_columns("quizzes")}:
        op.add_column("quizzes", sa.Column("is_free", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("quizzes", "is_free")
