<div align="center">

# QuiZee

**JEE Main and JEE Advanced mock tests on a real exam screen, with ranks, detailed analysis and a plan for what to fix next.**

[![FastAPI](https://img.shields.io/badge/FastAPI-0.165-009688?style=flat&logo=fastapi)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18-61DAFB?style=flat&logo=react)](https://react.dev)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?style=flat&logo=postgresql)](https://postgresql.org)
[![PWA](https://img.shields.io/badge/PWA-installable-5A0FC8?style=flat)](https://web.dev/progressive-web-apps/)

Live: **https://quizee-family.vercel.app**

</div>

---

## Contents

1. [What QuiZee is](#1-what-quizee-is)
2. [Features for students](#2-features-for-students)
3. [Features for the admin](#3-features-for-the-admin)
4. [Test types and marking](#4-test-types-and-marking)
5. [PDF import](#5-pdf-import)
6. [Subscriptions and payments](#6-subscriptions-and-payments)
7. [Accounts and security](#7-accounts-and-security)
8. [Tech stack and project layout](#8-tech-stack-and-project-layout)
9. [Running it locally](#9-running-it-locally)
10. [Environment variables](#10-environment-variables)
11. [Deployment](#11-deployment)
12. [Tests](#12-tests)
13. [Performance](#13-performance)
14. [Known limitations](#14-known-limitations)
15. [More documentation](#15-more-documentation)
16. [Contributors](#16-contributors)

---

## 1. What QuiZee is

QuiZee is a full-stack test platform for JEE preparation.

- **The admin** imports a question paper from a PDF, checks keys and chapters, and publishes it.
- **Students** write the test on a screen that looks and works like the JEE Main CBT. When they submit, they get their score, rank, percentile and a breakdown of where their marks went.
- **Over many tests**, students see whether they are improving, which chapters keep costing them marks, and why.

It runs in the browser on phones and laptops. It can also be installed as an app (PWA).

### Screenshots

These were taken from a local copy filled with demo data (`seed.py` + `seed_jee_demo.py`); no real students appear.

| Student home | Exam screen (JEE Main CBT style) |
|---|---|
| ![Student home](docs/screenshots/02-student-home.png) | ![Exam screen](docs/screenshots/03-exam-screen.png) |
| **Result and analysis** | **My Progress** |
| ![Result page](docs/screenshots/04-result.png) | ![My Progress](docs/screenshots/05-my-progress.png) |
| **My Syllabus** | **Admin dashboard** |
| ![My Syllabus](docs/screenshots/08-my-syllabus.png) | ![Admin dashboard](docs/screenshots/07-admin-dashboard.png) |
| **Exam screen on a phone** | |
| <img src="docs/screenshots/06-exam-phone.png" alt="Exam screen on a phone" width="260"> | |

### Architecture

![QuiZee architecture: the student's device, Vercel, the FastAPI backend on Render, Neon Postgres and the outside services](docs/diagrams/architecture.png)

### How a test flows

![QuiZee test workflow: admin imports and publishes a test, the student writes and submits it, the server scores and ranks it](docs/diagrams/test-workflow.png)

More detail: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## 2. Features for students

### Getting started
- **Sign up** with email and password, or **Continue with Google**.
- **Guided tour** on the first visit:
  - 11 steps that point at each part of the home screen;
  - the "How to use" button shows it again;
  - a second tour explains the exam screen during the first demo test.
- **6-minute demo test** for new students:
  - 6 questions (Maths, Physics, Chemistry) on the real exam screen;
  - works fully in the browser, so nothing is saved, ranked or counted in progress;
  - after submitting, students see every answer with a short explanation.
- **Forgot password**: a 6-digit code is sent by email, then the student sets a new password.

### Home screen
- **Urgent notices** are shown in full at the top. They stay until the admin changes them, or they expire.
- **Available tests first**, as compact cards. Each card shows duration, questions, marks, window and status (new / in progress / completed / locked).
- **Test planner** with the admin's upcoming test schedule (file can be opened or downloaded).
- **Notice board** with an unread count (checked every 30 s) and attachments.
- **Daily streak and goal**, motivation messages and badges.
- **Subscription** screen: current plan, days left, Buy buttons, payment history and receipt PDFs.
- **Requests & Feedback**: ask for a test, rate a test (1–5 stars), report a problem, give app feedback, and see the admin's reply.
- **Back gesture** (swipe-back / Android back) goes to the previous screen instead of closing the installed app. It never leaves a running test.

### The exam screen (JEE Main CBT style)
- **Header** with the test name, **Time Left**, and a **This Question** clock.
- **Section tabs**, plus a **question palette** with the official colours and legend. On phones the palette is a drawer.
- **Official buttons**: SAVE & NEXT, CLEAR, SAVE & MARK FOR REVIEW, MARK FOR REVIEW & NEXT, BACK, NEXT, SUBMIT.
- **CBT rule**: a choice counts only after a save button is pressed. BACK, NEXT and the palette keep the last saved answer.
- **Question statuses**: Not Visited, Not Answered, Answered, Marked for Review, and Answered & Marked (which is graded).
- **Subject order**: JEE Main style tests open Mathematics → Physics → Chemistry, like the real exam. JEE Advanced keeps the paper's order.
- **Last question**: the buttons become SAVE / MARK FOR REVIEW. There is no NEXT and no jump back to question 1, and a hint says to submit.
- **Per-question auto-move ("Auto next", the student's choice)**:
  - before each test the instructions screen asks "Do you want Auto next?" (Yes / No; the last answer is preselected,
    a resumed test keeps its choice); with No there is no per-question clock and nothing moves by itself;
  - each question gets *test duration ÷ number of questions* (at least 10 s);
  - when that runs out, a valid choice on screen is saved and the next question opens;
  - the clock restarts when a question is opened again.
- **Server timer**: the test ends automatically when time is up, even if the phone was closed.
- **Autosave every 30 s** and on every save. Answers are also kept on the device, so a crash, reload or switch of device resumes where the student left off.
- **Exam summary table** (answered, marked, not visited per section) before the final submit.
- **Fair-play rules**:
  - fullscreen during the test, and the screen is kept awake;
  - leaving the test for 2 s or more counts as a tab switch, and the count is stored on the server;
  - turning the screen off does not count.
- **Pictures**: questions and options with images can be tapped to zoom.

### After the test: result page
- **Score** (counts up), correct / wrong / skipped counts, accuracy, **rank**, **percentile** and **subject-wise rank**.
- **Live leaderboard** for the test.
- **Report tab**:
  - marks lost by chapter;
  - time strategy (time spent vs. marks);
  - easy questions missed;
  - target tracker and estimated JEE Main percentile (JEE Main tests only).
- **Question-by-question review** with your answer and the correct answer. Where the admin added them, a **worked-solution picture** is shown under each question; otherwise the AI explanation, if one exists.
- **"Why did I get it wrong?" tags** under each wrong or skipped question:
  - wrong, partly correct and skipped questions all offer the same 9 reasons: chapter not studied yet, formula not remembered, lack of time, not confident to solve, fear of the question, could not recall the concept (lack of revision), calculation mistake, did not understand the question, misread the question.
- **Response sheet PDF** with every question, your answer, the key and the solution picture.
- **Detailed Solutions PDF** (if the admin uploaded one).
- **Paper 1 + Paper 2 combined result** for linked JEE Advanced papers, with a rank among students who wrote both.
- **Analytics** for a submitted test (students see only their own data). Accuracy is correct ÷ attempted; the score % is shown separately.

### Long-term progress
- **My Progress** is shown **per test type** (JEE Main / Part syllabus / Formula / JEE Advanced), with tabs when the student has more than one type.
- Filters: **All · Last 5 / 10 / 20 tests**.
- Score trend, rank and percentile history, and chapter strength / weakness.
- **"Your top leaks"** card, built from real counts and the student's own reason tags.
- **"Chapters not studied yet"**: chapters the student tagged as not studied, by subject. A chapter moves to "Studied now" once a later test has a right answer from it.
- **"Why marks were lost"**: the 9 reasons grouped into **Knowledge gaps**, **Exam pressure** and **Silly mistakes**, with each group's share, marks lost per test and whether it is getting better or worse (last 3 tagged tests against the ones before). Also a chart of marks lost per test, short findings (for example "Silly mistakes: down from 38 to 11 marks per test"), and for each reason its subjects, top chapters and a tip.
- **My Syllabus**: the student marks each chapter Done / Half / Not started (with suggestions from their tests). Chapters not started are kept out of weak chapters and mistakes, and every score also shows **"on your syllabus"** next to the overall score.
- **Before your next test**: at most 3 concrete steps (repeat mistakes to re-solve, the chapter costing most marks, one exam-strategy rule); the full analysis sits under "Detailed analysis".
- **Attempt strategy** per subject and question type (attempt / careful / only when sure, from the break-even accuracy), blanks with no negative marking, time sinks and safe marks.
- **Mistake loop**: how many of last test's mistake chapters came back, and a mistake counts as closed only when re-solved in the notebook and right in the next test.
- **Suggested reasons** in the question review (one tap to accept), and a "rough" mark on percentiles from small batches.
- **Target tracker** (out of 300) with a JEE Main percentile estimate (JEE Main tests only).
- **Mistake Notebook**: every wrong or skipped question comes back for re-attempts after 3, 7 and 21 days, and is "mastered" after two correct answers in a row. Reason tags are shown here too.
- **Practice my weak chapters**: one click gives 15–20 questions from the weakest chapters, with instant feedback.
- **Badges** (16) and a **Most improved** leaderboard that ranks students by improvement, not top score.
- **Attempt history** with links back to every result.

---

## 3. Features for the admin

### Creating tests
- **Bulk Import PDF** (main workflow; see [PDF import](#5-pdf-import)).
  - Choose a category first: JEE Main / Part syllabus / JEE Advanced / Formula. It fills sections, marks per question type, duration and instructions, and all of these can be edited.
  - A review screen opens on "Needs review". The admin can fix text, options, keys, chapters and pictures, then import.
- **Manual editor** for questions: single correct, multiple correct, numerical, matching list and paragraph types, with images.
- **OCR from photos**: crop questions and diagrams out of a photo or scan.
- **Add solutions from PDF**:
  - cuts a solution PDF into one picture per question and matches it to the test (by subject, type and number);
  - checks the PDF's "Answer:" line against the key, and flags any question where they differ;
  - preview, untick, save.
- **Solution PDF upload**. Files up to 40 MB are accepted; anything over 15 MB is compressed automatically.

### Managing tests
- Publish / unpublish, an availability window, duration and sections per test.
- **Category** per test (sets which plan it belongs to) and **Free test** flag (trial students can open only these).
- **Audience** per test: everyone / Main plan / Advanced plan.
- **Link Paper 1 + Paper 2** for JEE Advanced.
- **Chapter tagger**: confirm or change the AI / keyword chapter of each question. "⚠ Check chapter" marks low-confidence tags.
- Changing a key or chapter **re-scores every submitted attempt** and refreshes saved stats.
- **Delete a test** asks for the test name and shows how many attempts will go. It also deletes the test's Cloudinary images.

### Students and batch
- **Students & Progress**: paged list (50 per page) with search, plus the same progress dashboard for each student.
- **Batch insights**: chapters the whole batch struggles with.
- **Analytics** per test: score distribution, question difficulty, subject and chapter breakdown.
- **Users** screen: list users and delete students. Their attempts are removed and the test is re-ranked. You can't delete yourself, or an admin who owns tests or notices.
- **Subscribers** screen: each student's tag (**Free**, **JEE Main**, **JEE Main + Advanced**), whether it was paid or given by the admin, and the end date. **Change plan** sets any tag for any number of days (same tag adds days; another tag ends the old plan now).
- **Requests & Feedback** inbox with a red count for new items. Filter, reply, set status, delete.

### Communication
- **Notice board**: text, attachment, priority (normal / high / **urgent**), expiry, on / off.
- **Test planner**: upload the schedule (PDF or image, up to 10 MB) for students.
- **Email students** (notice board tab): send to all students, one plan tag (Free / JEE Main / Main + Advanced / plan ended) or chosen people. Preview first; emails go out in the background with live counts and a history. Any notice can be emailed, or ticked to email when it is created. Every email has an unsubscribe link. Daily limit `EMAIL_DAILY_LIMIT` (280; Brevo's free plan allows 300).
- Other emails (through Brevo): password-reset codes, a "2 days left" reminder, and a payment receipt.

---

## 4. Test types and marking

| Category | Plan | Typical setup |
|---|---|---|
| JEE Main (full syllabus) | Main | 3 subjects × (Section A single correct + Section B numerical), 180 min |
| Part syllabus | Main | Same pattern on chosen chapters, time per question |
| Formula | Main | Short formula-based tests, ~1 min per question |
| JEE Advanced | Advanced | Paper pattern from the PDF; Paper 1 + Paper 2 can be linked |

Marking is set per section in the preset and can be edited.

- **JEE Main**:
  - single correct: +4 / −1;
  - numerical: +4 / 0.
- **JEE Advanced** (2024–25 pattern):
  - single correct: +3 / −1;
  - one or more correct: +4 if fully correct; +1 for each correct option chosen when no wrong option is chosen; −2 if any wrong option is chosen; 0 if left blank;
  - numerical / integer: +4 / 0;
  - matching list: +4 / −1.
- Numerical answers can have a range ("2.30 to 2.50") or alternatives ("41.5 or 42").
- **Answer keys are never guessed.** A question without a key is not graded until the admin sets one.

---

## 5. PDF import

QuiZee reads **digital PDFs** (made from Word / LaTeX / a PDF editor). Scanned PDFs have no text layer, so they return 0 questions with a clear message.

- **Layout-aware parser**: reads `Q1.` / `Q.15` question headers, `(A)`–`(D)` options and `Answer: (B)` / `Ans. B` lines.
- **Sections from the paper's banners**, e.g. "Physics · Section B (Numerical)". Lines such as "ONE OR MORE THAN ONE", "NUMERICAL VALUE" or "List-I" set the question type.
- **Maths and figures are kept as picture crops**, so nothing is lost. Crops are saved as JPEG when that is much smaller.
- **Options inside the question picture** (official-paper tables): plain "Option A–D" choices are added.
- **Paragraph / passage questions** (JEE Advanced): the paragraph is attached to each of its questions.
- **Solution boxes**: a "Solution" heading under a question becomes its worked-solution picture.
- **Chapter**: either a `Chapter: <name>` line or a `[Chapter: …]` tag on the question line sets the chapter, marked as confirmed by the admin. Names are matched to the JEE syllabus, including common aliases and spelling slips.
- **Automatic chapter tagging** for the rest:
  - keyword and formula matching;
  - AI through OpenRouter when a key is set (two keyword / AI opinions are resolved by a second AI call);
  - questions that are only a picture are read by a vision model, 5 per request.
- **Clean-up**: running page headers, footers, page numbers and invisible control characters are removed.
- **Duration**: if left empty, it is worked out from the number of questions after the PDF is read.
- Import runs in a worker thread, and images move to Cloudinary in the background.

Format guide for paper makers: [`docs/pdf-format/PDF_FORMAT_GUIDE.md`](docs/pdf-format/PDF_FORMAT_GUIDE.md), with sample papers for every category in `docs/pdf-format/`.

---

## 6. Subscriptions and payments

Payments are **off** until `PAYMENTS_ENABLED=true` and the Razorpay keys are set. While they are off, every test is open.

- **Free trial**: a new student gets the **Free** tag for 7 days from the first check. During the trial, students can open only tests marked **Free test**. Every other test shows "Subscribe to unlock", and after 7 days the free tests lock too.
- **Plans** (30 days, one-time payment through Razorpay):
  - **JEE Main** ₹99: JEE Main, Part syllabus and Formula tests;
  - **JEE Main + Advanced** ₹199: everything, including JEE Advanced.
- Buying a plan gives the **JEE Main** or **JEE Main + Advanced** tag. The admin can set any tag on the Subscribers screen; those days show as "Given by admin", not "Paid".
- A paid student who has started a test can always resume it. Only *new* tests are locked.
- **Safety**:
  - the checkout signature is checked (HMAC);
  - the webhook (`/billing/webhook`: payment.captured, order.paid, payment.failed) is verified;
  - days are added only once per order.
- **Receipt PDF** for each paid pass (receipt no. `QZ-<date>-<id>`), plus a receipt email.
- Policy pages required by Razorpay: About, Contact, Pricing, Terms, Privacy, Refund, Disclaimer (`frontend/public`).

---

## 7. Accounts and security

- **Passwords** are hashed with bcrypt, which runs in a thread so it doesn't block the server.
- **Password rules** apply to new passwords, at sign-up and "Forgot password":
  - at least 8 characters, with a letter and a number;
  - not a common password, or a common word plus digits (`Password@123`, `Jee@2026!`);
  - not close to the student's name or email.

  The app shows "You cannot use this password: …" and a Good / Strong bar while typing, and the server checks the same rules. Existing passwords keep working.
- **Emails ignore capital letters**, so `Riya@gmail.com` and `riya@gmail.com` are the same account. Signing up with an existing email is refused, with buttons to sign in or reset the password.
- **Google sign-in** never creates admins. An existing account with the same email signs straight in.
- **JWT** access and refresh tokens (PyJWT, HS256).
- **Answer keys never reach the student before they submit**:
  - students get a stripped copy of the test;
  - keys, explanations and solutions unlock only after submit;
  - scoring happens on the server, and a repeated submit changes nothing.
- **Password-reset codes** expire, and requests are throttled (60 s between codes).
- **Login limit**: after 10 wrong passwords for one email in 10 minutes, login waits until the 10 minutes have passed (429).
- **Students see only their own data** in progress and analytics.
- **Security headers** on the website: Content-Security-Policy (report-only for now), Permissions-Policy, no framing, no MIME sniffing.
- **Secrets** live only in the hosting dashboards (Render / Vercel), never in the repository.

---

## 8. Tech stack and project layout

| Part | Technology |
|---|---|
| Backend | Python 3.11, FastAPI, async SQLAlchemy 2.0 + asyncpg, Alembic (migrations 0001–0024), Pydantic v2, JWT (PyJWT) + bcrypt |
| PDF | PyMuPDF (layout parser, crops, compression, response sheets and receipts) |
| Frontend | React 18 + Vite, axios, Recharts, lucide-react icons, PWA (service worker) |
| Database | PostgreSQL (production: Neon, AWS Singapore) |
| Services | Cloudinary (images), Brevo (email), Google Identity (sign-in), OpenRouter (optional AI), Razorpay (payments) |
| Hosting | Render (backend, Singapore) and Vercel (frontend) |

```
backend/
  main.py                 app, CORS, routers, startup tasks (/health)
  routers/                auth, quiz, session, progress, notebook, notice, billing,
                          solutions, feedback, test_plans, admin_users, motivation, llm, broadcast
  services/               pdf_layout_parser, pdf_importer_service, chapter_tagger, jee_syllabus,
                          progress_service, stats_store, analytics_service, billing_service,
                          response_sheet_service, pdf_compress, email_service, broadcast_service, error_reasons ...
  crud/                   database reads / writes (scoring in crud/session.py)
  models/all_models.py    tables
  schemas/                request / response models
  utils/                  security, password_policy
  alembic/versions/       migrations 0001-0023
  test_*.py               test scripts (see Tests)
frontend/
  src/pages/              LoginScreen, StudentPage, AdminPage
  src/components/         Quiz (exam screen, results), Student, Progress, Practice, Admin,
                          Billing, Notice, Feedback, OCR, Common (Tour, PasswordCheck ...)
  src/services/           API clients, attemptStorage, examOrder, importPresets, demoTest, passwordPolicy
  public/                 PWA files and policy pages
docs/                     API, architecture, deployment, launch plan, load tests, PDF format guide
tools/e2e/                Playwright rehearsal of the launch checklist
```

---

## 9. Running it locally

You need Python 3.11, Node.js 18+ and PostgreSQL 16+.

1. Create a database and user in Postgres.
2. Backend:
   ```bash
   cd backend
   ```
   ```bash
   python3.11 -m venv .venv
   ```
   ```bash
   source .venv/bin/activate
   ```
   ```bash
   pip install -r requirements.txt
   ```
3. Set `DATABASE_URL` (e.g. `postgresql+asyncpg://user:password@localhost/dbname`) and `SECRET_KEY` in `backend/.env`.
4. Create the tables and the demo users:
   ```bash
   alembic upgrade head
   ```
   ```bash
   python seed.py
   ```
   Optional JEE demo data (local only): `python seed_jee_demo.py`.
5. Start the API (docs at http://localhost:8000/docs):
   ```bash
   uvicorn main:app --port 8000
   ```
6. In a second terminal, start the frontend (http://localhost:5173):
   ```bash
   cd frontend
   ```
   ```bash
   npm ci
   ```
   ```bash
   VITE_BACKEND_URL=http://localhost:8000 npm run dev
   ```

Without email keys, the password-reset code is printed in the backend terminal (outside production).

---

## 10. Environment variables

Set these in the Render / Vercel dashboards (or `backend/.env` locally). **Never commit real values.**

### Backend
| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Postgres connection (`postgresql+asyncpg://…`; use the pooler URL on Neon) |
| `SECRET_KEY` | JWT signing secret (long and random) |
| `FRONTEND_URL` | Allowed CORS origin(s) |
| `ENVIRONMENT` | `production` on the live server |
| `ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS` | JWT settings (defaults in `render.yaml`) |
| `GOOGLE_CLIENT_ID` | Google sign-in (Web client ID). Unset = button hidden |
| `BREVO_API_KEY`, `BREVO_SENDER_EMAIL`, `BREVO_SENDER_NAME` | Email (codes, reminders, receipts, emails to students) |
| `EMAIL_DAILY_LIMIT` | Optional: most emails to students per day (default 280) |
| `RESEND_API_KEY`, `SMTP_*`, `EMAIL_FROM`, `OTP_EXPIRE_MINUTES` | Optional email fallbacks and code lifetime |
| `CLOUDINARY_URL` | Image storage; without it, images stay in the database |
| `OPENROUTER_API_KEY` | Optional AI (chapter tagging, explanations) |
| `OPENROUTER_MODEL`, `OPENROUTER_TAG_MODEL`, `OPENROUTER_VISION_MODEL` | Optional model choices |
| `STREAK_TIMEZONE` | When a streak day starts (default `Asia/Kolkata`) |
| `PAYMENTS_ENABLED` | `true` turns on the trial and plans |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | Razorpay |
| `PASS_MAIN_PAISE`, `PASS_ADVANCED_PAISE`, `PASS_DAYS`, `TRIAL_DAYS` | Optional prices / lengths (9900, 19900, 30, 7) |

### Frontend
| Variable | Purpose |
|---|---|
| `VITE_BACKEND_URL` | Backend URL. Redeploy after changing it |

Google sign-in: in Google Cloud, add every frontend URL students use to **Authorised JavaScript origins**, and publish the app.

---

## 11. Deployment

- **Backend on Render** (web service):
  - root dir `backend`;
  - build: `pip install -r requirements.txt`;
  - start: `alembic upgrade head && uvicorn main:app --host 0.0.0.0 --port $PORT`;
  - health check: `/health`.
- **Frontend on Vercel**: root dir `frontend`, with `VITE_BACKEND_URL` set. `vercel.json` handles page refresh on deep links.
- **Database**: Neon Postgres in the same region as the backend.
- Merging to `main` deploys both automatically.
- Also included:
  - `docker-compose.yml` and Dockerfiles;
  - `railway.json`;
  - `render.yaml`, an older template; the live service was set up by hand.

More: [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

---

## 12. Tests

Tests are plain scripts, not pytest. Run all of them from `backend/` (each runs in its own process, with a table at the end):

```bash
pip install -r requirements-dev.txt
```
```bash
python run_tests.py
```

- Most tests use SQLite in memory.
- 9 scripts need a **local** Postgres in `DATABASE_URL` (with `alembic upgrade head` and `python seed.py` run on it). The runner skips them for any other host.
- 2 scripts also need the API running on `localhost:8000`; without it they print SKIPPED.
- Result on 14 Dec 2026, on a local database set up as in CI: **48 passed, 0 failed**. Frontend: 41 Vitest tests.
- `COVERAGE=1 python run_tests.py` also measures coverage.

**Frontend** unit and component tests (Vitest + React Testing Library) cover the password rules, subject order, saved answers, demo grading and the exam-screen rules. In `frontend/`:

```bash
npm test
```

- **CI** (GitHub Actions) runs lint (ruff, ESLint), the backend tests with coverage on Postgres 16, a migration up / down / up check, the frontend tests and build, and a dependency audit that fails on serious advisories. Details: [`docs/testing.md`](docs/testing.md).

**End-to-end rehearsal** (Playwright, against a local copy) covers:

- sign-up, wrong password, password reset;
- PDF import;
- notice and solution PDF;
- test with reload and resume, then submit, result, response sheet;
- progress, notebook;
- 3 students submitting at the same moment (checks ranks);
- admin delete.

```bash
node tools/e2e/phase7_rehearsal.js
```

Use `PHONE=1` for phone size. Both sizes pass 15/15, against the dev server and the production build. `E2E_CSP=1` also enforces the Content-Security-Policy and fails if anything is blocked.

---

## 13. Performance

Load tests are in [`docs/load-testing/`](docs/load-testing/).

- **Lab ladder, 7 Dec 2026** ([`results`](docs/load-testing/results/2026-12-07/README.md); API on one CPU core, 75-question paper):
  - 250 students writing a test: p95 81 ms, submit p95 0.56 s, 0 errors;
  - 500 students: 0 errors, but the core is full (p95 about 3 s);
  - ranks were correct at every level;
  - log-in is limited by bcrypt to about 4 per second per core, so students should log in a few minutes before a big test.
  - Render Free has 0.1 CPU and Starter has 0.5, so the live numbers are lower.
- Moving the server to Singapore cut the median response from 753 ms to 143 ms.
- Moving pictures to Cloudinary cut a paper from 2.7 MB to about 90 KB.
- Progress pages read saved stats: My Progress went from 18 s to 0.5 s for 2,000 students × 10 tests.
- Ranks are recomputed with one SQL statement per submit, with a lock per test.

---

## 14. Known limitations

- **Scanned PDFs can't be imported.** Use a digital PDF, or OCR from photos.
- **The login limit is kept in memory** (one backend process). It resets when the server restarts.
- **The Content-Security-Policy runs in report-only mode** until live reports have been checked; see [`docs/security.md`](docs/security.md).
- **AI is optional.** Without an OpenRouter key, chapters come from keyword matching, and image-only questions need a manual chapter.
- **Questions stored as pictures** (maths or figures) can't be edited as text.
- **On the free Render plan** the server may sleep. The live service is kept awake by a cron job; Render Starter is planned once there are about 20 active students.
- **Vercel Hobby** is for non-commercial use, so the frontend should move to Vercel Pro before charging.

---

## 15. More documentation

- [`docs/API.md`](docs/API.md): API endpoints
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): how the parts fit together
- [`docs/DATABASE.md`](docs/DATABASE.md): tables, rules the database enforces, indexes, migrations
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md): deploy steps
- [`docs/LAUNCH_PLAN.md`](docs/LAUNCH_PLAN.md): launch checklist (phases 1–8)
- [`docs/pdf-format/PDF_FORMAT_GUIDE.md`](docs/pdf-format/PDF_FORMAT_GUIDE.md): how to prepare a paper PDF
- [`docs/testing.md`](docs/testing.md): how to run the tests, what they cover, CI
- [`docs/security.md`](docs/security.md): protections in place and known limitations ([`SECURITY.md`](SECURITY.md) for reporting)
- [`CONTRIBUTING.md`](CONTRIBUTING.md): how to work on the code safely
- [`CHANGELOG.md`](CHANGELOG.md): change history

---

## 16. Contributors

| Name | GitHub | Email |
|---|---|---|
| Ayush Kumar | [@ayushkumar9122006](https://github.com/ayushkumar9122006) | ayushkumar9122006@gmail.com |
| Akshat Agrawal | [@Akshat2401MM02](https://github.com/Akshat2401MM02) | akshat.agrawal10301knp@gmail.com |

---

## License

No license: all rights reserved. Without a license, the code may not be copied, changed or reused without the owner's permission.
