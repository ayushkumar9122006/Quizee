# QuiZee (QuizForge) — notes for Claude

Read this first in every new session. It holds the project state, how it is deployed and how
the owner likes to work. Update the "Current state" and "Next work" sections when they change.

## How the owner works
- Keep answers short and simple; give clear step-by-step instructions.
- Commands for the owner's Mac (zsh): never put `#` comments inside commands, one command per block.
- Never ask for, print or commit secrets (keys, DB URLs with passwords). They live only in Render / Vercel env settings.
- Changes are delivered as `git format-patch` files; the owner applies them with `git am file.patch`,
  pushes, opens a PR and merges to `main`. Render and Vercel deploy from `main`.
- Don't push to GitHub unless the owner asks.
- Owner's Mac: Apple Silicon, Homebrew. System Python is 3.14 (too new); use `python3.11` for the backend venv.

## Stack
- Backend: FastAPI, async SQLAlchemy + asyncpg, Alembic (migrations 0001–0024), Pydantic v2, JWT + bcrypt. Python 3.11.
- Frontend: React 18 + Vite, PWA (service worker), axios, recharts. Main code in `frontend/src`.
- PDF import: layout-aware parser (`backend/services/pdf_layout_parser.py`, `pdf_importer_service.py`); maths kept as image crops;
  sections read from paper banners; works on digital PDFs only (scanned PDFs return 0 questions).
  Runs in a worker thread (keeps /health answering on the small Render plan); crops use JPEG when much smaller;
  "Extract Questions" is a background job (12 Dec 2026, services/import_jobs.py): POST /quizzes/import/analyze-pdf/start →
  job id, page polls GET /quizzes/import/jobs/{id} every 3 s (up to 30 min, shows "Still reading: x min"); in memory, one
  running PDF per admin, max 2 on the server, finished kept 15 min; old /import/analyze-pdf kept (page falls back to it on
  404/405). Before: one request with a 5-min browser limit → "server took too long" on the free plan. A 1.15 MB / 75-question
  solutions paper: ~7 s CPU; at 0.1 CPU 90–110 s; test_import_jobs.py; crops reuse the page drawing list
  (pdf_layout_parser._page_drawing, last page only): ~18 % faster, output byte-identical (owner's B_Tech_4th_Apr_2026_Shift1
  paper: 75/75, 0 review, 75 solutions + chapters; 91 s at 0.1 CPU);
  MuPDF image cache trimmed as it goes (21 MB image-heavy paper: peak ~190 MB, reply ~8 MB).
- Images: Cloudinary (moved in a background task after import). `backend/migrate_images_to_cloudinary.py` moves any base64 images left in the DB.
- Email OTP: Brevo. Google sign-in: `GOOGLE_CLIENT_ID` on the backend only (`/auth/google`, `/auth/google/config`).

## Production (as of 1 Dec 2026)
- Frontend: Vercel project `quizee`, main URL https://quizee-family.vercel.app.
  Env: `VITE_BACKEND_URL` (type Config, not Secret) = backend URL. Redeploy after changing it.
- Backend: Render web service `quizee-backend-sg`, region **Singapore**, https://quizee-backend-sg.onrender.com.
  Root dir `backend`, build `pip install -r requirements.txt`,
  start `alembic upgrade head && uvicorn main:app --host 0.0.0.0 --port $PORT`, health check `/health`.
  Plan: Free (0.1 CPU), kept awake by an external cron job pinging it (owner, Dec 2026). Owner moves to Starter
  ($7, 0.5 CPU) once there are about 20 active students.
  `render.yaml` in the repo is the old template (Oregon); the live service was created by hand.
- Database: Neon project in **AWS Singapore**, Postgres 17, database `Quizee-db`, branch `production`. Backend uses the pooler URL.
- Old US services (Render Oregon `quizforge-backend`, Neon us-east-2) are kept briefly as backup, then deleted.
- Google OAuth: authorized JavaScript origins must include every frontend URL students use.
- Backend env var names (values only in Render): DATABASE_URL, SECRET_KEY, FRONTEND_URL, ENVIRONMENT, GOOGLE_CLIENT_ID,
  BREVO_API_KEY, BREVO_SENDER_EMAIL, BREVO_SENDER_NAME, CLOUDINARY_URL, OPENROUTER_API_KEY (optional), OPENROUTER_TAG_MODEL
  (optional, model for chapter tagging), OPENROUTER_VISION_MODEL (optional, model that reads image-only questions),
  EMAIL_DAILY_LIMIT (optional, default 280: Brevo free plan = 300 emails a day), plus the defaults in render.yaml.
