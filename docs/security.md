# Security notes

This is a review of the code in this repository (Dec 2026), not a certification.

## What is in place

| Area | How |
|---|---|
| Passwords | bcrypt (passlib), run in a worker thread. New passwords must have 8+ characters with a letter and a number, must not be a common password, and must not be close to the user's name or email (`utils/password_policy.py`; the app shows the same rules while typing). |
| Password guessing | After 10 wrong passwords for one email within 10 minutes, login returns 429 until the window passes (`utils/login_limit.py`). Unknown emails take as long as real ones (dummy bcrypt check). |
| Sessions | JWT (PyJWT, HS256) access tokens (30 min by default) and refresh tokens (7 days by default) stored in the database and revoked on logout. Production refuses to start without a real `SECRET_KEY`. |
| Password reset | 6-digit code from `secrets`, stored hashed; it expires, allows 5 tries, and has a 60 s cooldown. The same reply is given whether or not the email exists. |
| Roles | Every admin route depends on `require_admin`. Student routes check ownership (attempts, reports, reasons, receipts, notebook, practice). Admins cannot sign up publicly; Google sign-in never creates admins. |
| Answer keys | Students get a stripped copy of the test. Keys, explanations and solutions unlock only after they submit. Scoring happens only on the server, and a repeated submit changes nothing. |
| Payments | Checkout is verified with HMAC-SHA256. The webhook checks `X-Razorpay-Signature`, and days are added once per order. |
| Uploads | Size limits: PDF import 50 MB, solution PDF 40 MB (compressed to 15 MB), test plan 10 MB, solution picture 3 MB. Control characters are stripped from imported text. |
| CORS | A fixed list of origins (`FRONTEND_URL` + localhost), not `*`. |
| Frontend headers | `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`, `Permissions-Policy` (camera only for the app itself, for the admin photo tool) and a **Content-Security-Policy in report-only mode** (all in `frontend/vercel.json`). Vercel adds HSTS. |
| Content-Security-Policy | Scripts only from the site, Google sign-in, Razorpay and jsDelivr (OCR worker); no inline scripts or `eval`; API calls only to the Render backend; no `<object>`; the site cannot be framed. It runs as **Report-Only**: nothing is blocked yet, and browsers send what *would* be blocked to `POST /csp-report`, which logs one line per report (at most 100 per 10 minutes). The full browser rehearsal passes with the policy **enforced** (`E2E_CSP=1`, desktop and phone). |
| Secrets | Kept only in the Render / Vercel dashboards. The repository and its full Git history were scanned for API keys, database URLs and private keys (Dec 2026): none found. |
| Dependencies | FastAPI 0.165 / Starlette 1.10 / Pydantic 2.14 / PyJWT 2.15 (python-jose removed). CI fails on any backend advisory and on high / critical advisories in frontend packages sent to students (`dependency-checks.yml`). |

## Known limitations

- **Tokens live in `localStorage`**, so an XSS bug could read them. React escapes output, no user content is rendered as raw HTML, and the Content-Security-Policy limits where scripts can come from. httpOnly cookies are not used on purpose: the app (`vercel.app`) and the API (`onrender.com`) are different sites, so the cookie would be third-party and Safari on iPhone blocks those. Revisit if both move under one domain (`app.` + `api.`).
- **The login limit is kept in memory** in one backend process. It resets on restart, and with several processes each one counts separately.
- **Someone who knows a student's email can lock that student's login for 10 minutes** by entering wrong passwords. "Forgot password" still works, and clears the count once a new password is set.
- **Sign-up says when an email is already registered.** This was chosen on purpose, to help students who forget they have an account.
- **The Content-Security-Policy is report-only.** Switch it to enforcing (rename the header to `Content-Security-Policy` in `frontend/vercel.json`) after a week or two of live use with no unexpected `CSP report` lines in the Render log. Google sign-in and Razorpay checkout could not be tried locally (no client id / test keys), so check those reports first. If the backend URL changes, update `connect-src` and `report-uri`.
- **Dev-only advisories in Vite 5 / esbuild** (local dev server only; not in what students download). Fix = Vite 8 upgrade, planned separately.

Reporting a problem: see [`SECURITY.md`](../SECURITY.md).
