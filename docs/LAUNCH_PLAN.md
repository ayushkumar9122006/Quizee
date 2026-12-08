# QuiZee launch plan

Tick items as they are done and tested on a phone and a laptop. Order: Phase 1 → 2 → 4 → 5 → 3 → 6, Phase 7 before each launch.


## Phase 1 · Must fix before real students (launch blockers)

_Goal: a student can write a full 180-minute test on a phone without being wrongly punished or losing answers._

- [x] **1.1 Keep the screen on during a test FIX** — Use the browser's Screen Wake Lock so the phone or laptop screen never sleeps while a test is open. It's switched on again automatically if the student comes back to the tab, and released on submit. _Test:_ Start a test on a phone with a 30 s screen timeout and leave it untouched for 2 min. The screen stays on.
- [x] **1.2 Fair tab-switch rule FIX** — A screen that turns off or locks is no longer counted as a tab switch. Short blips under 2 s (notifications, the OS taking focus) are ignored. The student sees a clear warning before each strike, and the count is saved on the server so it can't be reset by refreshing. _Test:_ Lock and unlock the phone: no strike. Switch to WhatsApp for 5 s: strike 1 with a warning.
- [x] **1.3 Resume after the app closes EXISTS CHECK** — If the browser crashes, the battery dies, the phone restarts or the app is closed, the student reopens QuiZee and sees "Resume Test" with answers and the timer intact. Only a real Submit, a time-up auto-submit or the tab-switch limit ends the test. A "Resume" banner is shown at the top of the home screen. _Test:_ Answer 5 questions, close the browser fully, reopen on the same and on a different device. Same answers, timer still counting.
- [x] **1.4 Test screen on phones FIX** — A redesigned top bar for small screens: timer and Submit on one row, "answered" and "saved" on a second slim row, and section tabs that scroll sideways. No overlapping text, and Submit is always visible. The per-question timer text is fixed so it fits its circle. _Test:_ iPhone SE (small), a regular Android and a tablet: nothing overlaps or is cut off.
- [x] **1.5 Phone layout everywhere else FIX** — Header name, badge and Sign out on one line, a single Sign out button, and buttons that wrap neatly on the home, result, progress and notebook screens. _Test:_ Open every screen at phone width and look for wrapped or overlapping text.
- [x] **1.6 Available tests first FIX** — On the student home screen, "Available now" tests come at the top, then upcoming, then completed (collapsed under "Completed tests"). _Test:_ A student with 4 completed tests sees "Start Test" without scrolling.
- [x] **1.7 Durations in minutes FIX** — Always show whole minutes, like "180 min", instead of "180.00 mins total". No change to how admins set durations. _Test:_ Test cards, pre-test screen and admin dashboard all show "180 min".
- [x] **1.8 Result page fixes FIX** — Remove the duplicated "You did not submit an answer" line, and show "0 marks" instead of "−0 marks" when there's no negative marking. _Test:_ Skip a question, submit, and check the review.
- [ ] **1.9 Remove demo passwords from the login page FIX YOU** — Delete the "Demo credentials" box. You change the passwords of admin@quizee.com and student@quizee.com, or delete those accounts. _Test:_ The login page shows no passwords, and the old demo passwords no longer work.
- [x] **1.10 Auto-retry on bad internet NEW** — When loading a page fails because of a network drop, the app quietly retries up to 2 times. Submit is never sent twice. _Test:_ Switch Wi-Fi off and on while opening pages: no error pop-ups.
- [x] **1.11 Delete a test completely (admin only) EXISTS IMPROVE** — Deleting already removes the questions, attempts, answers, ranks, mistake notebook and practice data for that test (checked in the database). Two improvements: the confirmation box says how many students' results will be erased and asks you to type the test name, and the test's images are also deleted from Cloudinary. Students can never delete. _Test:_ Delete a test that 2 students wrote: it disappears from their history, progress and notebook. The student UI has no delete button.
- [x] **1.12 Clear message for scanned PDFs FIX** — When an uploaded PDF has no text (a scan or a photo), show "This looks like a scanned PDF. Please upload the original digital PDF" instead of silently finding 0 questions. _Test:_ Upload a scanned PDF and read the message.
- [ ] **1.13 Upgrade Render to Starter ($7/month) YOU (later: at ~20 students; a cron job keeps the free plan awake for now)** — quizee-backend-sg → Compute → $7, 0.5 CPU. No more 50-second wake-up and about 5× capacity. _Test:_ Open the site after 30 min idle: it loads instantly.

## Phase 2 · Speed (do before tests with 100+ students)

_Goal: no page takes more than 1 s, and one student's page can never slow down everyone else's test._

- [ ] **2.1 Fast My Progress, Badges, Most improved FIX** — Work out each student's stats once, when they submit, and save them. The pages then just read the saved numbers: 5–56 s becomes under 0.1 s. _Test:_ Open My Progress with 2,000 students' data: under 1 s. A load test with 4 students opening it shows no slowdown for others.
- [ ] **2.2 Fast admin reports FIX** — "Students & Progress" and "Batch" pages read the saved stats and show 50 students per page with search: 64–73 s becomes about 1 s. _Test:_ Open them as admin with 2,000 students.
- [ ] **2.3 Repeat the load test YOU** — Run the k6 script at 50 and 100 users on good Wi-Fi. _Test:_ 0% errors, p95 under 1 s.

