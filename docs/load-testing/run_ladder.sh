#!/usr/bin/env bash
# Lab load-test ladder: 50 / 100 / 250 / 500 students on a LOCAL copy (never production).
#
#   LOAD_DSN=postgresql://user:pass@localhost:5432/qf_load LOAD_SECRET=<API's SECRET_KEY> API_PID=<uvicorn pid> \
#   OUT=results/2026-12-07 bash run_ladder.sh
#
# Needs: k6 on PATH, the API running on LOAD_API (default http://127.0.0.1:8000) with that SECRET_KEY,
# seed.py already run with N_STUDENTS >= the largest level. For each level it runs:
#   login.js  (N real logins spread over 60 s)
#   prep.py   (each student starts the live test and loads it)
#   exam.js   (autosave / polling traffic for EXAM_SEC seconds at N/10 requests per second)
#   submit.js (all N submit within 30 s), then check_ranks.py
# and samples API CPU / memory and Postgres connections every 2 s.
set -u
cd "$(dirname "$0")"
LEVELS=${LEVELS:-"50 100 250 500"}
EXAM_SEC=${EXAM_SEC:-120}
OUT=${OUT:-results/$(date +%F)}
API=${LOAD_API:-http://127.0.0.1:8000}
mkdir -p "$OUT"
{ echo "date: $(date -Is)"; echo "cpu: $(nproc) cores, $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2)"; free -h | head -2;
  echo "api: $API pid ${API_PID:-?} (cpu affinity: $(taskset -pc "${API_PID:-1}" 2>/dev/null | cut -d: -f2))"; } > "$OUT/machine.txt"

sample() {   # $1 = file; runs until killed. cpu% = API process CPU over the last 2 s (100 = one full core)
  local hz ticks prev now
  hz=$(getconf CLK_TCK)
  prev=$(awk '{print $14 + $15}' "/proc/${API_PID:-1}/stat" 2>/dev/null || echo 0)
  while true; do
    sleep 2
    now=$(awk '{print $14 + $15}' "/proc/${API_PID:-1}/stat" 2>/dev/null || echo 0)
    ticks=$((now - prev)); prev=$now
    rss=$(awk '/VmRSS/ {printf "%d", $2/1024}' "/proc/${API_PID:-1}/status" 2>/dev/null)
    conns=$(psql "${LOAD_DSN/+asyncpg/}" -Atc "select count(*) from pg_stat_activity where datname = current_database()" 2>/dev/null)
    echo "$(date +%s) cpu%=$((ticks * 100 / (2 * hz))) rss_mb=$rss db_conns=$conns" >> "$1"
  done
}

for N in $LEVELS; do
  echo "=== $N students ==="
  sample "$OUT/n${N}_resources.txt" & SP=$!
  k6 run -q -e BASE="$API" -e RATE="$N" -e UNIT=60s -e DUR=60 -e STUDENTS="$N" --summary-export "$OUT/n${N}_login.json" login.js > "$OUT/n${N}_login.txt" 2>&1
  N=$N python prep.py "$API" > "$OUT/n${N}_prep.txt" 2>&1 || { echo "prep failed"; kill $SP; break; }
  RATE=$(( (N + 9) / 10 ))
  k6 run -q -e BASE="$API" -e RATE="$RATE" -e DUR="$EXAM_SEC" -e VUS=$(( N > 300 ? N : 300 )) --summary-export "$OUT/n${N}_exam.json" exam.js > "$OUT/n${N}_exam.txt" 2>&1
  k6 run -q -e BASE="$API" -e N="$N" -e SPREAD=30 --summary-export "$OUT/n${N}_submit.json" submit.js > "$OUT/n${N}_submit.txt" 2>&1
  EXPECT=$N python check_ranks.py > "$OUT/n${N}_ranks.txt" 2>&1
  kill $SP 2>/dev/null
  tail -1 "$OUT/n${N}_ranks.txt"
done
echo "results in $OUT"
