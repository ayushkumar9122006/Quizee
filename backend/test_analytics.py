"""
Test analytics: numbers are logical (numerical answers are not "skipped", section totals use every
question, negative scores go in the 0-20% bucket, partial marks counted) and a student sees analytics
only for a test they submitted, and only their own data.
Runs on SQLite in memory: python test_analytics.py
"""
import asyncio, os, sys
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from models.all_models import Base, User, Quiz, Question, QuizSession, Attempt
from schemas.session import AttemptSubmit, AnswerSubmit
from crud import session as cs
from services.analytics_service import get_quiz_analytics, get_session_analytics
from routers.quiz import quiz_analytics


async def main():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with sf() as db:
        admin = User(name="A", email="a@t", hashed_password="x", role="admin")
        s1 = User(name="Good", email="s1@t", hashed_password="x", role="student")
        s2 = User(name="Weak", email="s2@t", hashed_password="x", role="student")
        s3 = User(name="New", email="s3@t", hashed_password="x", role="student")
        db.add_all([admin, s1, s2, s3]); await db.commit()
        ids = {u.name: u.id for u in (admin, s1, s2, s3)}
        qz = Quiz(title="Mock", creator_id=admin.id, status="published"); db.add(qz); await db.commit()
        other = Quiz(title="Other", creator_id=admin.id, status="published"); db.add(other); await db.commit()
        quiz_id, other_id = qz.id, other.id

        def Q(i, sec, **kw):
            base = dict(quiz_id=quiz_id, order_index=i, section=sec, text=f"q{i}", subject=sec,
                        positive_marks=4, negative_marks=1, question_type="single_correct", correct_answer=0)
            base.update(kw)
            return Question(**base)
        qs = [Q(0, "Physics"), Q(1, "Physics"),
              Q(2, "Physics", question_type="numerical", correct_answer=None, raw_answer="2.5", negative_marks=0),
              Q(3, "Chemistry"), Q(4, "Chemistry", text=""),
              Q(5, "Chemistry", question_type="multi_correct", correct_answer=None, raw_answer="A, C", negative_marks=2),
              Q(6, "Chemistry", correct_answer=None)]          # no answer key: never counted
        db.add_all(qs); await db.commit()
        qid = [q.id for q in qs]
        sess = QuizSession(quiz_id=quiz_id, status="active", started_at=datetime.utcnow()); db.add(sess); await db.commit()
        sess_id = sess.id

        async def take(student_id, answers):
            a = Attempt(session_id=sess_id, student_id=student_id, status="in_progress", started_at=datetime.utcnow())
            db.add(a); await db.commit()
            await cs.submit_attempt(db, a.id, AttemptSubmit(answers=answers, time_taken_sec=600), qs, auto=False)
            await db.commit()

        # Good: Q0 right, Q1 right, numerical right, Q3 right, Q4 never opened, multi partial (A only)
        await take(ids["Good"], [AnswerSubmit(question_id=qid[0], selected_option=0, time_taken_sec=60),
                                 AnswerSubmit(question_id=qid[1], selected_option=0, time_taken_sec=60),
                                 AnswerSubmit(question_id=qid[2], response_text="2.50", time_taken_sec=90),
                                 AnswerSubmit(question_id=qid[3], selected_option=0, time_taken_sec=30),
                                 AnswerSubmit(question_id=qid[5], response_text='["A"]', time_taken_sec=30)])
        # Weak: all wrong -> negative score
        await take(ids["Weak"], [AnswerSubmit(question_id=qid[0], selected_option=1),
                                 AnswerSubmit(question_id=qid[1], selected_option=1),
                                 AnswerSubmit(question_id=qid[2], response_text="7"),
                                 AnswerSubmit(question_id=qid[3], selected_option=2),
                                 AnswerSubmit(question_id=qid[5], response_text='["B"]')])

        d = await get_quiz_analytics(db, quiz_id)
        assert d["total_submitted"] == 2
        assert d["total_marks"] == 24, d["total_marks"]          # 6 keyed questions x 4
        good, weak = d["students"]
        assert good["student_name"] == "Good" and good["score"] == 17, good["score"]   # 4+4+4+4+1
        assert weak["score"] == -5, weak["score"]                 # -1 -1 0 -1 -2, Q4 skipped

        # negative score goes in 0-20 %, not 81-100 %
        assert d["score_distribution"]["values"] == [1, 0, 0, 1, 0], d["score_distribution"]

        # numerical answer counted as correct, not skipped
        q2 = next(q for q in d["question_stats"] if q["question_id"] == qid[2])
        assert (q2["correct"], q2["wrong"], q2["skipped"]) == (1, 1, 0), q2
        q5 = next(q for q in d["question_stats"] if q["question_id"] == qid[5])
        assert (q5["correct"], q5["partial"], q5["wrong"]) == (0, 1, 1), q5
        q4 = next(q for q in d["question_stats"] if q["question_id"] == qid[4])
        assert q4["skipped"] == 2 and q4["question_text"].startswith("Q5"), q4   # never opened = skipped
        assert all(q["question_id"] != qid[6] for q in d["question_stats"])     # no key: left out
        assert [q["number"] for q in d["question_stats"]] == [1, 2, 3, 4, 5, 6]

        # sections: full marks of every keyed question, counts add up
        sec = {s["section"]: s for s in d["section_stats"]}
        assert sec["Physics"]["total_questions"] == 3 and sec["Physics"]["total_marks"] == 12
        assert sec["Chemistry"]["total_questions"] == 3 and sec["Chemistry"]["total_marks"] == 12
        assert sec["Physics"]["accuracy_pct"] == 50.0                   # 3 correct of 6 attempted
        for s in d["section_stats"]:
            assert s["correct"] + s["partial"] + s["wrong"] + s["skipped"] == s["total_questions"] * 2
        gs = {s["section"]: s for s in good["section_breakdown"]}
        assert gs["Physics"]["score"] == 12 and gs["Physics"]["score_pct"] == 100.0
        assert gs["Chemistry"]["score"] == 5 and gs["Chemistry"]["total_marks"] == 12
        assert gs["Chemistry"]["skipped"] == 1 and gs["Chemistry"]["partial"] == 1
        assert sum(s["score"] for s in good["section_breakdown"]) == good["score"]
        assert sum(s["score"] for s in weak["section_breakdown"]) == weak["score"]
        assert good["accuracy_pct"] == 80.0 and good["score_pct"] == round(17 / 24 * 100, 1)

        # a student gets only their own attempt
        me = await get_quiz_analytics(db, quiz_id, student_id=ids["Weak"])
        assert me["total_submitted"] == 1 and [s["student_name"] for s in me["students"]] == ["Weak"]
        assert me["students"][0]["question_breakdown"][0]["result"] == "wrong"
        ms = await get_session_analytics(db, sess_id, student_id=ids["Good"])
        assert [s["student_name"] for s in ms["students"]] == ["Good"]

        # router: student who has not submitted -> 403; other test -> 403; own test -> ok
        new = await db.get(User, ids["New"])
        for qzid, user in ((quiz_id, new), (other_id, await db.get(User, ids["Good"]))):
            try:
                await quiz_analytics(qzid, db, user)
                raise AssertionError("should be refused")
            except HTTPException as e:
                assert e.status_code == 403, e.status_code
        ok = await quiz_analytics(quiz_id, db, await db.get(User, ids["Good"]))
        assert ok["total_submitted"] == 1
        full = await quiz_analytics(quiz_id, db, await db.get(User, ids["A"]))
        assert full["total_submitted"] == 2
    await engine.dispose()
    print("test_analytics PASSED")


asyncio.run(main())
