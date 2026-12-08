/*
 * Phase 7 rehearsal: the launch checklist, run automatically on a LOCAL copy of QuiZee.
 *
 *   1. Postgres: create an empty database, then in backend/:
 *        DATABASE_URL=postgresql+asyncpg://USER:PASS@localhost/quizee_e2e alembic upgrade head
 *        DATABASE_URL=… python seed.py
 *        DATABASE_URL=… uvicorn main:app --port 8000 > /tmp/e2e_api.log 2>&1   (the OTP is read from this log; E2E_API_LOG to change)
 *   2. In frontend/:  VITE_BACKEND_URL=http://localhost:8000 npx vite --port 5173
 *   3. node tools/e2e/phase7_rehearsal.js            (PHONE=1 for a phone-sized screen)
 *
 * Needs Playwright (npm i playwright). Uses the seed admin admin@quizee.com / Admin@123 and
 * docs/pdf-format/sample_jee_main.pdf. Never run it against the live site.
 */
// Phase 7 rehearsal on a local copy of QuiZee (backend :8000, website :5173)
const { chromium } = require('playwright');
const fs = require('fs');
const WEB = 'http://localhost:5173/', API = 'http://localhost:8000';
const results = [];
let page, n = 0;
async function step(name, fn) {
  n++;
  try { await fn(); results.push(['PASS', name]); console.log('PASS', name); }
  catch (e) { results.push(['FAIL', name, e.message.split('\n')[0]]); console.log('FAIL', name, '→', e.message.split('\n')[0]); await page.screenshot({ path: `/tmp/e2e_fail_${n}.png` }).catch(() => {}); }
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
// First-visit guided tour (new students): the checklist checks it opens, then skips it like a student would
async function skipTour() {
  const card = page.locator('.tour-card');
  // isVisible() does not wait, so wait for the card (it opens once the home data has loaded)
  if (await card.waitFor({ state: 'visible', timeout: 4000 }).then(() => true, () => false)) {
    await page.getByRole('button', { name: 'Skip tour' }).click();
    await card.waitFor({ state: 'detached', timeout: 3000 });
    return true;
  }
  return false;
}
async function signOut() { await page.getByRole('button', { name: 'Sign out' }).first().click(); await page.waitForTimeout(800); }
async function login(role, email, pass) {
  await page.goto(WEB); await page.waitForTimeout(1200);
  await page.getByRole('button', { name: role === 'admin' ? /I'm an Admin/ : /I'm a Student/ }).click();
  await page.getByPlaceholder('you@example.com').fill(email);
  await page.locator('input[type=password]').fill(pass);
  await page.getByRole('button', { name: /Sign in →/ }).click();
  await page.waitForTimeout(2000);
  if (role !== 'admin') await skipTour();
}
const TITLE = `E2E JEE Main Mock ${Date.now() % 100000}`;
const STUDENT = { name: 'Riya Test', email: `riya${Date.now() % 100000}@test.com`, pass: 'Kota#Phy42' };
module.exports = { step, sleep, login, signOut, STUDENT, WEB, API, results, setPage: p => (page = p), getPage: () => page };

if (require.main === module) (async () => {
  // E2E_CSP rewrites pages in the test, which Chrome then treats as "public" and stops them calling
  // the API on localhost (Local Network Access). That is a test artefact, so it is switched off here.
  const b = await chromium.launch(process.env.E2E_CSP ? { args: ['--disable-features=LocalNetworkAccessChecks,BlockInsecurePrivateNetworkRequests'] } : {});
  const ctx = await b.newContext({ viewport: process.env.PHONE ? { width: 390, height: 844 } : { width: 1280, height: 900 }, isMobile: !!process.env.PHONE, hasTouch: !!process.env.PHONE, acceptDownloads: true });
  page = await ctx.newPage();
  page.on('dialog', d => d.accept());
  // E2E_CSP=1: serve every page with the Content-Security-Policy from frontend/vercel.json, ENFORCED
  // (not report-only), pointed at the local API. Anything the policy would block fails the last step.
  // Use with the production build (npx vite preview --port 5173): the dev server injects inline scripts.
  const cspViolations = [];
  if (process.env.E2E_CSP) {
    const vercel = JSON.parse(fs.readFileSync(require('path').join(__dirname, '../../frontend/vercel.json'), 'utf8'));
    const csp = vercel.headers[0].headers.find(h => h.key.startsWith('Content-Security-Policy')).value
      .replace(/https:\/\/quizee-backend-sg\.onrender\.com/g, API).replace(/;\s*report-uri [^;]+/, '');
    await ctx.route('**/*', async route => {
      const req = route.request();
      if (req.resourceType() !== 'document' || !req.url().startsWith(WEB)) return route.continue();
      const resp = await route.fetch();
      await route.fulfill({ response: resp, headers: { ...resp.headers(), 'content-security-policy': csp } });
    });
    ctx.on('console', m => { if (/Content Security Policy/i.test(m.text())) cspViolations.push(m.text().slice(0, 300)); });
  }

  await step('Student signs up', async () => {
    await page.goto(WEB); await page.waitForTimeout(1200);
    await page.getByRole('button', { name: /I'm a Student/ }).click();
    await page.getByRole('button', { name: 'Create account', exact: true }).click();
    await page.waitForTimeout(400);
    const inputs = await page.evaluate(() => [...document.querySelectorAll('input')].filter(e => e.offsetParent).map(e => e.placeholder));
    const nameField = page.locator('input').filter({ hasNot: page.locator('[type=email]') }).first();
    await page.getByPlaceholder(/name/i).first().fill(STUDENT.name).catch(async () => { await nameField.fill(STUDENT.name) });
    await page.getByPlaceholder('you@example.com').fill(STUDENT.email);
    for (const pw of await page.locator('input[type=password]').all()) await pw.fill(STUDENT.pass);
    await page.getByRole('button', { name: /Create account →|Sign up|Create my account|Register/i }).last().click();
    await page.waitForSelector('text=Your Tests', { timeout: 8000 });
    if (!(await skipTour())) throw new Error('the first-visit tour did not open');
  });
  await step('Sign out and back in', async () => { await signOut(); await login('student', STUDENT.email, STUDENT.pass); await page.waitForSelector('text=Your Tests', { timeout: 6000 }); });
  await step('Wrong password shows an error', async () => {
    await signOut(); await login('student', STUDENT.email, 'Wrong@999');
    const err = await page.locator('text=/invalid|incorrect|wrong/i').first().textContent({ timeout: 4000 });
    if (!err) throw new Error('no error message');
  });
  await step('Forgot password: code by email, set a new password, log in', async () => {
    await page.getByRole('button', { name: 'Forgot Password?' }).click(); await page.waitForTimeout(400);
    await page.getByPlaceholder('you@example.com').last().fill(STUDENT.email);
    await page.getByRole('button', { name: /send/i }).first().click(); await page.waitForTimeout(2000);
    const log = fs.readFileSync(process.env.E2E_API_LOG || '/tmp/e2e_api.log', 'utf8');
    const m = [...log.matchAll(/>>> (\d{6}) <<</g)].pop();
    if (!m) throw new Error('no OTP in server log');
    const otpBox = page.locator('input[inputmode=numeric], input[maxlength="6"], input[placeholder*="code" i], input[placeholder*="OTP" i]').first();
    await otpBox.fill(m[1]);
    await page.getByRole('button', { name: /verify/i }).first().click(); await page.waitForTimeout(1500);
    for (const pw of await page.locator('input[type=password]').all()) await pw.fill('Mango#Tree7');
    await page.getByRole('button', { name: /Change Password/i }).first().click(); await page.waitForTimeout(1500);
    STUDENT.pass = 'Mango#Tree7';
    await login('student', STUDENT.email, STUDENT.pass); await page.waitForSelector('text=Your Tests', { timeout: 6000 });
  });
  await signOut().catch(() => {});

  await step('Admin imports a JEE Main PDF (category, review, import)', async () => {
    await login('admin', 'admin@quizee.com', 'Admin@123');
    await page.getByRole('button', { name: /Bulk Import PDF/ }).click(); await page.waitForTimeout(600);
    await page.locator('input[type=file][accept="application/pdf"]').first().setInputFiles('' + require('path').join(__dirname, '..', '..', 'docs') + '/pdf-format/sample_jee_main.pdf');
    await page.getByPlaceholder(/JEE Main Chemistry Mock/).fill(TITLE);
    await page.getByRole('button', { name: /Extract Questions/ }).click();
    await page.waitForSelector('text=/Import|Confirm/', { timeout: 30000 }); await page.waitForTimeout(1500);
    await page.screenshot({ path: '/tmp/e2e_review.png' });
    const btn = page.getByRole('button', { name: /^(✓ )?(Import|Confirm|Save)[^]*question/i }).last();
    await btn.click(); await page.waitForSelector(`text=${TITLE}`, { timeout: 20000 });
  });

  // ── Part 2: the student writes the test ─────────────────────────────
  const api = async (method, path, token, body) => {
    const r = await fetch(API + path, { method, headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: 'Bearer ' + token } : {}) }, body: body ? JSON.stringify(body) : undefined });
    const t = await r.text(); let j; try { j = JSON.parse(t) } catch { j = t }
    if (!r.ok) throw new Error(`${method} ${path} → ${r.status} ${t.slice(0, 120)}`);
    return j;
  };
  const tok = async (email, password) => (await api('POST', '/auth/login', null, { email, password })).access_token;
  const adminTok = await tok('admin@quizee.com', 'Admin@123');
  const quiz = (await api('GET', '/quizzes/my', adminTok)).find(q => q.title === TITLE);

  await step('Admin posts a notice and attaches a solution PDF', async () => {
    await api('POST', '/notices/', adminTok, { title: 'E2E notice: test on Sunday', content: 'Full syllabus test this Sunday at 9 am.', priority: 'high' }).catch(async () =>
      api('POST', '/notices', adminTok, { title: 'E2E notice: test on Sunday', content: 'Full syllabus test this Sunday at 9 am.', priority: 'high' }));
    const form = new FormData();
    form.append('file', new Blob([fs.readFileSync('' + require('path').join(__dirname, '..', '..', 'docs') + '/pdf-format/sample_formula.pdf')], { type: 'application/pdf' }), 'solutions.pdf');
    const r = await fetch(`${API}/quizzes/${quiz.id}/solution-pdf`, { method: 'POST', headers: { Authorization: 'Bearer ' + adminTok }, body: form });
    if (!r.ok) throw new Error('solution upload ' + r.status + ' ' + (await r.text()).slice(0, 100));
  });

  await signOut().catch(() => {});
  await step('Student starts the test, answers, reloads, resumes with answers kept', async () => {
    await login('student', STUDENT.email, STUDENT.pass);
    const card = page.locator('div', { has: page.locator(`text=${TITLE}`) }).filter({ has: page.getByRole('button', { name: /Start Test/ }) }).last();
    await card.getByRole('button', { name: /Start Test/ }).click();
    // "Auto next" must be answered first; choose No: no per-question clock
    await page.getByRole('button', { name: /Start Test Now/ }).click();
    await page.getByText('Please choose Yes or No before starting.').waitFor({ timeout: 5000 });
    await page.getByRole('radio', { name: /No, I will move myself/ }).click();
    await page.getByRole('button', { name: /Start Test Now/ }).click();
    await page.waitForSelector('.cbt-root', { timeout: 15000 });
    if (await page.locator('.cbt-qtime').count()) throw new Error('Auto next is off but the question clock shows');
    // JEE Main CBT rules: a choice counts once it is saved with SAVE & NEXT
    const saveNext = () => page.getByRole('button', { name: 'SAVE & NEXT', exact: true }).click();
    await page.locator('.cbt-opt', { hasText: /second option/ }).click(); await saveNext();            // Q1 key B
    await page.locator('.cbt-opt', { hasText: /Both statements are true/ }).click(); await saveNext(); // Q2 key A
    await page.locator('.cbt-opt', { hasText: /A is true but R is false/ }).first().click(); await saveNext();
    await page.waitForTimeout(1200);
    await page.reload(); await page.waitForTimeout(2500);
    await page.getByRole('button', { name: /Resume Test/ }).first().click();
    await page.waitForSelector('.cbt-root', { timeout: 15000 });
    if (await page.locator('.cbt-qtime').count()) throw new Error('Auto next came back on after resume');
    await page.getByRole('button', { name: 'SUBMIT', exact: true }).click();
    const answered = await page.$$eval('.cbt-sum tbody tr', rows => rows.reduce((t, r) => t + Number(r.children[2].textContent), 0));
    if (answered !== 3) throw new Error(`exam summary shows ${answered} answered, expected 3 after resume`);
  });
  await step('Student submits: result page with score and rank', async () => {
    await page.getByRole('button', { name: /Yes, submit/ }).click();
    for (let i = 0; i < 20 && !(await page.locator('text=Quiz Results & Analytics').count()); i++) {
      const cont = page.getByRole('button', { name: /View|Continue|Results|See/i });
      if (await cont.count()) await cont.first().click().catch(() => {});
      await sleep(700);
    }
    await page.waitForSelector('text=Quiz Results & Analytics', { timeout: 5000 });
    const body = await page.locator('body').innerText();
    if (!/12 \/ 60 marks/i.test(body)) throw new Error('expected 12 / 60 marks (3 correct × 4, 15 questions)');
  });
  await step('Response sheet PDF downloads', async () => {
    const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 20000 }), page.getByRole('button', { name: /Response Sheet PDF/ }).click()]);
    const p = await dl.path(); if (fs.statSync(p).size < 1000) throw new Error('PDF too small');
  });
  await step('Student sees the solution PDF button', async () => {
    await page.getByRole('button', { name: /View Detailed Solutions/ }).waitFor({ timeout: 5000 });
  });
  await step('My Progress opens', async () => {
    await page.getByRole('button', { name: /Home/ }).first().click(); await page.waitForTimeout(1200);
    await page.getByRole('button', { name: /My Progress/ }).first().click();
    await page.waitForSelector('text=/My Progress/', { timeout: 10000 });
    await page.waitForSelector('text=/E2E JEE Main Mock|tests? taken|score/i', { timeout: 10000 });
  });
  await step('Mistake Notebook lists the wrong / skipped questions', async () => {
    await page.getByRole('button', { name: /Home/ }).first().click(); await page.waitForTimeout(1000);
    await page.getByRole('button', { name: /Mistake Notebook/ }).first().click();
    await page.waitForSelector('text=Mistake Notebook', { timeout: 8000 });
    await page.waitForSelector('text=/Revise|due/i', { timeout: 8000 });
  });
  await step('Student sees the notice', async () => {
    await page.getByRole('button', { name: /Home/ }).first().click(); await page.waitForTimeout(1000);
    await page.getByRole('button', { name: /Notices/ }).first().click();
    await page.waitForSelector('text=E2E notice: test on Sunday', { timeout: 8000 });
  });

  await step('3 students submit at the same moment: ranks are correct', async () => {
    const stamp = Date.now() % 100000;
    const people = [0, 1, 2].map(i => ({ name: `Rank ${i}`, email: `rank${i}_${stamp}@test.com`, password: 'Kota#Phy42' }));
    for (const p of people) await api('POST', '/auth/register', null, { ...p, role: 'student' });
    const toks = await Promise.all(people.map(p => tok(p.email, p.password)));
    const full = await api('GET', `/quizzes/${quiz.id}`, adminTok);
    const qs = full.questions;
    const starts = await Promise.all(toks.map(t => api('POST', `/quizzes/${quiz.id}/start-attempt`, t)));
    // student i answers the first (i+1)*3 MCQs correctly: more correct → better rank
    const bodies = [0, 1, 2].map(i => ({ time_taken_sec: 600, answers: qs.filter(q => q.question_type !== 'numerical').slice(0, (i + 1) * 3).map(q => ({ question_id: q.id, selected_option: q.correct_answer, time_taken_sec: 20 })) }));
    await Promise.all(toks.map((t, i) => api('POST', `/sessions/${starts[i].session_id}/submit`, t, bodies[i])));
    const lb = await api('GET', `/sessions/${starts[0].session_id}/leaderboard`, toks[0]);
    const mine = people.map(p => lb.find(e => e.student_name === p.name));
    const ranks = mine.map(e => e && e.rank);
    if (!(ranks[2] < ranks[1] && ranks[1] < ranks[0])) throw new Error('ranks ' + JSON.stringify(ranks));
  });

  await signOut().catch(() => {});
  await step('Admin deletes the test (type the name) and students no longer see it', async () => {
    await login('admin', 'admin@quizee.com', 'Admin@123');
    const card = page.locator('div', { has: page.locator(`text=${TITLE}`) }).filter({ has: page.getByRole('button', { name: 'Delete' }) }).last();
    await card.getByRole('button', { name: 'Delete' }).click();
    await page.getByPlaceholder(TITLE).fill(TITLE);
    await page.getByRole('button', { name: /Delete forever/ }).click(); await page.waitForTimeout(2000);
    const st = await tok(STUDENT.email, STUDENT.pass);
    const list = await api('GET', '/quizzes/published', st);
    if (list.some(q => q.id === quiz.id)) throw new Error('still visible to students');
    const hist = await api('GET', '/sessions/attempts/my', st);
    if (hist.some(a => a.quiz_id === quiz.id)) throw new Error('still in the student history');
  });

  if (process.env.E2E_CSP) await step('No Content-Security-Policy violations on any page', async () => {
    if (cspViolations.length) throw new Error(cspViolations.length + ' blocked: ' + [...new Set(cspViolations)].join(' || '));
  });

  fs.writeFileSync('/tmp/e2e_state.json', JSON.stringify(STUDENT));
  await b.close();
  console.log('\n' + results.filter(r => r[0] === 'PASS').length + '/' + results.length + ' passed');
})();