## Phase 3 · Test categories from your PDFs (admin)

_Goal: upload a PDF, choose a category, and the right sections, marking and duration are filled in automatically. You only check and publish._

- [x] **3.1 Choose a category when importing NEW** — The first screen of "Bulk Import PDF" asks for: JEE Main · Part syllabus · JEE Advanced · Formula-based . Each one fills in sections, marks and duration as defaults that you can still edit (below). The category is shown on the test card for students. _Test:_ Import the same PDF under each category and check the defaults.
- [x] **3.2 JEE Main preset NEW** — Physics, Chemistry, Maths, each with Section A (MCQ) and Section B (numerical); +4 / −1; 180 min. This is what the importer already detects. The preset just sets everything in one click. _Test:_ Your JEE Main paper imports with 6 sections, +4/−1 and 180 min without manual edits.
- [x] **3.3 Part syllabus preset NEW** — Pick the chapters covered; duration suggested from question count (about 2.4 min per question, editable); chapter tags used for weak-chapter analysis. _Test:_ A 30-question chapter test gets about 72 min and correct chapter tags.
- [x] **3.4 JEE Advanced preset PARTLY EXISTS NEW** — Multiple-correct questions with partial marking already work. To add: preset marking per section type (e.g. multi-correct +4 with partial and −2, single-correct +3/−1, numerical with no negative), paragraph-based questions, matching-list questions, and Paper 1 / Paper 2 as two linked tests. Defaults are editable because the official scheme changes year to year. _Test:_ Import an Advanced paper: multi-correct marked correctly, partial marks awarded on the result page.
- [x] **3.5 Formula-based preset NEW** — Short revision tests: MCQ and numerical, +1 / 0, about 1 min per question, quick results with the formula in the explanation. _Test:_ A 20-question formula sheet test gets 20 min, +1/0.
- [ ] **3.6 Solution PDF after creating the test EXISTS** — "+ Solution PDF" is already on every test card in the admin dashboard, and works any time after publishing. Only check it on the live site. _Test:_ Attach a solution PDF to a published test; a student downloads it after submitting.
- [x] **3.7 Easier import review FIX** — Ask for the test title instead of using the file name ("paper"), suggest the duration from the category, and show only "Needs review" questions first with the rest collapsed (today all 75 are open on one very long page). _Test:_ Importing 75 questions opens with a short, readable page.
- [ ] **3.8 Scanned papers (later, optional) NEW** — Reading scanned or photographed papers would need a vision AI model (paid per page). Basic OCR such as Tesseract reads JEE maths badly. For launch, use digital PDFs only. (—)

## Phase 4 · Policy and information pages (needed before Razorpay will activate payments)

_Razorpay asks for these pages on your website before giving live payment keys: About us, Contact us, Pricing, Terms and conditions, Privacy policy, Refund policy. It also asks for a sample invoice and a test login._

- [ ] **4.1 Privacy policy** — What data you collect (name, email, answers, scores), why, where it's stored (Render, Neon, Cloudinary, Brevo), payments handled by Razorpay (you never see card details), how to delete an account. (EXISTS update for payments)
- [ ] **4.2 Terms and conditions** — Who can use it, fair-use rules (no cheating, no sharing accounts), subscription terms, trial, auto-submit rules, your right to suspend accounts. (EXISTS update for payments)
- [ ] **4.3 Refund and cancellation policy** — For a digital subscription: when refunds are given (e.g. charged twice, or payment taken but access not given), how to cancel, how long refunds take to reach the bank. (NEW)
- [ ] **4.4 Disclaimer** — Mock tests are for practice only; not affiliated with NTA or IIT; no guarantee of exam results; answer keys may have errors that are fixed later. (NEW)
- [ ] **4.5 Pricing / Subscription page** — "7 days free, then ₹100 per month", what's included, how to pay, how to cancel. Visible without logging in. (NEW)
- [ ] **4.6 About us and Contact us** — Who runs QuiZee, plus a support email, phone and address. Razorpay checks that these exist. (NEW YOU details)
- [ ] **4.7 Footer links** — Links to all policy pages on the landing page, login page and every screen's footer. (NEW)

## Phase 5 · 7-day free trial + ₹100/month with Razorpay

_Goal: a new student gets 7 days of full access, then pays ₹100 for each month through Razorpay (UPI, cards, net banking)._

> Suggested way to start: a simple ₹100 "30-day pass" (one-time payment, renewed by the student each month) rather than an automatic monthly debit. It's much easier to set up and approve, and students on UPI prefer it. You can switch to automatic renewal (Razorpay Subscriptions) later.

