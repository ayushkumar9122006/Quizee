# Lab load test, 7 Dec 2026

**A lab run, not production.** This is a local copy on a cloud container (4 × Intel Xeon 2.10 GHz, 15 GB RAM),
with the API **pinned to one CPU core** (`taskset -c 3`, one uvicorn process, the same start command as Render),
on local Postgres 16. Render's free plan has 0.1 CPU and Starter has 0.5, so expect lower numbers there.
Network latency to Singapore is not included.

Data: 500 students, 3 past tests with results (37,500 answers each), 1 live JEE Main paper with 75 questions.
Commands: `run_ladder.sh` (k6 v0.55.0). Raw k6 output: `n<N>_<step>.txt` / `.json`; API CPU / RAM and
database connections every 2 s: `n<N>_resources.txt`; rank check: `n<N>_ranks.txt`.

| Students | Step | Requests | p50 | p95 | p99 | Errors | Peak API CPU | Peak RAM | Peak DB conns |
|---|---|---|---|---|---|---|---|---|---|
| 50 | login (50 in 60 s) | 51 | 274 ms | 296 ms | 317 ms | 0 % | | | |
| 50 | exam traffic (5 req/s, 2 min) | 601 | 24 ms | 35 ms | 117 ms | 0 % | | | |
| 50 | submit (all within 30 s) | 50 | 70 ms | 126 ms | 179 ms | 0 % | 49 % | 151 MB | 21 |
| 100 | login | 100 | 275 ms | 300 ms | 318 ms | 0 % | | | |
| 100 | exam traffic (10 req/s) | 1,200 | 24 ms | 35 ms | 122 ms | 0 % | | | |
| 100 | submit | 100 | 74 ms | 150 ms | 246 ms | 0 % | 61 % | 161 MB | 22 |
| 250 | login | 251 | 3.65 s | 6.49 s | 6.75 s | 0 % | | | |
| 250 | exam traffic (25 req/s) | 3,001 | 23 ms | 81 ms | 159 ms | 0 % | | | |
| 250 | submit | 250 | 96 ms | 558 ms | 829 ms | 0 % | 103 % | 169 MB | 22 |
| 500 | login (500 in 60 s) | 346 started* | 25.2 s | 46.2 s | 48.3 s | 0 % | | | |
| 500 | exam traffic (50 req/s) | 6,001 | 1.69 s | 3.14 s | 3.28 s | 0 % | | | |
| 500 | submit | 500 | 1.28 s | 2.85 s | 3.44 s | 0 % | 104 % | 208 MB | 31 |

CPU is per level (100 % = the one core is full). \*k6 hit its 400 virtual-user limit, so 154 of the 500 logins
were never sent; none that were sent failed.

**Scores and ranks were correct at every level** (`check_ranks.py`): every submit stored once, each score equals the
sum of its marks, ranks exactly 1..N in the right order, `attempts.rank` = leaderboard rank.

## What this shows

- **One core comfortably serves 250 students writing a test** (exam traffic p95 81 ms, submit p95 0.56 s).
- **At 500 students one core is full**: nothing fails, but requests wait 1–3 s. Use 2 cores (or 2 processes) for 500.
- **Log-in is the bottleneck at exam start:** bcrypt allows about **3.8 log-ins per second per core**. 500 students
  logging in within the same minute need 2+ minutes on one core. Ask students to log in 10 minutes early, or add CPU.

## Bugs found by this run (both fixed before these numbers)

1. **Simultaneous first Start on a new test** created several sessions; after that every Start failed with 500.
2. **Login storm:** each log-in held a database connection while waiting for bcrypt; at 500 log-ins a minute the pool
   ran out and 28.5 % of log-ins failed with 500 after 30 s (first run, kept for comparison in the commit history).
