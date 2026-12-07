# Contributing to QuiZee

QuiZee is a private project (all rights reserved; no licence). These notes are for anyone the owner asks to work on it.

## Ground rules

- **Never break the live app.** Students write timed tests on it. Scoring, timers, autosave, ranks and payments
  change only with a written reason, a test, and the owner's OK.
- **Never use production data or secrets.** Work on a local database. Keys live only in Render / Vercel.
- **Work on a branch**, open a pull request to `main`. Render and Vercel deploy from `main`.
- **Never delete or skip a failing test to make CI green.** Fix the cause, or explain why the test is wrong.

## Set up

See the README ("Run it locally"). In short: Postgres 16, Python 3.11, Node 20.

```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
python seed.py
uvicorn main:app --port 8000
```

```bash
cd frontend
npm ci
VITE_BACKEND_URL=http://localhost:8000 npm run dev
```

## Before you open a pull request

Backend (in `backend/`):

```bash
ruff check .
python run_tests.py
```

Frontend (in `frontend/`):

```bash
npm run lint
npm test
npm run build
```

For a change to a screen a student uses, also run the browser rehearsal (see `docs/testing.md`), on desktop and
with `PHONE=1`.

## Database changes

- Add a new Alembic migration; never edit an old one. Give it a working `downgrade()`.
- Only add (tables, nullable columns or columns with a default, indexes). Do not rename or drop a column the
  live app still reads.
- Keep `models/all_models.py` in step with the migration.
- Check `alembic upgrade head`, `alembic downgrade base`, `alembic upgrade head` on an empty local database (CI does this too).
- See `docs/DATABASE.md`.

## Style

- Backend: FastAPI routers in `routers/`, logic in `services/` and `crud/`, Pydantic schemas in `schemas/`.
  Slow CPU work (bcrypt, PDF parsing) runs in a worker thread so the API keeps answering.
- Frontend: React function components; API calls go through `src/services/`.
- Messages shown to students use short, plain English.
- New behaviour gets a test: a `backend/test_<name>.py` script (exit 0 = pass, 77 = skip) or a Vitest file next to the code.

## Security

Report security problems privately (see `SECURITY.md`), not in a public issue.
