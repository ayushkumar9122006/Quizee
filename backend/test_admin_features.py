"""Tests per plan (audience), admin user list + delete, and the test planner per plan. SQLite."""
import asyncio, io, os, sys
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from sqlalchemy import select, event
from fastapi import HTTPException, UploadFile
from database.config import settings
from models.all_models import Base, User, Quiz, QuizSession, Attempt, Payment, TestPlan
from routers.quiz import published_quizzes, get_one, start_quiz_attempt
from routers import admin_users, test_plans


async def main():
    eng = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    event.listen(eng.sync_engine, "connect", lambda c, r: c.execute("PRAGMA foreign_keys=ON"))
    async with eng.begin() as c:
        await c.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=eng, class_=AsyncSession, expire_on_commit=False)
    async with sf() as db:
        now = datetime.utcnow()
        admin = User(name="Admin", email="a@t", hashed_password="x", role="admin")
        admin2 = User(name="Admin Two", email="a2@t", hashed_password="x", role="admin")
        trial = User(name="Trial", email="t@t", hashed_password="x", role="student")
        main_ = User(name="Main", email="m@t", hashed_password="x", role="student", access_until=now + timedelta(days=20), advanced_until=now - timedelta(days=5))
        adv = User(name="Adv", email="v@t", hashed_password="x", role="student", access_until=now - timedelta(days=1), advanced_until=now + timedelta(days=25))
        db.add_all([admin, admin2, trial, main_, adv]); await db.commit()
        db.add_all([Payment(user_id=main_.id, amount_paise=9900, plan="main", status="paid"),
                    Payment(user_id=adv.id, amount_paise=19900, plan="advanced", status="paid")])
        qa = Quiz(title="For all", creator_id=admin.id, status="published", audience="all")
        qm = Quiz(title="Main only", creator_id=admin.id, status="published", audience="main")
        qv = Quiz(title="Advanced only", creator_id=admin.id, status="published", audience="advanced", category="jee_advanced")
        db.add_all([qa, qm, qv]); await db.commit()
        ids = {"all": qa.id, "main": qm.id, "adv": qv.id}

        # 1. Payments off: everyone sees every test
        settings.payments_enabled_flag = False
        assert len(await published_quizzes(db, main_)) == 3

        # 2. Payments on: trial sees all; Main sees all + main; Advanced sees all + advanced
        settings.payments_enabled_flag, settings.razorpay_key_id, settings.razorpay_key_secret = True, "k", "s"
        titles = lambda cards: sorted(c["title"] for c in cards)
        assert titles(await published_quizzes(db, trial)) == ["Advanced only", "For all", "Main only"]
        assert titles(await published_quizzes(db, main_)) == ["For all", "Main only"]
        assert titles(await published_quizzes(db, adv)) == ["Advanced only", "For all"]
        assert len(await published_quizzes(db, admin)) == 3
        for user, qid in ((main_, ids["adv"]), (adv, ids["main"])):
            for fn in (lambda: get_one(qid, db, user), lambda: start_quiz_attempt(qid, db, user)):
                try:
                    await fn(); raise SystemExit("hidden test opened")
                except HTTPException as e:
                    assert e.status_code == 403, e
        await db.rollback()
        admin = (await db.execute(select(User).where(User.email == "a@t"))).scalar_one()

        # 3. Test planner: per plan
        pdf = UploadFile(io.BytesIO(b"%PDF-1.4 test"), filename="plan.pdf", headers={"content-type": "application/pdf"})
        await test_plans.upload_plan("Main schedule", "main", "", pdf, db, admin)
        await test_plans.upload_plan("Advanced schedule", "advanced", "Tests every Sunday", None, db, admin)
        await test_plans.upload_plan("For everyone", "all", "Holiday on 1 Jan", None, db, admin)
        await db.commit()
        names = lambda rows: sorted(r["title"] for r in rows)
        main_ = (await db.execute(select(User).where(User.email == "m@t"))).scalar_one()
        adv = (await db.execute(select(User).where(User.email == "v@t"))).scalar_one()
        trial = (await db.execute(select(User).where(User.email == "t@t"))).scalar_one()
        admin = (await db.execute(select(User).where(User.email == "a@t"))).scalar_one()
        assert names(await test_plans.list_plans(db, main_)) == ["For everyone", "Main schedule"]
        assert names(await test_plans.list_plans(db, adv)) == ["Advanced schedule", "For everyone"]
        assert len(await test_plans.list_plans(db, trial)) == 3 and len(await test_plans.list_plans(db, admin)) == 3
        main_plan = next(r for r in await test_plans.list_plans(db, admin) if r["title"] == "Main schedule")
        resp = await test_plans.plan_file(main_plan["id"], db, main_)
        assert resp.body == b"%PDF-1.4 test" and resp.media_type == "application/pdf"
        try:
            await test_plans.plan_file(main_plan["id"], db, adv); raise SystemExit("other plan's file opened")
        except HTTPException as e:
            assert e.status_code == 403
        try:
            await test_plans.upload_plan("Empty", "all", "", None, db, admin); raise SystemExit("empty plan accepted")
        except HTTPException as e:
            assert e.status_code == 400

        # 4. Users: list, search, delete rules
        lst = await admin_users.list_users(1, 50, "", "", db, admin)
        assert lst["total"] == 5 and lst["counts"] == {"student": 3, "admin": 2}
        assert (await admin_users.list_users(1, 50, "adv", "", db, admin))["total"] == 1
        for uid, why in ((admin.id, "own account"), ):
            try:
                await admin_users.delete_user(uid, db, admin); raise SystemExit("deleted " + why)
            except HTTPException as e:
                assert e.status_code == 400
        # an admin who owns tests can't be deleted; one with none can
        try:
            await admin_users.delete_user(admin.id if False else (await db.execute(select(User).where(User.email == "a@t"))).scalar_one().id, db,
                                          (await db.execute(select(User).where(User.email == "a2@t"))).scalar_one())
            raise SystemExit("admin with tests deleted")
        except HTTPException as e:
            assert e.status_code == 400 and "created tests" in e.detail
        a2 = (await db.execute(select(User).where(User.email == "a2@t"))).scalar_one()
        await admin_users.delete_user(a2.id, db, admin)
        # a student with an attempt: gone with their attempts and payments
        sess = QuizSession(quiz_id=ids["all"], status="active"); db.add(sess); await db.flush()
        db.add(Attempt(session_id=sess.id, student_id=main_.id, status="submitted", score=10)); await db.commit()
        out = await admin_users.delete_user(main_.id, db, admin); await db.commit()
        assert out["deleted"]["tests_written"] == 1
        assert (await db.execute(select(User).where(User.email == "m@t"))).scalar_one_or_none() is None
        assert (await db.execute(select(Attempt))).first() is None
        assert (await db.execute(select(Payment).where(Payment.plan == "main"))).first() is None
        assert (await admin_users.list_users(1, 50, "", "", db, admin))["total"] == 3
    await eng.dispose()
    print("test_admin_features PASSED")

asyncio.run(main())
