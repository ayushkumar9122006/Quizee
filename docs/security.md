# Security notes

This is a review of the code in this repository (Dec 2026), not a certification.

## What is in place

| Area | How |
|---|---|
| Passwords | bcrypt (passlib), run in a worker thread. New passwords must have 8+ characters with a letter and a number, must not be a common password, and must not be close to the user's name or email (`utils/password_policy.py`; the app shows the same rules while typing). |
| Password guessing | After 10 wrong passwords for one email within 10 minutes, login returns 429 until the window passes (`utils/login_limit.py`). Unknown emails take as long as real ones (dummy bcrypt check). |
| Sessions | JWT access tokens (30 min by default) and refresh tokens (7 days by default) stored in the database and revoked on logout. Production refuses to start without a real `SECRET_KEY`. |
| Password reset | 6-digit code from `secrets`, stored hashed; it expires, allows 5 tries, and has a 60 s cooldown. The same reply is given whether or not the email exists. |
| Roles | Every admin route depends on `require_admin`. Student routes check ownership (attempts, reports, reasons, receipts, notebook, practice). Admins cannot sign up publicly; Google sign-in never creates admins. |
| Answer keys | Students get a stripped copy of the test. Keys, explanations and solutions unlock only after they submit. Scoring happens only on the server, and a repeated submit changes nothing. |
| Payments | Checkout is verified with HMAC-SHA256. The webhook checks `X-Razorpay-Signature`, and days are added once per order. |
| Uploads | Size limits: PDF import 50 MB, solution PDF 40 MB (compressed to 15 MB), test plan 10 MB, solution picture 3 MB. Control characters are stripped from imported text. |
| CORS | A fixed list of origins (`FRONTEND_URL` + localhost), not `*`. |
| Frontend headers | `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin` and `X-Frame-Options: DENY` (in `frontend/vercel.json`). Vercel adds HSTS. |
| Secrets | Kept only in the Render / Vercel dashboards. The repository and its full Git history were scanned for API keys, database URLs and private keys (Dec 2026): none found. |
| Dependencies | `pip-audit` / `npm audit` run in CI (`dependency-checks.yml`). |

## Known limitations

- **Tokens live in `localStorage`**, so an XSS bug could read them. React escapes output, and no user content is rendered as raw HTML; moving to httpOnly cookies would change the auth contract.
- **The login limit is kept in memory** in one backend process. It resets on restart, and with several processes each one counts separately.
- **Someone who knows a student's email can lock that student's login for 10 minutes** by entering wrong passwords. "Forgot password" still works, and clears the count once a new password is set.
- **Sign-up says when an email is already registered.** This was chosen on purpose, to help students who forget they have an account.
- **Open advisories in FastAPI 0.111 / Starlette 0.37 and python-jose 3.3.** Upgrading them is planned as a separate, tested step. The smaller fixes (python-multipart, Pillow, python-dotenv, axios) are done.
- **No Content-Security-Policy yet.** It needs testing against Google sign-in, Cloudinary images and the PWA.

Reporting a problem: see [`SECURITY.md`](../SECURITY.md).
