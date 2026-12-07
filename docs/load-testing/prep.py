"""Mint JWTs for all load students (skips bcrypt), reset the live quiz, pre-start attempts.
Writes tokens.json: [{token, session_id, qids}] for k6."""
import asyncio, json, os, sys, asyncpg, httpx
from datetime import timedelta
import jwt
from datetime import datetime

P = os.path.dirname(os.path.abspath(__file__))
SECRET = os.environ["LOAD_SECRET"]          # the SECRET_KEY the load-test API was started with
BASE = sys.argv[1] if len(sys.argv) > 1 else os.getenv("LOAD_API", "http://127.0.0.1:8000")
DSN = os.environ["LOAD_DSN"]                # local database only
live = json.load(open(f"{P}/seed_out.json"))["live_quiz"]


def tok(uid, role):
    exp = datetime.utcnow() + timedelta(hours=12)
    return jwt.encode({"sub": uid, "role": role, "exp": exp, "type": "access"}, SECRET, algorithm="HS256")


async def main():
    db = await asyncpg.connect(DSN)
    # wipe previous live-quiz attempts so every student can start fresh
    sids = [r["id"] for r in await db.fetch("select id from quiz_sessions where quiz_id=$1", live)]
    if sids:
        await db.execute("delete from leaderboard where session_id = any($1::varchar[])", sids)
        await db.execute("delete from answers where attempt_id in (select id from attempts where session_id = any($1::varchar[]))", sids)
        await db.execute("delete from attempts where session_id = any($1::varchar[])", sids)
    limit = int(os.getenv("N", "0")) or None         # prepare only the first N students
    users = await db.fetch("select id, email from users where email like 's%@loadtest.in' order by email limit $1", limit)
    admin = await db.fetchrow("select id from users where email='admin@loadtest.in'")
    await db.close()
    out = []
    lim = asyncio.Semaphore(20)
    async with httpx.AsyncClient(base_url=BASE, timeout=120) as c:
        async def start(u):
            t = tok(u["id"], "student")
            async with lim:
                r = await c.post(f"/quizzes/{live}/start-attempt", headers={"Authorization": f"Bearer {t}"})
            r.raise_for_status()
            d = r.json()
            return {"token": t, "session_id": d["session_id"]}
        out = await asyncio.gather(*[start(u) for u in users])
        q = (await c.get(f"/quizzes/{live}", headers={"Authorization": f"Bearer {out[0]['token']}"})).json()
        qs = [{"id": x["id"], "type": x.get("question_type") or x.get("type"), "n": len(x.get("options") or [])} for x in q["questions"]]
    json.dump({"live": live, "admin": tok(admin["id"], "admin"), "questions": qs, "students": out}, open(f"{P}/tokens.json", "w"))
    print("prepared", len(out), "students; questions", len(qs), qs[:2], [k for k in q["questions"][0].keys()])

asyncio.run(main())