- Payments (Phase 5, off until set): PAYMENTS_ENABLED=true, RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET, RAZORPAY_WEBHOOK_SECRET;
  optional PASS_MAIN_PAISE (9900), PASS_ADVANCED_PAISE (19900), PASS_DAYS (30), TRIAL_DAYS (7). Razorpay webhook URL: <backend>/billing/webhook
  (events payment.captured, order.paid, payment.failed).

## Local development
- Postgres 16 locally, then: `cd backend && python3.11 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`
- `alembic upgrade head`, `python seed.py` (demo users), optional `python seed_jee_demo.py` (JEE demo data, local only).
- `uvicorn main:app --port 8000`; frontend: `cd frontend && npm ci && VITE_BACKEND_URL=http://localhost:8000 npm run dev`.
- Tests are scripts, not pytest: `python test_<name>.py` in `backend/` (most use SQLite in memory; some need DATABASE_URL to a
  seeded Postgres; `test_brevo_email.py` needs `BREVO_TEST_STUDENT` set to a seeded student). Some scripts hang after printing
  "PASSED" — judge by the output.

## Load testing (Dec 2026) — see docs/load-testing/
- 1 CPU core ≈ 50 req/s ≈ 1,000 students writing a test at once; free Render (0.1 CPU) ≈ 100.
- Fixed: rank recompute on submit (now set-based SQL + per-session advisory lock); bcrypt runs in a thread.
- Live: moving to Singapore cut median 753 ms → 143 ms; moving paper images to Cloudinary cut paper size 2.7 MB → ~90 KB.
- Fixed in Phase 2: progress pages used to recompute from all raw answers (5–73 s); they now read saved stats.

