"""
Auto-submitted / abandoned attempt with few or no saved answers: every unanswered question
counts as skipped (header counts add up to the number of questions).
Runs on SQLite in memory: python test_skipped_count.py
"""
import asyncio, os, sys
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from models.all_models import Base, User, Quiz, Question, QuizSession, Attempt
from schemas.session import AttemptSubmit, AnswerSubmit
from crud import session as cs


async def main():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with sf() as db:
        admin = User(name="A", email="a@t", hashed_password="x", role="admin")
        me = User(name="Me", email="me@t", hashed_password="x", role="student")
        db.add_all([admin, me]); await db.commit()
        qz = Quiz(title="Mock", creator_id=admin.id, status="published"); db.add(qz); await db.commit()
        qs = [Question(quiz_id=qz.id, order_index=i, section="Physics", text="q", subject="Physics",
                       positive_marks=4, negative_marks=1, question_type="single_correct", correct_answer=0)
              for i in range(5)]
        qs.append(Question(quiz_id=qz.id, order_index=5, section="Physics", text="no key", subject="Physics",
                           positive_marks=4, negative_marks=1, question_type="single_correct"))
        db.add_all(qs); await db.commit()
        sess = QuizSession(quiz_id=qz.id, status="active", started_at=datetime.utcnow()); db.add(sess); await db.commit()

        # 1. nothing saved at all
        a1 = Attempt(session_id=sess.id, student_id=me.id, status="in_progress", started_at=datetime.utcnow())
        db.add(a1); await db.commit()
        att, _ = await cs.submit_attempt(db, a1.id, AttemptSubmit(answers=[], time_taken_sec=10), qs, auto=True)
        await db.commit()
        assert (att.correct_count, att.incorrect_count, att.skipped_count) == (0, 0, 5), (att.correct_count, att.incorrect_count, att.skipped_count)

        # 2. one right, one wrong, one blank row, two never opened
        me2 = User(name="Me2", email="me2@t", hashed_password="x", role="student"); db.add(me2); await db.commit()
        a2 = Attempt(session_id=sess.id, student_id=me2.id, status="in_progress", started_at=datetime.utcnow())
        db.add(a2); await db.commit()
        sub = AttemptSubmit(answers=[AnswerSubmit(question_id=qs[0].id, selected_option=0),
                                     AnswerSubmit(question_id=qs[1].id, selected_option=2),
                                     AnswerSubmit(question_id=qs[2].id)], time_taken_sec=10)
        att, _ = await cs.submit_attempt(db, a2.id, sub, qs, auto=True)
        await db.commit()
        assert (att.correct_count, att.incorrect_count, att.skipped_count) == (1, 1, 3)

        # 3. an older attempt saved with skipped_count 0 is shown with the right number
        att.skipped_count = 0; await db.commit()
        from models.all_models import Answer
        from sqlalchemy import select
        rows = (await db.execute(select(Answer).where(Answer.attempt_id == a2.id))).scalars().all()
        assert cs._skipped_of(qs, rows, 0) == 3
        assert cs._skipped_of(qs, [], 0) == 5
    await engine.dispose()
    print("test_skipped_count PASSED")


asyncio.run(main())
