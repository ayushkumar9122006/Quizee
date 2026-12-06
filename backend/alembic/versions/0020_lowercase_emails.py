"""Store e-mail addresses in small letters

Sign-in and sign-up always looked an e-mail up in small letters, but sign-up saved it as typed,
so "Riya@gmail.com" could not log in and "riya@gmail.com" could sign up a second time.
Existing addresses are changed to small letters, except where that would clash with another account
(both are left as they are; the admin can delete the extra one).

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-07 10:00:00
"""
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        UPDATE users AS u SET email = lower(trim(u.email))
        WHERE u.email <> lower(trim(u.email))
          AND NOT EXISTS (
              SELECT 1 FROM users o
              WHERE o.id <> u.id AND lower(trim(o.email)) = lower(trim(u.email))
          )
    """)


def downgrade() -> None:
    pass   # nothing to undo: the old capital letters are not kept
