"""Free trial gets its own end date: users.trial_until

Before, the 7-day trial was stored in users.access_until and users.advanced_until (the plan end
dates), so a new student showed as "Main + Advanced". Students who have never paid and were never
given days by the admin have their trial moved to trial_until; everyone else is unchanged.

Revision ID: 0022
Revises: 0021
"""
import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

NO_PLAN_ROWS = "NOT EXISTS (SELECT 1 FROM payments p WHERE p.user_id = users.id AND p.status IN ('paid', 'granted'))"


def upgrade():
    insp = sa.inspect(op.get_bind())
    if "trial_until" not in {c["name"] for c in insp.get_columns("users")}:
        op.add_column("users", sa.Column("trial_until", sa.DateTime(), nullable=True))
    op.execute(
        "UPDATE users SET trial_until = CASE WHEN advanced_until IS NULL OR access_until >= advanced_until "
        "THEN access_until ELSE advanced_until END, access_until = NULL, advanced_until = NULL "
        f"WHERE (access_until IS NOT NULL OR advanced_until IS NOT NULL) AND {NO_PLAN_ROWS}"
    )


def downgrade():
    op.execute(
        "UPDATE users SET access_until = trial_until, advanced_until = trial_until "
        f"WHERE trial_until IS NOT NULL AND access_until IS NULL AND advanced_until IS NULL AND {NO_PLAN_ROWS}"
    )
    op.drop_column("users", "trial_until")