## Current state and next work
The full plan with tick boxes is in docs/LAUNCH_PLAN.md (phases 1–7). Summary:
Status (2 Dec 2026): Phase 1 done and phone-tested (owner still to do 1.9 demo accounts, 1.13 Render Starter).
Tab-switch rule: away ≥ 2 s counts, except screen off: still fullscreen on return, or Idle Detection "locked".
Diagnostics: tap the QuiZee logo 5 times → "Log" button on the test screen.
Phase 2 code done (2.1, 2.2): saved stats in `attempt_stats` / `quiz_stats` (services/stats_store.py), written on
submit, rebuilt on demand and by a startup backfill; invalidate_quiz() on key/chapter/question edits. Admin student
list is paged (50) with server search. Bench (2,000 students × 10 tests, local Postgres): My Progress 18 s → 0.5 s,
badges 17 s → 0.6 s, most improved 229 s → 0.5 s, report 1.5 s → 0.06 s, batch ~1.3 s then cached 2 min.
`test_progress_stats.py` checks the saved numbers equal the old raw-answer numbers. Next: 2.3 load test (owner).
Phase 4 pages written (about/contact/pricing/refund/disclaimer + new terms/privacy in frontend/public; generated from
one template). Name "Ayush Kumar" and support email filled (Dec 2026); phone / address / city left out at the
owner's choice (add them to contact.html / about.html if Razorpay asks).
Phase 5 code done (services/billing_service.py, routers/billing.py, migration 0016, test_billing.py): trial starts on the
first check after payments are switched on; start-attempt returns 402 for NEW tests without access (resume always allowed);
verify checks the HMAC signature; webhook + verify add days once per order; admin "Subscribers" screen + free days;
"2 days left" email once; receipt email. Not tested with real Razorpay keys yet (needs KYC, 5.1).
Student "Subscription" screen (home button → components/Billing/Subscription.jsx): status, both plans with Buy buttons
("Available soon" while payments are off), how it works, own payments (GET /billing/payments) with "Download bill" PDF for paid passes (GET /billing/payments/{id}/receipt,
services/billing_receipt.py: receipt no. QZ-date-id, no GST (owner not GST-registered), no address). Goes live when Render has
PAYMENTS_ENABLED=true + RAZORPAY_KEY_ID + RAZORPAY_KEY_SECRET + RAZORPAY_WEBHOOK_SECRET.
Plan tags (12 Dec 2026, owner): a new student is "Free" (own date users.trial_until, migration 0022; plan dates stay empty, so
the trial no longer looks like Main + Advanced); buying sets the JEE Main / JEE Main + Advanced tag; admin "Change plan" on
Subscribers (POST /billing/set-plan {user_id, plan free|main|advanced, days}) sets any tag: same tag adds days after the end,
another tag ends the old plan now. Admin days are "Given by admin", not "Paid" (paid = a real Razorpay payment).
billing_service.current_plan / set_plan; /billing/grant kept (wraps set_plan). 0022 moves old trial dates (no paid/granted
payment) into trial_until.
Two plans: "main" (₹99: categories jee_main, part_syllabus, formula) and "advanced" (₹199: all, incl. jee_advanced).
Separate end dates users.access_until (Main) / users.advanced_until (Main + Advanced); trial sets both.
Free trial (Dec 2026, owner's rule): 7 days from the first check; an unpaid student can start ONLY tests marked
"Free test" on the admin card (quizzes.is_free, migration 0019; owner: JEE Main Test 1 and Test 2, same two for every
free account, however late they join); all other tests show "Subscribe to unlock"; after 7 days the free tests lock too.
First payment / admin free days ends the trial (paid days count from that day). billing_service.Access / access_for;
/quizzes/published returns locked per card; /billing/status returns free_tests. quizzes.category
(default jee_main) is set per test on the admin card and by the import category.
Phase 3 done (frontend only, services/importPresets.js): "Bulk Import PDF" starts with a category (JEE Main, Part syllabus,
JEE Advanced, Formula) that fills sections, marks per question type, duration (fixed 180 or 2.4 / 1 min per question,
worked out after reading the PDF when left empty) and instructions; all editable. Review screen opens on "Needs review",
has a category select, and the test is saved with that category. Paragraph questions (JEE Advanced) are handled by the
layout parser: "PARAGRAPH I" / "Passage" / "Paragraph for Questions 15 and 16" / "Question Stem for …" headers end the
previous question and the paragraph is attached to each of its questions (text, or one image of paragraph + question
when there is maths / a figure); test_paragraph_questions.py. Only for papers with "Q15."-style headers (layout path).
Paper 1 + Paper 2: quizzes.paper_group / paper_no, PUT /quizzes/{id}/paper-link, GET /quizzes/{id}/combined-result (rank
among students who wrote both); admin links on the JEE Advanced test card; result page shows CombinedResult.
PDF format guide for the owner: docs/pdf-format/PDF_FORMAT_GUIDE.md (+ .pdf) and sample papers per category
(backend/tools/make_sample_papers.py writes docs/pdf-format/sample_*.pdf). test_pdf_formats.py imports every sample and
checks type / key / options / section / statement (0 needs-review). Importer reads the section type from the
instruction lines under a banner ("ONE OR MORE THAN ONE", "NUMERICAL VALUE", "List-I"), keeps the first statement line
on the "Q1." line, accepts "Q.15" / "Ans. B" / "(B)", numerical ranges "2.30 to 2.50" and "41.5 or 42".
Chapter tagging (services/chapter_tagger.py, jee_syllabus.py): keywords match at word starts, strong phrases ×3,
formula patterns; AI prompt lists each chapter with its topics, temperature 0, optional OPENROUTER_TAG_MODEL; when AI and
keywords disagree a second AI call picks between the two. Image-only questions (no text layer, e.g. every question
a picture): chapter_tagger.tag_pictures sends 5 pictures per request (free OpenRouter models allow ~50 requests/day) and
asks for one chapter number per picture; models tried: OPENROUTER_VISION_MODEL, OPENROUTER_TAG_MODEL, OPENROUTER_MODEL
(owner set google/gemma-4-26b-a4b-it:free), then a list of vision models; 429 waits and retries; failures logged and
returned as read_error (shown in red on the review screen); /health shows ai_key_set + vision_last_error.
test_image_chapter_tagging.py (simulated model; real models not reachable from the cloud session). Optional "Chapter: <name>" line under a
question's answer in the PDF (layout parser CHAPTER_RE + text path) sets the chapter as admin-confirmed; names are
matched by jee_syllabus.match_chapter (exact, NCERT/coaching aliases, contains, spelling slips; unknown → review note);
AI only fills questions without it. test_pdf_chapter_line.py; format guide section "Chapter line". Options inside the question
picture (no "(A)" text, e.g. official-paper tables pasted as images): layout path adds plain "Option A–D" choices
(not numerical sections, answer must be letters), note "Options are inside the question picture"
(test_options_in_picture.py; owner's JEE_Advanced_Mock_Paper_1.pdf: 48/48 ready). confidence < 0.7 shows "⚠ Check chapter". questions.tag_text
(plain text of image-only statements) + chapter_confidence saved (migration 0016). test_chapter_tagging.py with
tests_data/chapter_benchmark.py: keywords 100% tuned set / 77% held-out; AI flow tested with a simulated model only.
Audience per test (quizzes.audience: all | main | advanced) and Test planner (test_plans table, routers/test_plans.py,
file as data URL ≤ 10 MB): billing_service.viewer_plans() → None (everything: admin, payments off, trial) or the
student's current plan (the later end date); hidden tests are filtered from /quizzes/published and 403 on open / start.
Phase 7 rehearsal: tools/e2e/phase7_rehearsal.js runs the launch checklist on a local copy (sign up, wrong password,
OTP reset, PDF import, notice + solution PDF, take test + reload + resume, submit + result + response sheet, progress,
notebook, notice, 3 simultaneous submits → ranks, admin delete). 15/15 pass on desktop and phone size (Dec 2026).
Admin "Users" (top bar button → event "admin:open") lists users, deletes students (cascades, re-ranks their tests);
an admin can be deleted only with no tests / notices; never yourself (routers/admin_users.py). test_admin_features.py.
JEE Advanced marking (checked Dec 2026, latest 2024–25 pattern, editable preset): single +3/−1; one-or-more correct
+4 full, +1 per correct option chosen if no wrong one, −2 any wrong, 0 blank (crud/session.py evaluate_answer,
test_jee_advanced_marking.py); numerical/integer +4/0; matching list +4/−1 (2024 was +3/−1). Official site
jeeadv.ac.in is not reachable from the cloud session; sources disagree on matching list / numerical marks.
Phase 6 done: lucide-react icons on student home, test screen, result page, history, notebook, nav and admin buttons
(also login, progress, badges, report, notices, practice; admin import / analytics screens still have some emoji;
streak flame, badge pictures and medals are kept on purpose);
compact test cards; result score counts up (off with reduced motion); option tap feedback; transitions off with
reduced motion. Remaining: Phase 7 manual check on the live site (owner), plus contact details for Phase 4.
Phase 8 code done (Dec 2026, items 1–3 of an outside feature list; the rest was already built or left for later):
"why did I get it wrong" tags (answers.error_reason, migration 0017, services/error_reasons.py; chips on the result page
Report tab + question review and in the Mistake Notebook; wrong / partial / skipped all get the same 9 reasons
(owner's list, 8 Dec 2026: not_studied, formula, time, unsure, fear, concept, calculation, not_understood, misread;
old "guess" no longer offered, old tags still shown) (a blank answer row is made if the question was never opened); owner only), My Progress
"All · Last 5 / 10 / 20" (GET /progress/me?last=, also /progress/students/{id}?last=), "Your top leaks" card and
"Why marks were lost" panel (progress_service._top_leaks / _reason_summary: rules + counts, no AI; facts vs "you marked";
tips already shown as a leak are hidden). Frontend: components/Progress/WhyWrong.jsx. test_error_reasons.py.
Reason analysis (14 Dec 2026, owner): "Why marks were lost" groups the 9 reasons into Knowledge gaps (not_studied, formula,
concept) / Exam pressure (time, unsure, fear, old guess) / Silly mistakes (calculation, misread, not_understood)
(error_reasons.GROUPS): share, marks per test, change = last 3 tagged tests vs the ones before (better / worse / same,
needs 4+ tagged tests; untagged tests are left out of averages), stacked bar per test, rule-based insights, per reason:
subjects, top chapters, change, tip. progress_service._reason_summary; test_reason_analysis.py. Tags live in
answers.error_reason and are only removed when the test or the student is deleted.
Back gesture (14 Dec 2026): services/backNav.js useBackNav: every screen change adds a history entry, so swipe-back /
Android back returns to the previous screen instead of closing the installed app; Home button jumps back to the first
entry; back never leaves a running test (stay: quiz; results replace the test entry); admin editor / import review ask first.
Email students (14 Dec 2026): notice board tab "Email students" (components/Admin/EmailStudents.jsx, routers/broadcast.py,
services/broadcast_service.py, migration 0023: email_broadcasts + users.email_opt_out): audience all / Free / JEE Main /
Main + Advanced / plan ended / chosen people, subject + message, preview, sent in the background (4 at a time) with live
counts and history; "✉ Email to students" on each notice and "Also email this notice" when creating one. Daily limit
EMAIL_DAILY_LIMIT (280); over it = skipped. Every email has an unsubscribe link (FRONTEND_URL/?unsubscribe=<signed token>,
App.jsx shows components/Common/Unsubscribe.jsx, no login); unsubscribed students are left out. test_email_broadcast.py.
Email links use broadcast_service.app_url(): PUBLIC_APP_URL (optional env) first, else a valid http(s) entry of FRONTEND_URL
(comma-separated on Render for CORS and it holds "*", which once made the email button open "%2A"; "*" is now skipped; own
domain first, then *.vercel.app), else the admin's browser Origin from the send request; receipts use it too
(billing_receipt._site). Each email also gets a List-Unsubscribe header. Live (14 Dec 2026): own domain
https://quizee-family.cv, API https://api.quizee-family.cv (added to CSP connect-src). Brevo "Delivered … via Brevo API" in the
Render log = Brevo accepted it; real delivery is in Brevo → Transactional → Logs. A Gmail address as sender fails Gmail's
checks for bulk mail: use an address on an authenticated own domain (Brevo → Senders, Domains: SPF / DKIM / DMARC).
"Chapters not studied yet" panel on My Progress (12 Dec 2026, owner): progress_service._not_studied walks the tests oldest
first; a chapter tagged not_studied goes on the list, a later right / partly right answer from it (or another reason
tagged on it) moves it to "Studied now"; untagged wrong / skipped change nothing; same test range + category as the page;
response key not_studied {chapters, studied_now}; WhyWrong.jsx NotStudiedPanel (under the leaks card); test_not_studied.py.
Reason chips live under each question in Question-by-Question Review (filter "Wrong & skipped"); the Rank & Mistakes tab
only shows "x of y tagged" + a button that opens the review. Submit now counts questions with no answer row as skipped
(old attempts corrected when read, crud/session._skipped_of); test_skipped_count.py.
Requests & Feedback (migration 0018 feedback table, routers/feedback.py, components/Feedback/): students send a test request,
feedback on a test (with 1–5 stars), app feedback, a problem or other (20 a day max) and see status + reply; admin dashboard
button "Requests & Feedback" (red count of new) lists all, filter by status / type, reply, set status, delete. test_feedback.py.
Dec 2026 fixes: solution PDFs over 15 MB (up to 40 MB) are compressed on upload (services/pdf_compress.py: pictures
re-saved as JPEG at 150/110/90 dpi one at a time, worker thread; also for a PDF sent with a new test);
test_solution_pdf_compress.py. Login brand panel "Sample report" box removed. Analytics (services/analytics_service.py,
rewritten): students only for a test they submitted (403 otherwise; button only on completed cards), only their own data;
every keyed question counts (never opened = skipped), correct/partial/wrong/skipped via evaluate_answer (numerical no longer
"skipped"), accuracy = correct ÷ attempted, score % separate, negative scores in the 0-20% bucket; test_analytics.py.
Per-question solutions (Dec 2026): questions.explanation_image (picture of the worked solution). Admin card button
"Add solutions from PDF" (components/Admin/SolutionsFromPdf.jsx, routers/solutions.py: POST /quizzes/{id}/solutions/read,
PUT / DELETE /quizzes/{id}/solutions) cuts a solution PDF per "Q1." block (only the part under a "Solution" heading when
there is one), preview + untick, save; optional keep as Solution PDF. Matching (routers/solutions.best_match): same subject +
type (numerical or not) k-th with k-th (test sections may be in another order than the PDF, e.g. Mathematics first), by
number, or in order; the PDF's "Answer:" line is checked against the test's key, fewest disagreements wins (tie → that
order); each row shows "answer B ✓" or "answer differs" (unticked).
Import of a paper with "Solution" headings keeps them too (parse_layout solution_image). Shown under each question in
the result review (instead of the AI explanation) and in notebook practice. Owner's JEE Main Mock Test 1 solutions: 75/75.
test_solutions_pdf.py (SOLUTION_PDF_SAMPLE=<path> also checks a real PDF).
Owner's workflow from Dec 2026: ONE PDF per test with questions + "Solution" box + "Answer: (B) …" at the end of each
solution (format: JEE_Main_Mock_Test_2_Solutions.pdf), imported with Bulk Import PDF; solutions saved as explanation_image.
Parser: "Subject · Section B (Numerical)" banners; running page headers / footers / page numbers dropped
(pdf_layout_parser._running_items, never lines like Solution / Q1. / Answer); importer reads only the leading option
label ("(C) 2.22" = C). "Q1. [Chapter: …]" tag on the question line = admin-confirmed chapter (owner's
JEE_Main_Mock_Test_2_Solutions-3.pdf: 75/75, keys = answer lines, 75 chapters, 0 review). Response sheet PDF prints the solution picture under each question; fonts subset (27 MB → ~3 MB).
"View Detailed Solutions" opens its tab on the tap (Safari pop-up blocker), else downloads.
Test screen = JEE Main CBT look (Dec 2026, components/Quiz/QuizAttempt.jsx + Palette.jsx, .cbt-* in app.css): header
(test name, Time Left), section tabs, question with radio / checkbox options, palette with legend on the right (drawer on
phones), buttons SAVE & NEXT / CLEAR / SAVE & MARK FOR REVIEW / MARK FOR REVIEW & NEXT / BACK / NEXT / SUBMIT, exam summary
table on submit. CBT rule: a choice counts only after a save button (Back / Next / palette keep the saved answer);
Answered & Marked counts; statuses Not Visited (saved per attempt as 'visited') / Not Answered / Answered / Marked /
Answered & Marked. Per-question auto-move (back, Dec 2026): each question gets test duration ÷ number of questions (min 10 s), "This Question" clock in the header ("Q" on phones); at 0 the choice on screen is saved (if valid) and the next question opens; not on the last question, paused while the submit summary is open; resets when a question is opened again. Auto-move is OPTIONAL (student feedback, 8 Dec 2026): the instructions screen in
StudentPage asks "Do you want Auto next?" Yes / No (must answer; last answer preselected, attemptStorage readAutoNextPref);
the choice goes to quiz.autoNext and is saved per attempt ('autonext') so a resume keeps it (unknown → last choice, else on);
off = no "This Question" clock, no auto-move. Demo test keeps auto-move on. tools/e2e/phase7_rehearsal.js updated: 15/15 desktop + phone.
Import fix (Dec 2026): PDF text can hold control characters (NUL from maths fonts, e.g. a binomial coefficient) which Postgres rejects → 500 on "Import N questions"; now stripped in pdf_layout_parser._text_of and by schemas/quiz._CleanModel on every quiz / question / option save; test_control_chars.py.
Urgent notices (Dec 2026): a notice with priority "Urgent" is shown in full (title, text, attachment, date) at the top of the student home (components/Notice/UrgentNotices.jsx, under the greeting); stays until the admin changes the priority, turns it off / deletes it or it expires; marked read when shown; refetched when the 30 s unread poll changes.
Demo test (Dec 2026, owner chose built-in): services/demoTest.js (6 questions: Physics / Chemistry / Maths, single + numerical, +4/−1 and +4/0, 6 min = 1 min each) runs on the real exam screen (QuizAttempt with a "demo-<time>" id, no server calls, no rank / history / progress, works with payments on); result screen components/Student/DemoResult.jsx (score, answers + short explanations). Home card "New here? Try a 6-minute demo test" while the student has no attempts, then a "Try the demo test" link next to "Your Tests". attemptStorage clearAttempt now also clears "visited".
Progress per test type (Dec 2026): GET /progress/me and /progress/students/{id} take ?category=jee_main|part_syllabus|formula|jee_advanced (default JEE Main if the student has one, else the type of their latest test; "all" = every test, used by weak-chapter practice); response has category + categories (tests per type); tabs on My Progress (shown when 2+ types). Out-of-300 target tracker and JEE Main percentile estimate only for jee_main (also on the result page report); admin view with no target says "No target set yet" (was "/300", "+0 ahead"). test_progress_categories.py.
Test screen order + last question (Dec 2026): JEE Main / part syllabus / formula tests show Mathematics → Physics → Chemistry (services/examOrder.js, applied in StudentPage when a test starts; JEE Advanced keeps its paper order; result page and response sheet keep the saved order). Saved-on-device answers are stored by position, so QuizAttempt keeps an "order" field and moves them to the new place when the order changed (tests started before the change use legacyOrderIds). Last question: SAVE / MARK FOR REVIEW instead of "& NEXT", no NEXT button, no jump back to question 1 (hint to submit). Demo test is Maths → Physics → Chemistry too.
Login intro (15 Dec 2026, owner's example, made original for QuiZee): components/Common/LoginIntro.jsx plays ~3.5 s after a
real login / sign-up / Google sign-in (not when a saved login is restored or on reload; App.jsx sawLoginRef): WebGL nebula +
particle sphere that turns into "QUIZEE", "WELCOME, <first name>", ring pulse, opens in a circle on the home page loading
underneath; tap / key skips; reduced motion or no canvas = skipped; 800 particles on phones; safety timeout. CSS .login-intro*.
Study coach A–G (15 Dec 2026, owner: "Build all A to G"; nothing is ever deleted): (A) My Syllabus (home tile, components/Progress/MySyllabus.jsx,
routers/syllabus.py GET/PUT /syllabus/me, GET /syllabus/students/{id}; migration 0024 chapter_status + dated chapter_status_log; "unset" keeps the
row; suggestions from tests: not_studied tag → Not started, 3+ right → Done; services/syllabus_service.py). Status on the test day comes from the
log (marked only later → first mark; cleared again → unknown). Not-started chapters / not_studied tags are "outside": left out of weak chapters,
leaks, difficulty, focus list; (B) "On your syllabus" score next to overall (timeline, subject trends, result page "Overall vs on your syllabus";
result page asks about fully skipped chapters with no status). (C) "Before your next test" card (max 3, services/study_coach.next_steps) above a
collapsed "Detailed analysis" (localStorage quizee_progress_detail). (D) attempt strategy per subject × type (break-even accuracy = neg/(pos+neg)),
free blanks (no-negative left blank), time sinks, safe marks, paper order. (E) mistake loop: repeat rate per test, closed only when re-solved in
the notebook AND right in the next test; result page "Mistakes from <previous test>" repeated / fixed. (F) suggested reasons in Question Review
("Use N suggested reasons"; error_reasons "suggested"). (G) easy leak needs 10+ takers; percentile marked "~ rough" under 30 students, percentile
line on the curve only from 10. Frontend components/Progress/Coach.jsx (+ Coach.test.jsx); backend test_study_coach.py.
Guided tours (Dec 2026, components/Common/Tour.jsx: dims the page, highlights one element (data-tour / CSS selector), Next / Back / Skip, Esc, steps with a missing target skipped): home tour on a student's first visit (11 steps, once per student per device in localStorage quizee_tour_home_<id>; "How to use" button in the home header shows it again; last step starts the demo for new students); exam-screen tour on the first demo test (10 steps; QuizAttempt holdTimer keeps both clocks still while it is open). Not on real tests (server deadline). phase7_rehearsal skips the tour after login and checks it opens on sign-up.
E-mail capitals (Dec 2026): sign-up used to save the e-mail as typed while login looked it up in small letters, so
"Riya@gmail.com" could not log in and could sign up twice. Now crud.user.create_user saves lower case, get_user_by_email
ignores capitals (exact match first), migration 0020 lowercases old addresses unless that would clash (pair left for the
admin). Sign-up with an existing address → 400 "Email already registered". No screen to change one's own name yet.
test_email_case.py.
Password rules (Dec 2026, backend/utils/password_policy.py + frontend/src/services/passwordPolicy.js, same list in
utils/common_passwords.json = frontend/src/data/common-passwords.json): new passwords (sign-up, Forgot password) need 8+
characters with a letter and a number, not a common password / common word + digits, not close to the email or name;
message "You cannot use this password: …", live check + Good / Strong bar (components/Common/PasswordCheck.jsx). Old
passwords still log in. No "another user has this password" check on purpose (would reveal passwords; hashes are salted).
test_password_policy.py.
Repo quality pass (7 Dec 2026, from the owner's "GitHub Repository Improvement Brief"): Phase A audit done.
Tests: `python run_tests.py` in backend/ runs every script (exit 0 pass, 77 skip; DB scripts only with a local DATABASE_URL);
42/42 pass on an empty DB + seed.py + API on :8000 (same as CI). CI in .github/workflows (backend-ci, frontend-ci,
dependency-checks; dummy SECRET_KEY, Postgres 16 service). requirements-dev.txt adds aiosqlite.
Login limit (utils/login_limit.py, in memory): 10 wrong passwords per email / 10 min → 429; cleared by a correct login or reset.
Production refuses to start without a real SECRET_KEY (database/config.py). vercel.json security headers.
Frontend: AdminPage / StudentPage lazy-loaded (App.jsx lazyPage, reloads once if a chunk is gone after a deploy).
Docs: docs/ARCHITECTURE.md (mermaid), docs/testing.md, docs/security.md, SECURITY.md, docs/screenshots/ (demo data:
seed_jee_demo.py, students diya@example.com / Demo#Rank27). No LICENSE on purpose (owner: all rights reserved).
Next (owner OK needed): FastAPI/Starlette upgrade + python-jose → PyJWT as a separate tested step; CSP header;
print → logging; enable GitHub private vulnerability reporting; CI badges once the workflows pass on GitHub.
Production-readiness upgrade (7 Dec 2026, docs/ENGINEERING_REPORT.md): FastAPI 0.165 / Starlette 1.10 / Pydantic 2.14 /
uvicorn 0.55, python-jose → PyJWT (same HS256 tokens), email-validator pinned (new FastAPI no longer brings it);
migration 0021 = indexes only (13 FKs + lower(email); skips notices on a new DB, create_all adds it); CSP + Permissions-Policy
in frontend/vercel.json, CSP is REPORT-ONLY (switch to enforcing after live `CSP report` lines in the Render log are checked;
update connect-src / report-uri if the backend URL changes), reports go to POST /csp-report (routers/csp_report.py).
Fixed: simultaneous first Start on a new test made duplicate sessions → 500 for everyone (now advisory lock per quiz +
oldest active session; test_concurrent_start.py); login held a DB connection during bcrypt → pool exhausted at
~500 logins/min (now commits first); "+ Add Q" crash (uid import); duplicate chapter keyword keys; exam remap of default
position. Frontend tests: `npm test` (Vitest + RTL, 27 tests), `npm run lint`; backend `ruff check .`,
`COVERAGE=1 python run_tests.py` (79 %). CI: lint, coverage, migration up/down/up, strict audit. Lab load test
(docs/load-testing/results/2026-12-07, run_ladder.sh + check_ranks.py, API on 1 core): 250 students fine, 500 = core full
but 0 errors, ranks right; logins ≈ 3.8/s per core (bcrypt). Rehearsal: E2E_CSP=1 enforces the CSP (use vite preview).
Left for later on purpose: weak-topic retest + before/after, answer-change tracking, AI explainer (paid plans only).
1. Before students: keep screen awake during tests (Wake Lock) and stop screen-off counting as a tab switch; fair tab-switch
   rule (ignore < 2 s, count stored server-side); verify resume after app close/crash; phone layout of the test screen and
   other screens; available tests first on student home; show "180 min" (minutes only); result page duplicate line and "−0 marks";
   remove demo credentials from LoginScreen.jsx; auto-retry GETs on network errors; delete test = admin only, confirm with counts,
   also delete Cloudinary images; clear message for scanned PDFs; upgrade Render to Starter.
2. Speed: precomputed progress stats; paged admin reports.
3. Test categories on import: JEE Main, Part syllabus, JEE Advanced (multi-correct + partial marking already exists), Formula-based;
   presets for sections/marks/duration (editable). Solution PDF upload after creation already exists.
4. Policy pages (Razorpay needs: About, Contact, Pricing, Terms, Privacy, Refund) + Disclaimer. privacy.html and terms.html exist.
5. Payments: 7-day free trial, then 30-day plans via Razorpay: JEE Main ₹99, JEE Main + Advanced ₹199 (one-time, signature check + webhook).
   Vercel Hobby is non-commercial → Vercel Pro once charging.
6. UI polish: one icon set, compact test cards, small animations.
7. Final manual test on the live site.
