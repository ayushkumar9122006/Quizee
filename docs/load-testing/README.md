# Load testing

Results are in `../QuiZee-Load-Test-Report.pdf` (first tests) and `results/2026-12-07/` (lab ladder 50 / 100 / 250 / 500 with `run_ladder.sh`). The plan of fixes is in `../LAUNCH_PLAN.md`.

## Live site (safe, read-only)
`quizee-live-loadtest.js`: one student account logs in once, then up to MAX virtual students load the dashboard and, optionally, a paper.

```
k6 run -e BASE=https://quizee-backend-sg.onrender.com -e EMAIL=<dummy student> -e PASSWORD=<password> -e MAX=50 -e QUIZ_ID=<quiz id> quizee-live-loadtest.js
```

To get a quiz ID, run this in the Neon SQL Editor:
`select id, title from quizzes where status = 'published' order by created_at desc limit 5;`

## Lab tests (local copy only, never against production)
- `seed.py`: creates database `qf_load` with 2,000 students, a JEE paper and 3 past tests. Paths inside point at a scratch folder; edit them first.
- `prep.py`: mints tokens and starts an attempt for every student, writing `tokens.json`.
- `exam.js`: the traffic mix while writing a test, at a fixed rate (`RATE`, `DUR`).
- `submit.js`: N students submit within SPREAD seconds (the deadline spike).
- `login.js`: a login storm at RATE logins per second.

## Repeatable plan: 50 / 100 / 250 / 500 students

Run this on a **local copy or a staging copy**, never on production. Use the same machine size each time, and write it down next to the results.

1. **Set up.** Use an empty database, then run `alembic upgrade head`, then `seed.py` in this folder (one JEE paper plus students). Start the API with the same start command as Render.
2. **For each level N = 50, 100, 250, 500**, in this order (stop if the error rate goes above 1 %):
   1. `login.js`: N logins spread over 60 s. Each student uses their own email; the login limit counts wrong passwords per email, so correct logins are never blocked.
   2. `prep.py`: start an attempt for each student. This covers test start and question fetch.
   3. `exam.js`: autosave traffic from N students for 10 minutes. This covers answer updates.
   4. `submit.js`: all N submit within 30 s (the deadline spike). Afterwards, check that every attempt is submitted and that the ranks are 1..N with no gaps.
3. **Record for each step:**
   - p50 / p95 / p99 response time;
   - requests per second;
   - error rate;
   - API CPU and memory;
   - Postgres connections in use (`select count(*) from pg_stat_activity`);
   - for the submit step, whether scores and ranks are correct.
4. **Save the k6 summaries** (`--summary-export`) and the machine size together in a dated folder, so every number in the README can be traced to a run.

There are no WebSockets, so there are no socket disconnects to measure; the live parts use polling (counted in `exam.js`).
