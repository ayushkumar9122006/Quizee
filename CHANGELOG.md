# Changelog

## [Unreleased] - Repository quality pass (Dec 2026)

### Security
- **Login limit:** 10 wrong passwords for one email in 10 minutes → 429 with `Retry-After`. A correct login or a password reset clears the count (`utils/login_limit.py`, `test_login_limit.py`).
- **Login timing:** unknown emails now take as long as real ones (dummy bcrypt check).
- **Secret key:** production refuses to start when `SECRET_KEY` is missing or still the default (warns when it is shorter than 32 characters).
- **Frontend headers** (`frontend/vercel.json`): `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`.
- **Dependencies:** python-multipart 0.0.9 → 0.0.31, Pillow 10.4 → 13.0, python-dotenv 1.0.1 → 1.2.2, axios 1.18 → 1.22 (fixes published advisories; `npm audit` now reports 0).

### Tests and CI
- **`backend/run_tests.py`** runs every test script with a time limit and prints a pass / fail / skip table. It only runs the database scripts against a local database.
- **GitHub Actions:** backend tests on Postgres 16, frontend build, weekly dependency audit.
- **Fixed test scripts:**
  - 4 scripts that printed PASSED but never exited now close their database connection;
  - `test_all_three_fixes` follows the current skipped-count rule;
  - 5 scripts no longer use paths on the owner's computer;
  - the 2 live-server scripts skip cleanly when no server is running;
  - `test_brevo_email` creates its own test student;
  - `test_regression_visual_match_live` signs in as the seeded admin (admins cannot sign up publicly).
- `requirements-dev.txt` (aiosqlite for the tests).
- `seed_jee_demo.py` uses a password that meets the new password rules.

### Frontend
- **The admin and student screens load as separate files**, so students no longer download the admin tools. A file missing after a new deploy triggers one reload.

### Repository
- Removed `quizforge-deploy-ready.zip` (an old copy of the app) and `patches-dec6/`.
- Moved the sample paper into `backend/tests_data/`.
- Stopped tracking the generated `test_response_sheet_output.pdf`.
- **New docs:** architecture diagram (`docs/ARCHITECTURE.md`), `docs/testing.md`, `docs/security.md`, `SECURITY.md`, a load-test plan for 50 / 100 / 250 / 500 students, and README screenshots taken with demo data.

## [Unreleased] — Fast import with Cloudinary

### Fixed
- With `CLOUDINARY_URL` set, saving a test waited for every image (~200 for an imported JEE paper) to upload first, so the import screen sat on "Importing…" for minutes. Tests now save immediately and their images move to Cloudinary in a background job right after (`move_quiz_images_to_cloudinary`); failed uploads stay inline.

## [Unreleased] — Sign in with Google

### Added
- **"Continue with Google"** on the student and admin login screens (Google Identity Services). The backend verifies Google's signed ID token against Google's public keys (`utils/google_auth.py`, no new dependency) and issues the normal QuiZee session.
  - existing email → logs into that account; new email (student screen) → student account created with the Google name and photo;
  - Google never creates admins; admin and student screens can't be swapped;
  - `GOOGLE_CLIENT_ID` on the backend only (the login screen fetches it from `GET /auth/google/config`); unset hides the button.
