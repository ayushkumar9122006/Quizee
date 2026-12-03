"""Student's own reason for a wrong answer: answers.error_reason

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-03 12:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "error_reason" not in {c["name"] for c in insp.get_columns("answers")}:
        op.add_column("answers", sa.Column("error_reason", sa.String(20), nullable=True))


def downgrade() -> None:
    op.drop_column("answers", "error_reason")
