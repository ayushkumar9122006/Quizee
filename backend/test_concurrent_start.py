"""Many students press Start on a brand-new test at the same moment: one session, everyone gets in.

Needs a LOCAL Postgres in DATABASE_URL (alembic upgrade head). Run:  python test_concurrent_start.py

Before the fix each simultaneous first start could create its own quiz session; after that every
start-attempt for the test failed with 500 (MultipleResultsFound) and ranks split across sessions.
"""
import asyncio
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import httpx  # noqa: E402
from sqlalchemy import select, func, delete  # noqa: E402

N = 25


async def main():
    from main import app
    from database.config import AsyncSessionLocal, engine
    from models.all_models import User, QuizSession, Attempt, Quiz
    from utils.security import create_access_token, hash_password

    if engine.dialect.name != "postgresql":
        print("SKIPPED: needs Postgres")
        sys.exit(77)

    tag = uuid.uuid4().hex[:8]
    async with AsyncSessionLocal() as db:
        admin = User(email=f"admin_{tag}@cs.test", name="CS Admin", hashed_password=hash_password("Kota#Phy42"), role="admin")
        students = [User(email=f"s{i}_{tag}@cs.test", name=f"Student {i}", hashed_password="x", role="student") for i in range(N)]
        db.add_all([admin, *students])
        await db.commit()
        ids = [admin.id] + [s.id for s in students]
    tok = {uid: create_access_token({"sub": uid}) for uid in ids}
    H = lambda uid: {"Authorization": "Bearer " + tok[uid]}  # noqa: E731

    quiz_id = None
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", timeout=60) as c:
            q = {"order_index": 0, "section": "Physics", "subject": "Physics", "text": "2 + 2 = ?", "question_type": "single_correct",
                 "correct_answer": 1, "positive_marks": 4, "negative_marks": 1,
                 "options": [{"order_index": j, "text": t} for j, t in enumerate(["3", "4", "5", "6"])]}
            r = await c.post("/quizzes/", headers=H(admin.id), json={"title": f"Concurrent start {tag}", "total_duration_minutes": 10,
                                                                     "time_per_q_sec": 60, "questions": [q]})
            assert r.status_code in (200, 201), r.text
            quiz_id = r.json()["id"]
            assert (await c.post(f"/quizzes/{quiz_id}/publish", headers=H(admin.id))).status_code == 200

            # everyone at once (first start of this test)
            rs = await asyncio.gather(*[c.post(f"/quizzes/{quiz_id}/start-attempt", headers=H(s.id)) for s in students])
            codes = [x.status_code for x in rs]
            assert codes == [200] * N, codes
            sids = {x.json()["session_id"] for x in rs}
            assert len(sids) == 1, f"{len(sids)} sessions"
            print(f"✓ 1. {N} simultaneous first starts → all 200, one session")

            async with AsyncSessionLocal() as db:
                n_sess = (await db.execute(select(func.count()).select_from(QuizSession).where(QuizSession.quiz_id == quiz_id))).scalar()
                n_att = (await db.execute(select(func.count()).select_from(Attempt).where(Attempt.session_id == sids.pop()))).scalar()
            assert n_sess == 1 and n_att == N, (n_sess, n_att)
            print(f"✓ 2. database: 1 session, {N} attempts")

            # pressing Start again resumes the same attempt
            again = await c.post(f"/quizzes/{quiz_id}/start-attempt", headers=H(students[0].id))
            assert again.status_code == 200 and again.json()["attempt_id"] == rs[0].json()["attempt_id"], again.text
            print("✓ 3. Start again → same attempt (resume)")

            # a database that already has a duplicate session (made before the fix) keeps working
            async with AsyncSessionLocal() as db:
                db.add(QuizSession(quiz_id=quiz_id, status="active", max_students=1000))
                await db.commit()
            again = await c.post(f"/quizzes/{quiz_id}/start-attempt", headers=H(students[1].id))
            assert again.status_code == 200 and again.json()["attempt_id"] == rs[1].json()["attempt_id"], again.text
            async with AsyncSessionLocal() as db:
                late = User(email=f"late_{tag}@cs.test", name="Late", hashed_password="x", role="student")
                db.add(late)
                await db.commit()
                ids.append(late.id)
            tok[late.id] = create_access_token({"sub": late.id})
            r = await c.post(f"/quizzes/{quiz_id}/start-attempt", headers=H(late.id))
            assert r.status_code == 200 and r.json()["session_id"] == rs[0].json()["session_id"], r.text
            print("✓ 4. with a leftover duplicate session: resume still works and new students join the first session")
    finally:
        async with AsyncSessionLocal() as db:
            if quiz_id:
                await db.execute(delete(Quiz).where(Quiz.id == quiz_id))
            await db.execute(delete(User).where(User.id.in_(ids)))
            await db.commit()
        await engine.dispose()
    print("\n🎉 CONCURRENT START TEST PASSED")


if __name__ == "__main__":
    asyncio.run(main())