- `backend/test_google_login.py` (local RSA key in place of Google's).

### Fixed
- Two logins by the same user within one second crashed with a duplicate refresh token; refresh tokens now carry a random `jti`.

## [Unreleased] — Brevo for password-reset OTP emails

### Added
- **Brevo** transactional email API as the primary OTP sender (`BREVO_API_KEY`, `BREVO_SENDER_EMAIL`, `BREVO_SENDER_NAME`). It uses HTTPS, so it works on Render's free plan, which blocks SMTP ports.
- Clear log message when a Brevo **SMTP** key (`xsmtpsib-`) is pasted instead of the API key (`xkeysib-`).
- `backend/test_brevo_email.py` (mocked Brevo/Resend; includes the forgot-password endpoint).

### Changed
- Providers are tried in order Brevo → Resend → SMTP; a failure falls through to the next configured one instead of stopping.

## [Unreleased] — Room codes fully removed

### Removed
- `quiz_sessions.room_code` column and its index (migration `0013`); sessions are created automatically when a student starts a test.
- Remaining room-code / WebSocket references in the README, `docs/API.md`, `docs/ARCHITECTURE.md`, `docs/DEPLOYMENT.md`, schemas, analytics output, error messages and tests.

### Changed
- README sections 8–10 rewritten for the current app (test flow, security rules, real known limitations).

## [Unreleased] — PDF import for typeset JEE papers

### Added
- **Layout-aware PDF importer** (`services/pdf_layout_parser.py`) for papers made with KaTeX / MathJax / LaTeX maths (e.g. "Q1. … (a)…(d) … Correct Answer: B"):
  - reads by position, so maths fragments no longer scramble the text or split "(a)" from its value;
  - questions or options containing maths, tables, fractions, roots, matrices or pictures are cut from the PDF as crisp images (exactly as printed); plain text stays text, with proper sub/superscripts (C₈H₁₄, mol⁻¹, sp³d);
  - option pictures (structures, tables) are attached to their own option;
  - sections come from the paper's banners: "Mathematics – Section A (MCQ)", "Physics – Section B (Numerical)", …; the review screen starts with these sections;
  - questions end at the next section banner, so "SECTION B: NUMERICAL" no longer leaks into the last MCQ;
  - clean reading-order text is kept for chapter tagging even when the statement is an image.
- Numerical keys like "41.56 % (≈ 42)" accept both values ("41.56 or 42"); the admin key editor accepts "a or b".
- More JEE keyword phrases for the offline chapter tagger; generic words (mole, velocity, set…) count half.
- Import review shows image options; the test page shows an image statement full width; the response-sheet PDF draws image options and fits long section names.

## [Unreleased] — Streaks, badges, most improved; answer-key safety

### Added
- **Daily goal + streak**: a day counts when you revise your goal (default 10 questions from the notebook or weak-chapter practice) or submit a test. Streak chip on Home, the notebook and practice; streak panel with the last 14 days and a goal picker on My Progress.
- **Goal-done celebration**: when today's goal is hit (or a test is taken), the ring fills, the flame lights up, the streak number rolls up, confetti bursts and the week's days tick in. Plays once per student per day; respects reduced-motion. The streak chip pops with a +1 on every answer.
- **Badges** (16): first test, 5/10/25 tests, mastered 10/50/100 mistakes, 3/7/30-day streak, 5 practice sets, beat your target, new personal best, rank climber (+20 percentile), top 10 %, no silly mistakes. Locked badges show progress; new ones are flagged.
- **Most improved leaderboard**: ranked by improvement (last 2 tests vs the 2 before), not the top score. On My Progress (top 10 + you) and as an admin tab in Students & Progress.
- **Answer-key editor** on the admin Chapters screen (now "Chapters & answer keys"), with a "Missing key" filter; saving re-scores every submitted attempt. Admin quiz cards show "🔑 N missing answer keys".
- Migration `0012` (users.daily_goal, mistake_reviews; seeded from existing notebook reviews).

### Fixed
- **Wrong marks from guessed keys**: the AI used to default a missing key to option A when it had no API key or failed. It no longer guesses; questions without a key are ungraded (no marks, no penalty, excluded from totals and analytics) until the admin sets one.
- **PDF import of numerical answers**: "Answer: 12" / "2.5" are kept as numerical answers instead of being mapped to an option letter.
- **Late submits**: a submit more than 90 s past the server deadline scores the last autosaved answers, not the late payload.

## [Unreleased] — Next level: notebook, practice, autosave, PWA

### Added
- **Mistake notebook**: wrong / partial / skipped questions captured on every submission (and backfilled from history); spaced re-attempts 3 → 7 → 21 days; mastered after two correct in a row.
- **Practice my weak chapters**: 15–20 questions from the 3 weakest chapters, untimed with instant feedback, never counted in rank or trend; only from finished or closed tests.
- **Time strategy**: slow-and-wrong (> 4 min), rushed-and-wrong (< 20 s), time per subject vs topper and batch average (per test and across tests).
- **Easy / medium / hard** per question from batch accuracy, with marks lost on easy questions.
- **Target tracker**: goal out of 300, gap overall and per subject, estimated JEE Main percentile (published 2025 marks-vs-percentile analyses, clearly labelled as an estimate).
- **Autosave** every 30 s, on tab hide and on reconnect, with a Saved / Offline indicator; resume on any device (`saved_answers`, `in_progress`).
- **PWA**: manifest, icons, service worker (app shell only), Install app button, iOS Add-to-Home-Screen tip.
- **Fullscreen test mode**: leaving fullscreen is a strike under the 3-strike rule; prompts to re-enter.
- **Cloudinary** image storage when `CLOUDINARY_URL` is set, plus `migrate_images_to_cloudinary.py`.
- Migration `0011` (users.target_marks, mistake_items, practice_sets, practice_answers).

### Changed
- Test lists return lightweight cards (no questions, images or PDFs), in 2 queries instead of one full load per quiz.
- Scoring moved into `evaluate_answer()` and shared by tests, notebook and practice (all existing scoring tests pass unchanged).

### Removed
- Room codes, waiting room, live session monitor and the WebSocket room (`/sessions` create/join/start/end/participants, `/ws/{room}`).

### Security
- Solution PDF is no longer included in any quiz payload (only the gated `/quizzes/{id}/solution-pdf`).
- `/llm/explain` is blocked for students until they submit that test.


## [Unreleased] — JEE progress analytics

### Added
- **Subject + chapter on every question** (`questions.subject`, `chapter`, `chapter_source`; migration `0010`). Subject is backfilled from section names like "Physics – Section A".
- **JEE Main syllabus list** (`services/jee_syllabus.py`): 74 chapters across Physics / Chemistry / Maths, with keyword hints.
- **Chapter tagging** (`services/chapter_tagger.py`): AI picks from the fixed list (OpenRouter), keyword fallback with no key, majority-subject correction for single-subject papers. Suggestions are stored as `ai` / `keyword` until an admin confirms (`admin`).
- **PDF import**: detects "PHYSICS / CHEMISTRY / MATHEMATICS" headings; the review screen auto-suggests chapters and has a per-question subject/chapter picker plus "set subject for all".
- **Quiz setup**: subject + question type per section, one-click *JEE Main template* (3 × (20 MCQ + 5 numerical), 180 min, +4/−1).
- **Question editor**: question-type selector, numerical answer field, chapter picker with "Suggest chapter".
- **Admin → 🏷 Chapters** screen per quiz: suggest for untagged, confirm all, filter by untagged / needs confirmation.
- **Progress API** (`routers/progress.py`, `services/progress_service.py`): attempt report, student progress, batch insights.
- **Results → 🎯 Rank & Mistakes** tab: rank, percentile, subject-wise rank vs topper/average, marks lost to wrong vs skipped, chapter losses vs batch accuracy, score curve across all tests, mistake % per chapter.
- **Student → 📈 My Progress**: trend (improving / steady / declining), score + percentile curve, subject trends, focus list with diagnosis and advice, chapter × test mistake grid, sortable chapter table, strong chapters, question-type accuracy, test history.
- **Admin → 👥 Students & Progress**: student list with sparkline and trend, drill-down to any student, batch weak chapters (students struggling), batch average per test.

### Fixed
- Section score on the immediate results screen ignored multi-correct partial marks and numerical negatives.
- `crud/quiz.py` referenced `ContentType` without importing it.


All notable changes made during the production-readiness pass are documented here.

## [Unreleased] — Production Readiness Pass

### Fixed — Critical

- **Student room-code bypass (Root Cause #1)**
  - `backend/routers/session.py` (`submit`, `join`) — submission now requires a verified prior join; rejects with `403` if no join occurred; rejects join/submit against a closed session with `400`.
  - `backend/crud/session.py` — added `get_attempt()` (read-only lookup, no auto-create); `submit_attempt()` now guards against re-scoring an already-submitted attempt (idempotent).
  - `frontend/src/pages/StudentPage.jsx` — added a room-code entry modal; `handleTake` no longer skips straight to the quiz; `onTake` only fires after a successful `POST /sessions/join`.

- **Answer key exposed to students before submission (Root Cause #8)**
  - `backend/schemas/quiz.py` — added `QuestionStudentOut` / `QuizStudentOut` (omit `correct_answer` and `explanation`).
  - `backend/routers/quiz.py` (`published_quizzes`, `get_one`) — now return the student-safe schema for student-role requests, full schema for admins.

- **Inconsistent/duplicate scoring (Root Cause #5)**
  - `backend/schemas/session.py` — added `AnswerResultOut`, `AttemptResultOut`.
  - `backend/crud/session.py` (`submit_attempt`) — now returns `(Attempt, list[per-question result])`.
  - `backend/routers/session.py` (`submit`) — single server-side LLM resolution call; response now includes backend-authoritative per-question correctness.
  - `frontend/src/pages/StudentPage.jsx` (`handleSubmit`) — removed the separate client-side LLM answer-resolution call and local scoring; now uses the backend's `results[]` exclusively.
  - `frontend/src/services/llmService.js` — removed `findCorrectAnswers` (dead code after the above change).
  - `backend/routers/llm.py` — removed the now-unused `POST /llm/find-answer` route (`find_correct_answer` in `services/llm_service.py`, used internally by `resolve_unset_answers`, is unaffected and unchanged).

- **Analytics dashboard rendered blank on first load**
  - `backend/services/analytics_service.py` (`get_quiz_analytics`) — added a `total_submitted` alias so quiz-level analytics matches the field name the frontend gates its render on.

- **Duplicate auto-submit**
  - `frontend/src/components/Quiz/QuizAttempt.jsx` (`doSubmit`) — added a `submittedRef` re-entrancy guard.

- **Password hashing broken on any fresh install**
  - `backend/requirements.txt` — pinned `bcrypt==4.0.1` (passlib 1.7.4 is incompatible with bcrypt ≥ 4.1's stricter 72-byte handling, which previously crashed every register/login call with a 500).

- **Every quiz save with an image failed (`StringDataRightTruncationError`)**
  - `backend/models/all_models.py` — `Question.question_image`, `Question.explanation_image`, `Question.diagram`, `Option.image` changed from `String(500)` to `Text`.
  - `backend/alembic/versions/0002_widen_image_columns.py` — **new migration**, widens the four columns on an existing database.

- **Analytics endpoints returned 500 against a real Postgres database**
  - `backend/models/all_models.py` — `User.role`, `Question.content_type`, `Option.content_type`, `QuizSession.status`, `Attempt.status` changed from `SAEnum(...)` to `String(20)`, matching what the Alembic migration actually creates (this mismatch previously caused SQLAlchemy to compile queries with a Postgres enum-type cast against a plain `VARCHAR` column, which fails with `operator does not exist`).
  - `backend/alembic/versions/0003_drop_orphan_enum_types.py` — **new migration**, drops the four orphan native Postgres enum types that `Base.metadata.create_all()` had silently created to match the (now-corrected) old model declarations.

- **Backend failed to start on a fresh checkout**
  - `backend/main.py` — moved `os.makedirs(...)` for the upload directories to run before `app.mount("/uploads", StaticFiles(...))` (previously ran inside the `lifespan` startup handler, which executes *after* the module-level `StaticFiles` mount already needs the directory to exist).

- **Session/WebSocket reconnect using a stale token**
  - `frontend/src/services/wsService.js` — on an auth-related WS close (codes 4001/4002), the client now calls `POST /auth/refresh` and reconnects with the new token instead of retrying with the expired one.

### Removed — Dead code / duplicate logic / unused imports

- `frontend/src/services/llmService.js` — removed unused `findCorrectAnswers`.
- `backend/routers/llm.py` — removed the unused `/llm/find-answer` route and its `FindAnswerRequest` schema; removed a redundant duplicate DB query in `explain()` (the function queried the same question twice — once without eager-loaded options, immediately discarded, then again with eager loading).
- `backend/services/analytics_service.py` — removed unused `LeaderboardEntry` import.
- `backend/routers/quiz.py` — removed unused `QuizListOut`, `QuizStatus` imports.
- `backend/routers/auth.py` — removed unused `timedelta`, `settings` imports.
- `backend/models/all_models.py` — removed unused `sqlalchemy.dialects.postgresql.UUID` import; removed now-unused `Enum as SAEnum` import after the enum→string column fix above.
- `backend/crud/quiz.py` — removed unused `func`, `QuestionCreate` imports.
- `backend/websocket/manager.py` — removed unused `asyncio`, `Any` imports.
- `backend/websocket/events.py` — removed unused `Any` import.
- `frontend/src/services/wsService.js` — removed two informational `console.log` debug statements (connection status is already exposed via the `ws:connected`/`ws:disconnected` event listeners; `console.error`/`console.warn` calls on genuine error paths were kept).
- Repository cleanup: removed a stray/junk `backend/{database,models,schemas,...}` literal directory and a matching `frontend/src/{components` directory (artifacts of an unexpanded shell brace-expansion), a scratch `backend/BLOCK1_SETUP.md` setup-notes file, all `__pycache__` directories, and the platform-specific `backend/venv` / `frontend/node_modules` dependency trees (both are regenerated from `requirements.txt` / `package.json` at install time, not shipped).

### Added

- `backend/alembic/versions/0002_widen_image_columns.py` — new migration.
- `backend/alembic/versions/0003_drop_orphan_enum_types.py` — new migration.
- `README.md` — full rewrite covering installation, environment variables, database setup, migrations, local dev, production deployment, bugs fixed, new features, and known limitations.
- `CHANGELOG.md` — this file.

### API Changes

| Endpoint | Change |
|---|---|
| `POST /sessions/{id}/submit` | Now returns `AttemptResultOut` (adds `results: [{question_id, selected_option, correct_answer, is_correct, marks_awarded}]`) instead of `AttemptOut`. Now returns `403` if the caller never joined the session, and `400` if the session has already ended. |
| `POST /sessions/join` | Now returns `400` if the target session has already ended (previously allowed joining a closed room). |
| `GET /quizzes/published` | Students now receive `QuizStudentOut` (no `correct_answer`/`explanation` per question); admins unaffected. |
| `GET /quizzes/{quiz_id}` | Same student/admin schema split as above. |
| `GET /quizzes/{quiz_id}/analytics` | Response now also includes `total_submitted` (alias of `total_attempts`) for frontend compatibility. |
| `POST /llm/find-answer` | **Removed** — had zero remaining callers after the scoring-consistency fix above. |

### Frontend Changes

| File | Change |
|---|---|
| `src/pages/StudentPage.jsx` | Added room-code join modal and state (`joinTarget`, `roomCode`, `joinError`, `joining`); `handleTake`, `handleJoinSubmit`, `handleJoinCancel`, `handleLeaveRoom` added/rewritten; `handleSubmit` rewritten to use only backend-returned results. |
| `src/components/Quiz/QuizAttempt.jsx` | Added `submittedRef` re-entrancy guard in `doSubmit`. |
| `src/services/wsService.js` | Added `_refreshToken()`; auth-close-code detection (`AUTH_CLOSE_CODES`); reconnect now `async` and refreshes the token when appropriate; removed 2 debug `console.log` calls. |
| `src/services/llmService.js` | Removed `findCorrectAnswers`. |

### Database Migration Chain

```
0001_initial.py                    Initial schema — all 11 tables
0002_widen_image_columns.py        question_image/explanation_image/diagram/image: VARCHAR(500) → TEXT
0003_drop_orphan_enum_types.py     Drop orphan Postgres ENUM types (userrole, contenttype, sessionstatus, attemptstatus)
```
Run `alembic upgrade head` — all three are required on every environment, including ones already running `0001`.
