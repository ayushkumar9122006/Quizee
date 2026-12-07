# Database design

PostgreSQL (Neon, Singapore in production; Postgres 16 locally and in CI). Models live in
`backend/models/all_models.py`; changes go through Alembic migrations in `backend/alembic/versions/`
(0001–0021). All ids are UUID strings (`String(36)`).

## Tables

```mermaid
erDiagram
  users ||--o{ quizzes : creates
  users ||--o{ attempts : writes
  users ||--o{ refresh_tokens : has
  users ||--o{ password_reset_otps : has
  users ||--o{ payments : pays
  users ||--o{ notices : posts
  users ||--o{ feedback : sends
  quizzes ||--o{ questions : has
  questions ||--o{ options : has
  questions ||--o| explanations : has
  quizzes ||--o{ quiz_sessions : "is run as"
  quiz_sessions ||--o{ attempts : has
  attempts ||--o{ answers : has
  quiz_sessions ||--o{ leaderboard : ranks
  attempts ||--|| attempt_stats : "summed in"
  quizzes ||--|| quiz_stats : "summed in"
  users ||--o{ mistake_items : "mistake notebook"
  mistake_items ||--o{ mistake_reviews : has
  users ||--o{ practice_sets : has
  practice_sets ||--o{ practice_answers : has
  notices ||--o{ notice_reads : "read by"
```

| Group | Tables | Notes |
|---|---|---|
| Accounts | `users`, `refresh_tokens`, `password_reset_otps` | E-mail saved in small letters (0020), unique. OTPs are stored hashed. |
| Tests | `quizzes`, `questions`, `options`, `explanations` | `quizzes.category`, `audience`, `is_free`, `paper_group` / `paper_no`. Solution pictures in `questions.explanation_image`. |
| Taking a test | `quiz_sessions`, `attempts`, `answers` | One attempt per student per session; one answer row per question. |
| Results | `leaderboard`, `attempt_stats`, `quiz_stats` | Ranks are recomputed set-based under a per-session advisory lock. Stats are saved on submit and rebuilt on demand. |
| Learning | `mistake_items`, `mistake_reviews`, `practice_sets`, `practice_answers` | Mistake notebook and weak-chapter practice. |
| Admin / other | `notices`, `notice_reads`, `feedback`, `test_plans`, `payments` | `notices` / `notice_reads` are made by the app at start-up (`create_all`), not by a migration. |

## Rules the database enforces

| Rule | How |
|---|---|
| A student cannot start the same session twice | `UNIQUE (session_id, student_id)` on `attempts` |
| A question is answered once per attempt (autosave is an upsert) | `UNIQUE (attempt_id, question_id)` on `answers` |
| One leaderboard row per student per session | `UNIQUE (session_id, student_id)` on `leaderboard` |
| A payment is counted once | `UNIQUE (razorpay_order_id)`, `UNIQUE (razorpay_payment_id)` on `payments` |
| One mistake-notebook entry per question | `UNIQUE (student_id, question_id)` on `mistake_items` |
| A notice is marked read once | `UNIQUE (notice_id, user_id)` on `notice_reads` |
| Deleting a user / test removes everything under it | `ON DELETE CASCADE` on every child key (feedback and test plans keep the row: `SET NULL`) |

## Indexes

Every foreign-key column has an index (migration **0021** added the 13 that were missing, e.g.
`attempts.student_id`, `quiz_sessions.quiz_id`, `answers.question_id`), plus `lower(email)` for log-in.
Composite indexes cover the hot paths: `questions (quiz_id, order_index)`, `options (question_id, order_index)`,
`leaderboard (session_id, rank)`.

## Migrations

- Every migration has a `downgrade()`. CI runs `upgrade head` → `downgrade base` → `upgrade head` on an empty database.
- Migrations only add or change; columns are never renamed or dropped while the live app might still read them.
- Render runs `alembic upgrade head` before starting the API, so a migration must work on the live data
  (index-only and "add column with default" are safe; anything that rewrites a large table is planned first).
- Never point a migration test at production: use a local database.
