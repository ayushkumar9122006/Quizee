"""Indexes for foreign keys that had none, and for e-mail lookups ignoring capitals

Only adds indexes (no table or data change). Pages that read a student's attempts, a test's
sessions, a question's answers etc. no longer scan the whole table as it grows.
IF NOT EXISTS: a database made with create_all may already have some of them.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-07 18:00:00
"""
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

# (index name, table, column) - names match what SQLAlchemy uses for index=True
FK_INDEXES = [
    ("ix_answers_question_id", "answers", "question_id"),
    ("ix_attempts_student_id", "attempts", "student_id"),
    ("ix_feedback_quiz_id", "feedback", "quiz_id"),
    ("ix_leaderboard_student_id", "leaderboard", "student_id"),
    ("ix_mistake_items_question_id", "mistake_items", "question_id"),
    ("ix_mistake_items_quiz_id", "mistake_items", "quiz_id"),
    ("ix_mistake_reviews_item_id", "mistake_reviews", "item_id"),
    ("ix_notices_creator_id", "notices", "creator_id"),
    ("ix_practice_answers_question_id", "practice_answers", "question_id"),
    ("ix_quiz_sessions_quiz_id", "quiz_sessions", "quiz_id"),
    ("ix_quizzes_creator_id", "quizzes", "creator_id"),
    ("ix_refresh_tokens_user_id", "refresh_tokens", "user_id"),
    ("ix_test_plans_creator_id", "test_plans", "creator_id"),
]


def upgrade() -> None:
    # "notices" is made by the app at start-up (create_all), not by a migration, so on a brand-new
    # database it does not exist yet here; create_all then adds its index itself (index=True in the model).
    for name, table, column in FK_INDEXES:
        op.execute(f"DO $$ BEGIN IF to_regclass('public.{table}') IS NOT NULL THEN "
                   f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({column}); END IF; END $$")
    op.execute("CREATE INDEX IF NOT EXISTS ix_users_email_lower ON users (lower(email))")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_users_email_lower")
    for name, _table, _column in FK_INDEXES:
        op.execute(f"DROP INDEX IF EXISTS {name}")
