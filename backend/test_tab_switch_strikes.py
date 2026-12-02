"""Tab-switch strikes are stored on the attempt: max of client counts, capped at 3, frozen after submit."""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from models.all_models import Base, User, Quiz, QuizSession, Attempt
from routers.session import record_strikes
from schemas.session import StrikesIn


async def main():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with sf() as db:
        admin = User(name="A", email="a@t.com", hashed_password="x", role="admin")
        st = User(name="S", email="s@t.com", hashed_password="x", role="student")
        db.add_all([admin, st]); await db.commit()
        quiz = Quiz(title="T", creator_id=admin.id, status="published", time_per_q_sec=60)
        db.add(quiz); await db.commit()
        sess = QuizSession(quiz_id=quiz.id, status="active")
        db.add(sess); await db.commit()
        att = Attempt(session_id=sess.id, student_id=st.id, status="in_progress")
        db.add(att); await db.commit()

        assert (await record_strikes(sess.id, StrikesIn(count=1), db, st)).tab_switches == 1
        assert (await record_strikes(sess.id, StrikesIn(count=2), db, st)).tab_switches == 2
        # a stale / retried lower count never lowers it
        assert (await record_strikes(sess.id, StrikesIn(count=1), db, st)).tab_switches == 2
        assert (await record_strikes(sess.id, StrikesIn(count=3), db, st)).tab_switches == 3
        att.status = "submitted"; await db.commit()
        assert (await record_strikes(sess.id, StrikesIn(count=0), db, st)).tab_switches == 3
        try:
            StrikesIn(count=4); raise SystemExit("count 4 should be rejected")
        except ValueError:
            pass
    await engine.dispose()
    print("test_tab_switch_strikes PASSED")

asyncio.run(main())
