"""My Progress is split by test type: a short formula test is not mixed with full JEE Main papers,
and the out-of-300 target / JEE Main percentile estimate is only shown for full JEE Main papers.
Runs on SQLite in memory (same seed as test_progress_stats.py)."""
import asyncio, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from sqlalchemy import select
from models.all_models import Base, Quiz
from services import progress_service as ps

import importlib.util
spec = importlib.util.spec_from_file_location("tps_seed", os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_progress_stats.py"))
src = open(spec.origin).read().split("\nasyncio.run(main())")[0]
seed_mod = {"__file__": spec.origin, "__name__": "tps_seed"}
exec(compile(src, spec.origin, "exec"), seed_mod)
seed = seed_mod["seed"]


async def main():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with sf() as db:
        studs = await seed(db, random.Random(7))
        quizzes = (await db.execute(select(Quiz).order_by(Quiz.created_at))).scalars().all()
        quizzes[3].category = "formula"          # the latest test is a formula test
        quizzes[2].category = "part_syllabus"
        await db.commit()
        s = studs[0]                              # wrote all 4 tests

        # default = JEE Main (even though the latest test is a formula test)
        v = await ps.student_progress(db, s.id)
        assert v["category"] == "jee_main", v["category"]
        counts = {c["id"]: c["tests"] for c in v["categories"]}
        assert counts == {"jee_main": 2, "part_syllabus": 1, "formula": 1, "jee_advanced": 0}, counts
        assert v["tests_taken"] == 2 and v["target"] is not None
        assert all(t["estimated_jee_percentile"] is not None for t in v["timeline"])
        assert {t["quiz_title"] for t in v["timeline"]} == {"Mock 0", "Mock 1"}

        # formula page: only the formula test, no 300-mark target / JEE percentile
        f = await ps.student_progress(db, s.id, category="formula")
        assert f["category"] == "formula" and f["tests_taken"] == 1, (f["category"], f["tests_taken"])
        assert f["target"] is None
        assert [t["quiz_title"] for t in f["timeline"]] == ["Mock 3"]
        assert f["timeline"][0]["estimated_jee_percentile"] is None
        assert f["range"]["tests_total"] == 1

        p = await ps.student_progress(db, s.id, category="part_syllabus")
        assert p["tests_taken"] == 1 and p["target"] is None

        # empty category: page with 0 tests, still lists the tabs
        a = await ps.student_progress(db, s.id, category="jee_advanced")
        assert a["tests_taken"] == 0 and a["category"] == "jee_advanced" and len(a["categories"]) == 4

        # weak-chapter practice still looks at every test
        al = await ps.student_progress(db, s.id, category="all")
        assert al["tests_taken"] == 4

        # a student who wrote only a formula test: default page is the formula page
        only_formula = studs[8]   # wrote only test 0 (9 - t students per test)
        quizzes[0].category = "formula"; await db.commit()
        o = await ps.student_progress(db, only_formula.id)
        assert o["category"] == "formula" and o["tests_taken"] == 1, (o["category"], o["tests_taken"])

        # result page of a formula test: no out-of-300 target block
        from models.all_models import Attempt, QuizSession
        att = (await db.execute(select(Attempt.id).join(QuizSession, Attempt.session_id == QuizSession.id)
                                .where(QuizSession.quiz_id == quizzes[3].id, Attempt.student_id == s.id))).scalar_one()
        r = await ps.attempt_report(db, att)
        assert r["category"] == "formula" and r["target"] is None
        att1 = (await db.execute(select(Attempt.id).join(QuizSession, Attempt.session_id == QuizSession.id)
                                 .where(QuizSession.quiz_id == quizzes[1].id, Attempt.student_id == s.id))).scalar_one()
        assert (await ps.attempt_report(db, att1))["target"] is not None
    await engine.dispose()
    print("test_progress_categories PASSED")

asyncio.run(main())