- [ ] **5.1 Razorpay account YOU** — Sign up, complete KYC (PAN, bank account), add website URL and the Phase 4 pages, and get test keys and later live keys. Keys go only in Render's Environment, never in chat or GitHub. _Test:_ Dashboard shows "Activated".
- [ ] **5.2 Trial on sign-up NEW** — Each new student gets access_until = signup + 7 days . Existing students also get 7 days from launch day. _Test:_ A new student sees "Trial: 7 days left".
- [ ] **5.3 Pay ₹100 with Razorpay Checkout NEW** — A "Subscribe" button opens Razorpay. The server creates the order, checks Razorpay's signature, and only then adds 30 days. A webhook catches payments where the student closed the app before returning. _Test:_ Test mode: UPI success, card failure, closing midway. Access is only added on success.
- [ ] **5.4 Lock after trial or expiry NEW** — Expired students can still log in and see old results, but starting a new test shows "Subscribe for ₹100 to continue". A test already in progress is never interrupted by expiry. _Test:_ Set a student's access to yesterday: Start Test asks for payment.
- [ ] **5.5 Reminders and receipts NEW** — "2 days left" banner and email (via Brevo), and an emailed receipt with payment ID after each payment. Razorpay also asks for a sample invoice. _Test:_ Receipt email arrives after a test payment.
- [ ] **5.6 Admin: subscribers NEW** — Admin screen with each student's status (trial / active / expired), payments, total this month, and a button to give free days by hand (e.g. for toppers or refunds). _Test:_ Payments made in test mode appear in the list.
- [ ] **5.7 Commercial plans and tax YOU** — Vercel's free Hobby plan is for non-commercial use, so move to Vercel Pro (about $20/month) once you charge. Ask a CA about GST and registration for selling subscriptions. (—)

## Phase 6 · Look and feel

- [x] **6.1 One icon set** — Replace emoji icons (📈📒📢🗂) with clean line icons (Lucide), so the app looks the same on every phone.
- [x] **6.2 Compact test cards** — "3 subjects · 6 sections · 75 questions · 180 min" instead of six long section tags per card.
- [x] **6.3 Type and numbers** — Keep the current clean font; bolder headings; large score and rank numbers on the result and progress pages.
- [x] **6.4 Small, useful animations** — Option highlight on tap, smooth slide between questions, score counting up on the result page. Nothing moving during the test itself. All switched off for students who turn off animations on their phone.

## Phase 7 · Final check before announcing (about 30 minutes, on the live site)

- [ ] Sign up, log in, wrong password, forgot password (OTP), Google sign-in
- [ ] Import a JEE Main PDF, check answers and sections, publish, set a time window
- [ ] Write a test with the screen idle for 2 min: screen stays on, no strike
- [ ] Attach a solution PDF; post a notice; the student sees both
- [ ] Turn Wi-Fi off for 1 min mid-test, back on: "Saved"
- [ ] 3 friends write together and submit at once: ranks correct
- [ ] Close the browser mid-test, reopen: Resume with answers and timer
- [ ] Delete a test: gone for students too
- [ ] Submit: result, response sheet PDF, My Progress, Mistake Notebook
- [ ] Trial and payment in Razorpay test mode end to end

## Phase 8 · "Why my score is stuck" (after launch checks)

_Goal: help a student see where their marks go across many tests, using facts we already save plus one tap from the student. Ideas checked against an outside feature list (Dec 2026); most of that list (heatmap, marks lost, time strategy, easy-question mistakes, spaced notebook, weak-chapter practice, batch dashboard) was already built._

- [x] **8.1 "Why did I get it wrong?" tag NEW** — On the result page (Report tab and question review) and in the Mistake Notebook, each wrong, partly right or skipped question has the same 9 one-tap reasons (Chapter not studied yet, Formula not remembered, Lack of time, Not confident to solve, Fear of the question, Could not recall the concept (lack of revision), Calculation mistake, Did not understand the question, Misread the question; changed 8 Dec 2026, the old "Guessed" is no longer offered). Saved on the answer (`answers.error_reason`, migration 0017); tap again to clear. Only the student who wrote the test can set it. _Test:_ tag 3 questions, reload: the tags stay; My Progress shows them under "Why marks were lost".
- [x] **8.2 Last 5 / 10 / 20 tests filter NEW** — My Progress (and the admin's view of one student) gets "All · Last 5 · Last 10 · Last 20". Every panel (trend, chapter × test, weak chapters, time strategy, leaks) uses only those tests. `GET /progress/me?last=10`. _Test:_ with 12 tests, "Last 5" shows 5 tests in the history and the trend.
- [x] **8.3 "Your top 3 leaks" card NEW** — At the top of My Progress: the 3 places that cost the most marks in the chosen tests, each with numbers (marks lost, questions, tests) and one action. Built from facts (easy questions dropped, rushed wrong answers, stuck-and-wrong answers, negative marking, weakest chapter) plus the student's own reason tags. Rules and numbers only, no AI; tags the student set are shown as "you marked", facts as "seen in your answers". _Test:_ `python test_error_reasons.py`.
