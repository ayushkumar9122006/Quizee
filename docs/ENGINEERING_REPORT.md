# Engineering report: production-readiness upgrade (7 Dec 2026)

Branch `claude/lucid-heisenberg-ga0y1t`, started from `main` at `bce169b`. Everything below was run on a local copy
(cloud container, 4 CPU, 15 GB RAM, Postgres 16). **Nothing was run against production.**

## 1. Scores (honest, 0–10)

| Area | Before | After | Why it is not higher |
|---|---|---|---|
| Correctness / bugs | 7.5 | 9.0 | 5 real bugs found and fixed (2 serious under load); more may hide in screens without unit tests |
| Concurrency and scale | 7.0 | 8.5 | Ranks correct at 500 simultaneous submits; log-in is CPU-bound (≈3.8 per s per core); one process |
| Security | 7.5 | 8.5 | CSP is report-only until live reports are checked; tokens in localStorage (cookies would break iPhone); login limit in memory |
| Dependencies | 6.0 | 9.0 | All runtime advisories fixed; Vite 5 dev-server advisory left (dev only) |
| Database | 7.5 | 9.0 | All FKs indexed, migrations reversible and checked in CI; model ↔ migration naming drift remains (harmless) |
| Backend tests | 8.0 | 8.5 | 44 scripts, 79 % line coverage; `routers/session.py` 37 %, `routers/quiz.py` 47 % |
| Frontend tests | 3.0 | 6.5 | 27 unit / component tests on the risky logic; 6.5 % of lines; other screens only via the browser rehearsal |
| CI / CD | 7.0 | 9.0 | Lint, tests, coverage, migration cycle, strict audit; not yet run on GitHub for this branch |
| Documentation | 8.0 | 9.0 | Database, API (generated), contributing, testing, security, load results |
| **Overall** | **7.2** | **8.7** | |

**Not 9–9.5 yet, and what would get there:**

1. Switch the CSP to enforcing after one or two weeks of live reports.
2. Move to Render Starter (0.5 CPU) and run 2 processes before 500-student exams, with the login limit in the database.
3. Add component tests for the result page, progress and admin import screens (frontend coverage to about 40 %).
4. Upgrade to Vite 8.

## 2. What changed

**Bugs fixed**

| # | Bug | Found by | Effect before |
|---|---|---|---|
| 1 | Simultaneous first **Start** on a new test made several sessions | load test | Every later Start → **500**, ranks split. `test_concurrent_start.py` fails on old code |
| 2 | Log-in held a DB connection while waiting for bcrypt | load test | 28.5 % of log-ins → **500** at 500 log-ins / minute |
| 3 | `uid` not imported in the admin question editor | ESLint | **"+ Add Q" did nothing** in the manual quiz editor |
| 4 | 7 chapters listed twice in the keyword table | ruff | Their first keyword lists were ignored by chapter tagging |
| 5 | Saved answer order remap moved the default position too | new unit test | Test could open on question 2 instead of 1 |

**Platform**

- FastAPI 0.165, Starlette 1.10, Pydantic 2.14, uvicorn 0.55. `email-validator` is pinned, because the new FastAPI no longer brings it and the server would not start without it.
- python-jose → PyJWT 2.15 (old tokens still valid; checked).
- Migration 0021: 14 indexes only.
- CSP (report-only), Permissions-Policy and the `/csp-report` endpoint.

**Tests / CI**

- Vitest + React Testing Library (27 tests).
- ruff + ESLint.
- Coverage on both sides.
- Migration up / down / up check.
- Strict dependency audit.
- Enforced-CSP browser rehearsal.
- Load-test ladder with a rank checker.

**Docs:** `DATABASE.md`, `CONTRIBUTING.md`, the complete endpoint list in `API.md`, and updated testing / security / README / architecture docs.

## 3. Compatibility (what the live app will notice)

- **Students:** nothing changes, except "Start" no longer breaks when many students start a new test at once. Logged-in students stay logged in.
- **API:** no endpoint changed. One new public endpoint, `POST /csp-report` (logs only; size and rate limited).
- **Database:** migration 0021 adds indexes on deploy. It takes milliseconds at the current size and does not touch any data.
- **Render:** same build and start command. `requirements.txt` changed, so the first deploy installs the new packages.
- **Vercel:** two new headers. The CSP is report-only, so it cannot block anything.

## 4. Test results (final run, same setup as CI: empty database → migrations up / down / up → seed → API)

| Check | Result |
|---|---|
| Backend scripts (`run_tests.py`, with coverage) | **44 / 44 passed**, 79 % line coverage |
| Backend lint (ruff) | pass |
| Frontend lint (ESLint) | 0 errors (8 unused-variable warnings) |
| Frontend tests (Vitest) | 27 / 27 |
| Frontend build | pass |
| `npm audit` (packages sent to students) | 0 |
| `pip-audit` (backend) | 0 known advisories |
| Browser rehearsal, desktop + phone | **15 / 15** each |
| Browser rehearsal with the CSP **enforced**, desktop + phone | 16 / 16 each (no blocked request) |

## 5. Load test (lab, one CPU core for the API)

Full table: `docs/load-testing/results/2026-12-07/README.md`.

- **250 students:** exam traffic p95 81 ms; submit p95 0.56 s; 0 errors.
- **500 students:** 0 errors, but the core is full (exam p95 3.1 s, submit p95 2.9 s).
- **Ranks correct at every level.**
- **Log-ins:** about 3.8 per second per core.

These numbers are from a lab machine. Render free has 0.1 CPU and Starter 0.5, so divide accordingly.

## 6. Regression report

Final run after the last code change, on a fresh database prepared the same way as CI:

- The 42 scripts that passed before the upgrade still pass. 2 new ones were added (`csp_report`, `concurrent_start`), so 44 / 44 pass.
- The browser rehearsal passes 15 / 15 on desktop and phone, the same as before the upgrade.
- No test was removed, skipped or loosened to make anything pass.
- Old login tokens (made with python-jose) are accepted by the new code, and edited (tampered) tokens are rejected.
- Not tested here, so check after deploy:
  - Google sign-in (no client id locally);
  - Razorpay checkout (no test keys);
  - real e-mail sending;
  - the CSP reports from real phones (look for `CSP report` lines in the Render log).
