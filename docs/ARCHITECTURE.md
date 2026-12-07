# QuiZee: architecture

This describes the code as it is in this repository. The database tables are defined in
`backend/models/all_models.py`, and the HTTP routes are listed in `docs/API.md` and on the backend's `/docs` page.

## System overview

![QuiZee architecture](diagrams/architecture.png)

![How a test flows](diagrams/test-workflow.png)

```mermaid
flowchart LR
  subgraph Browser["Browser or installed PWA (phone / laptop)"]
    UI["React 18 + Vite<br/>student and admin screens"]
    LS[("localStorage<br/>login tokens, answers on device")]
    SW["Service worker<br/>app shell cache"]
  end

  subgraph Vercel["Vercel"]
    Static["Static build (index.html + /assets)"]
  end

  subgraph Render["Render web service (Singapore)"]
    API["FastAPI (uvicorn, 1 process)<br/>13 routers, ~96 routes"]
    Worker["Worker threads<br/>PDF parsing, PDF compression, bcrypt"]
    BG["Background tasks<br/>stats backfill, image upload"]
  end

  DB[("Neon PostgreSQL<br/>22 tables, Alembic 0001-0021")]
  CDN["Cloudinary<br/>question images"]
  Mail["Brevo<br/>OTP, reminders, receipts"]
  Google["Google Identity<br/>sign-in ID tokens"]
  AI["OpenRouter (optional)<br/>chapter tags, explanations"]
  Pay["Razorpay (off until keys are set)<br/>orders, webhook"]

  UI -- "HTTPS REST + JSON (axios, JWT)" --> API
  Static --> UI
  UI --- LS
  UI --- SW
  API --> DB
  API --- Worker
  API --- BG
  BG --> CDN
  API --> Mail
  API --> Google
  API --> AI
  API --> Pay
  Pay -- "webhook (signed)" --> API
```

- **No WebSockets.** Live parts (leaderboard, notice count) use polling, e.g. the unread-notice count every 30 s.
- **One backend process.** The login limit (`utils/login_limit.py`) and some short caches live in memory. With several processes each one would keep its own copy.
- **Long jobs leave the request thread**:
  - PDF parsing and compression run in worker threads, so `/health` keeps answering;
  - images move to Cloudinary in a background task after import;
  - saved progress stats are rebuilt by a startup backfill.
- **The frontend is split into three files**: the login screen, the student pages and the admin pages (lazy-loaded), so students never download the admin tools.

## Backend layout

| Layer | Folder | What lives there |
|---|---|---|
| HTTP | `routers/` | auth, quiz, session, progress, notebook, motivation, notice, billing, feedback, test_plans, solutions, admin_users, llm |
| Rules | `services/` | PDF import (`pdf_layout_parser`, `pdf_importer_service`), chapter tagging, progress + saved stats, analytics, billing, response sheet / receipt PDFs, email, error reasons |
| Data access | `crud/` | users, quizzes, sessions; **scoring is in `crud/session.py` (`evaluate_answer`, `submit_attempt`)** |
| Models | `models/all_models.py` | SQLAlchemy tables |
| Schemas | `schemas/` | Pydantic request / response models (keys stripped for students) |
| Utils | `utils/` | JWT + bcrypt, dependencies (`get_current_user`, `require_admin`), password rules, login limit |
| Migrations | `alembic/versions/` | 0001-0021, run on every deploy (`alembic upgrade head`) |

## Database tables (22)

| Area | Tables |
|---|---|
| Accounts | users, refresh_tokens, password_reset_otps |
| Tests | quizzes, questions, options, explanations |
| Attempts | quiz_sessions, attempts, answers, leaderboard |
| Saved stats | attempt_stats, quiz_stats |
| Practice | mistake_items, mistake_reviews, practice_sets, practice_answers |
| Communication | notices, notice_reads, feedback, test_plans |
| Billing | payments |

---

## OCR Pipeline

```
Admin uploads image
        │
        ▼
ImageCropper (canvas crop — browser, no network)
        │
        ▼
Admin chooses modes:
  Question mode: Text | Image
  Option  mode: Text | Image
        │
  ┌─────┴──────┐
  │            │
  ▼            ▼
Text mode    Image mode
Tesseract.js  Store dataUrl
(local OCR)   directly
  │
  ▼
Raw text string
  │
  ▼ (only for Text mode)
Auto-detect option labels (A)(B)(C)(D)
Crop each option region
  │
  ├── Text mode: Tesseract OCR each crop → fill text fields
  └── Image mode: store crop dataUrl → show as thumbnail
        │
        ▼
Admin reviews extracted content
Edits if needed → Save & Publish
```

---

## Test Flow

```
Admin publishes a test with an availability window
        │
Student opens it from Home (POST /quizzes/{id}/start-attempt)
        │ server creates/reuses the quiz session and the student's attempt,
        │ returns questions (no answer keys) + any autosaved answers
        ▼
Fullscreen test page
        │ answers kept locally and autosaved (PUT /sessions/{id}/autosave, ~30 s)
        │ leaving the test for 2 s or more = tab switch (count kept on the server); resume works on any device
        ▼
Submit (POST /sessions/{id}/submit) — or auto-submit at the deadline
        │ server-side deadline (+90 s grace, else last autosave is scored)
        │ scores, ranks, updates leaderboard, files mistakes into the notebook
        ▼
Report: rank, percentile, subject ranks, chapter mistakes, time strategy
        │
My Progress / Students & Progress update across tests
```

---

## Tech stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 18, Vite 5, axios, Recharts, lucide-react, Tesseract.js (admin OCR) |
| Backend | Python 3.11, FastAPI 0.165, SQLAlchemy 2.0 async + asyncpg, Alembic, Pydantic v2 |
| Database | PostgreSQL (Neon, Postgres 17 in production; 16 locally and in CI) |
| Auth | JWT (PyJWT), bcrypt (passlib), Google ID tokens |
| PDF | PyMuPDF (import, crops, compression, response sheets, receipts) |
| Offline / mobile | Installable PWA, service worker, fullscreen test mode, screen wake lock |
| External | Cloudinary, Brevo, Google Identity, OpenRouter (optional), Razorpay |
| Hosting | Render (backend), Vercel (frontend), Neon (database) |
| CI | GitHub Actions: backend tests on Postgres 16, frontend build, dependency audit |
