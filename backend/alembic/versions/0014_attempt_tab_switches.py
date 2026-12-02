"""Store tab-switch strikes on the attempt (server-side, survives refresh / new device)

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-02 10:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "tab_switches" not in {c["name"] for c in insp.get_columns("attempts")}:
        op.add_column("attempts", sa.Column("tab_switches", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "tab_switches" in {c["name"] for c in insp.get_columns("attempts")}:
        op.drop_column("attempts", "tab_switches")
