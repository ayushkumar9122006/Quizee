"""After submit.js: check every submit was stored once, scores add up, and ranks are right.

    LOAD_DSN=postgresql://user:pass@localhost:5432/qf_load EXPECT=500 python check_ranks.py

Checks, for the live test of seed_out.json:
  1. EXPECT attempts are submitted (no lost submit), each student at most once;
  2. one leaderboard row per submitted attempt;
  3. each attempt's score = the sum of its answers' marks;
  4. ranks are exactly 1..N, in the order score high → low, then time, then submit time, then student id;
  5. attempts.rank equals the leaderboard rank.
Exit 0 when all pass.
"""
import asyncio
import json
import os
import sys

import asyncpg

P = os.path.dirname(os.path.abspath(__file__))


async def main() -> int:
    live = json.load(open(os.path.join(P, "seed_out.json")))["live_quiz"]
    expect = int(os.getenv("EXPECT", "0"))
    db = await asyncpg.connect(os.environ["LOAD_DSN"])
    att = await db.fetch("""
        select a.id, a.student_id, a.score, a.rank, a.status,
               coalesce((select sum(marks_awarded) from answers x where x.attempt_id = a.id), 0) as marks
        from attempts a join quiz_sessions s on s.id = a.session_id where s.quiz_id = $1""", live)
    board = await db.fetch("""
        select l.student_id, l.score, l.rank, l.time_taken_sec, l.submitted_at
        from leaderboard l join quiz_sessions s on s.id = l.session_id where s.quiz_id = $1""", live)
    await db.close()

    problems = []
    done = [a for a in att if a["status"] in ("submitted", "auto_submitted")]
    if expect and len(done) != expect:
        problems.append(f"{len(done)} submitted attempts, expected {expect}")
    if len({a["student_id"] for a in att}) != len(att):
        problems.append("a student has two attempts")
    if len(board) != len(done):
        problems.append(f"{len(board)} leaderboard rows for {len(done)} submitted attempts")
    bad_sum = [a["id"] for a in done if abs(float(a["score"]) - float(a["marks"])) > 1e-6]
    if bad_sum:
        problems.append(f"{len(bad_sum)} attempts whose score is not the sum of their marks")
    order = sorted(board, key=lambda r: (-float(r["score"]), r["time_taken_sec"] or 0, r["submitted_at"], r["student_id"]))
    want = {r["student_id"]: i for i, r in enumerate(order, 1)}
    wrong = [r for r in board if r["rank"] != want[r["student_id"]]]
    if wrong:
        problems.append(f"{len(wrong)} leaderboard ranks differ from the expected order")
    by_student = {r["student_id"]: r["rank"] for r in board}
    mismatch = [a for a in done if a["rank"] != by_student.get(a["student_id"])]
    if mismatch:
        problems.append(f"{len(mismatch)} attempts.rank differ from the leaderboard")

    print(f"submitted {len(done)}, leaderboard {len(board)}, ranks 1..{len(board)}")
    for p in problems:
        print("PROBLEM:", p)
    print("RANKS OK" if not problems else "RANKS WRONG")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
