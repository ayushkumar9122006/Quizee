"""JEE Advanced Paper 1 + Paper 2: link, combined score / rank / percentile, unlink. SQLite."""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from fastapi import HTTPException
from models.all_models import Base, User, Quiz, QuizSession, Attempt
from routers.quiz import link_papers, combined_result, PaperLinkIn


async def main():
    eng = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    async with eng.begin() as c:
        await c.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=eng, class_=AsyncSession, expire_on_commit=False)
    async with sf() as db:
        admin = User(name="A", email="a@t", hashed_password="x", role="admin")
        s1, s2, s3 = (User(name=n, email=f"{n}@t", hashed_password="x", role="student") for n in ("s1", "s2", "s3"))
        db.add_all([admin, s1, s2, s3]); await db.commit()
        p1 = Quiz(title="Adv Paper 1", creator_id=admin.id, status="published", category="jee_advanced", total_marks=180)
        p2 = Quiz(title="Adv Paper 2", creator_id=admin.id, status="published", category="jee_advanced", total_marks=180)
        db.add_all([p1, p2]); await db.commit()
        sess = {}
        for q in (p1, p2):
            sess[q.id] = QuizSession(quiz_id=q.id, status="active"); db.add(sess[q.id])
        await db.flush()
        # s1: 100 + 90 = 190; s2: 120 + 80 = 200; s3 only Paper 1 (150)
        for st, q, sc in ((s1, p1, 100), (s1, p2, 90), (s2, p1, 120), (s2, p2, 80), (s3, p1, 150)):
            db.add(Attempt(session_id=sess[q.id].id, student_id=st.id, status="submitted", score=sc, total_marks=180, time_taken_sec=10000))
        await db.commit()

        assert (await combined_result(p1.id, db, s1)) == {"linked": False}
        try:
            await link_papers(p1.id, PaperLinkIn(partner_id=p1.id), db, admin); raise SystemExit("linked to itself")
        except HTTPException as e:
            assert e.status_code == 400
        await link_papers(p1.id, PaperLinkIn(partner_id=p2.id), db, admin); await db.commit()
        assert (p1.paper_no, p2.paper_no) == (1, 2) and p1.paper_group == p2.paper_group

        r1 = await combined_result(p2.id, db, s1)
        assert r1["complete"] and r1["score"] == 190 and r1["total_marks"] == 360 and r1["rank"] == 2 and r1["participants"] == 2, r1
        assert r1["percentile"] == 50.0 and r1["topper_score"] == 200
        r2 = await combined_result(p1.id, db, s2)
        assert r2["rank"] == 1 and r2["percentile"] == 100.0
        r3 = await combined_result(p1.id, db, s3)          # only Paper 1 written: no combined yet
        assert r3["linked"] and not r3["complete"] and r3["papers"][0]["score"] == 150 and r3["papers"][1]["score"] is None

        await link_papers(p1.id, PaperLinkIn(partner_id=None), db, admin); await db.commit()
        assert p1.paper_group is None and p2.paper_group is None
    await eng.dispose()
    print("test_linked_papers PASSED")

asyncio.run(main())
