# Testing

## Backend test scripts

The backend tests are plain Python scripts (`backend/test_*.py`), not pytest. Each script exits with:

- `0` when it passes;
- `77` when it is skipped (e.g. it needs a running server);
- anything else when it fails.

`backend/run_tests.py` runs them all, each in its own process with a time limit, and prints a table.

```bash
cd backend
pip install -r requirements-dev.txt
python run_tests.py
```

Other ways to run it:

- `python run_tests.py billing email` runs only the scripts whose names contain those words.
- `python run_tests.py --no-db` skips the scripts that need Postgres.
- `TEST_TIMEOUT=600 python run_tests.py` gives each script more time (the default is 300 s).
- `COVERAGE=1 python run_tests.py`, then `coverage combine && coverage report`, measures line coverage across all scripts.

### Which scripts need what

| Needs | Scripts | How to provide it |
|---|---|---|
| Nothing (SQLite in memory) | most scripts | — |
| A **local** Postgres in `DATABASE_URL` | brevo_email, google_login, multi_feature_update, phase3_duration, phase4_notice_board, phase5_features, quiz_cascade_delete_e2e, resend_email_flow | `alembic upgrade head` then `python seed.py` on an empty local database |
| A running API at `localhost:8000` | quiz_cascade_delete_e2e, regression_visual_match_live | `uvicorn main:app --port 8000` (otherwise they print SKIPPED) |

**Safety:** the database scripts create test users and tests.

- `run_tests.py` only runs them when `DATABASE_URL` points at `localhost`, `127.0.0.1` or the CI service `postgres`. Otherwise they are skipped.
- Never point the tests at production.

### What is covered

| Area | Scripts |
|---|---|
| Scoring and marking | `jee_advanced_marking`, `numerical_default_negative_marking`, `skipped_count`, `all_three_fixes`, `phase1_critical_submission` |
| Timer, resume, tab switches | `phase1_critical_submission`, `tab_switch_strikes`, `concurrent_start` (25 students start a new test at once: one session, nobody gets an error) |
| Progress and analytics | `progress_stats` (saved numbers equal the raw-answer numbers), `progress_categories`, `analytics`, `error_reasons` |
| PDF import | `pdf_formats` (every sample paper), `paragraph_questions`, `options_in_picture`, `pdf_chapter_line`, `control_chars`, `pdf_importer`, `bulk_importer_e2e`, `section_assignment_e2e`, `scanned_pdf_and_media` |
| Solutions and PDFs | `solutions_pdf`, `solution_pdf_compress`, `response_sheet_generation` |
| Chapter tagging | `chapter_tagging` (benchmark set), `image_chapter_tagging` (simulated model) |
| Accounts | `email_case`, `password_policy`, `login_limit`, `google_login`, `resend_email_flow`, `brevo_email` |
| Admin, payments, notices | `admin_features`, `billing`, `feedback`, `phase4_notice_board`, `linked_papers` |
| Security headers | `csp_report` (browser CSP reports logged, junk ignored, flood limited) |

## Frontend unit and component tests

Vitest + React Testing Library (`frontend/src/**/*.test.js(x)`, config in `frontend/vitest.config.js`).

```bash
cd frontend
npm test
```

```bash
npm run test:coverage
```

| File | What it checks |
|---|---|
| `services/passwordPolicy.test.js` | Same password rules as the backend; strength bar |
| `services/examOrder.test.js` | Maths → Physics → Chemistry for JEE Main / part syllabus / formula; JEE Advanced keeps the paper order |
| `services/attemptStorage.test.js` | Saved answers kept per student and per test; clearing; time left on resume |
| `services/demoTest.test.js` | Demo grading (+4 / −1, numerical +4 / 0, skipped), rounding, clean-up |
| `components/Quiz/QuizAttempt.test.jsx` | Exam screen: a choice counts only after a SAVE button; Mark for Review; last question has no NEXT and no jump to Q1; saved answers follow their question when the subject order changed; submit cannot be sent twice |

`npm run lint` runs ESLint with the rules that catch real bugs (undefined names, hooks rules, missing keys).


## End-to-end rehearsal (browser)

`tools/e2e/phase7_rehearsal.js` uses Playwright to run the launch checklist on a local copy:

- sign up, wrong password, password reset by OTP;
- PDF import, notice and solution PDF;
- take a test, reload and resume, submit;
- result page and response sheet;
- progress, notebook;
- 3 students submitting at the same moment (checks ranks);
- admin delete.

```bash
node tools/e2e/phase7_rehearsal.js
```

```bash
PHONE=1 node tools/e2e/phase7_rehearsal.js
```

It expects the API on `localhost:8000` (with `seed.py` users) and the frontend on `localhost:5173`.
`E2E_API_LOG` names the API log file it reads the OTP from (default `/tmp/e2e_api.log`).

`E2E_CSP=1` serves every page with the Content-Security-Policy from `frontend/vercel.json`, **enforced** and pointed
at the local API, and fails if the browser blocks anything. Use it with the production build
(`npx vite build` then `npx vite preview --port 5173`); the dev server adds inline scripts that the policy would block.
 Result on 7 Dec 2026: 15/15 on desktop and phone size, against both `npm run dev` and the production build (`vite preview`).

## Continuous integration

GitHub Actions in `.github/workflows/`:

| Workflow | What it does |
|---|---|
| `backend-ci.yml` | `ruff`; Postgres 16 service; `alembic upgrade head` → `downgrade base` → `upgrade head` on an empty database; `seed.py`; starts the API; runs `run_tests.py` with coverage and prints the coverage report |
| `frontend-ci.yml` | `npm ci`, `npm run lint`, Vitest with coverage, `npm run build` |
| `dependency-checks.yml` | `pip-audit` (fails on any known advisory) and `npm audit` (fails on high / critical in packages sent to students; dev tools report only). Weekly and on pull requests |

CI uses throw-away values (a dummy `SECRET_KEY`, a local database). It never needs production secrets.

## Not covered yet

- Frontend unit tests cover the services and the exam screen only; other screens are covered by the browser rehearsal.
- Real Razorpay, Brevo, Google and OpenRouter calls are mocked or simulated in tests.
