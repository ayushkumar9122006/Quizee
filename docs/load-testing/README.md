# Load testing

Results are in `../QuiZee-Load-Test-Report.pdf`. The plan of fixes is in `../LAUNCH_PLAN.md`.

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
