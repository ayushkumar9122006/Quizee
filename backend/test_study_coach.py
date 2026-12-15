"""
My Syllabus + study coach (A–G): syllabus map and its history, overall vs on-syllabus split, unstudied
chapters kept out of weak chapters / leaks, attempt strategy, mistake-closure loop, next steps,
suggested reasons and the small-batch rules. Runs on SQLite in memory: python test_study_coach.py
"""
import asyncio, os, sys
from datetime import datetime, timedelta
os.environ.setdefault("SECRET_KEY", "x-local-only-0123456789abcdef0123")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from models.all_models import (Base, User, Quiz, Question, QuizSession, Attempt, Answer, MistakeItem, MistakeReview,
                               ChapterStatus, ChapterStatusLog)
from services import progress_service as ps, error_reasons as er, syllabus_service as sy, study_coach as sc

ROT, ES, KIN, PROB, CIR = "Rotational Motion", "Electrostatics", "Chemical Kinetics", "Probability", "Circles"
# (subject, chapter, type, +, −)
LAYOUT = [("Physics", ROT, "single_correct", 4, 1), ("Physics", ROT, "single_correct", 4, 1),
          ("Physics", ES, "single_correct", 4, 1), ("Chemistry", KIN, "single_correct", 4, 1),
          ("Chemistry", KIN, "numerical", 4, 0), ("Mathematics", PROB, "single_correct", 4, 1),
          ("Mathematics", PROB, "single_correct", 4, 1), ("Mathematics", CIR, "single_correct", 4, 1)]
BASE = datetime(2026, 11, 1)


def my_answers(t):
    """(selected, correct?, marks, seconds) for Q1..Q8 in test t (0..4)."""
    return [
        (0, True, 4, 60) if t == 4 else (1, False, -1, 70),     # Q1 Rotational: wrong in tests 0–3, right in 4
        (0, True, 4, 60),                                        # Q2 Rotational: right
        (None, False, 0, 0),                                     # Q3 Electrostatics: never studied, left
        (1, False, -1, 80) if t == 0 else (0, True, 4, 60),      # Q4 Kinetics: wrong once, then right
        (None, False, 0, 0),                                     # Q5 numerical (no negative): left blank
        (1, False, -1, 10),                                      # Q6 Probability: wrong, rushed
        (1, False, -1, 50),                                      # Q7 Probability: wrong
        (None, False, 0, 130),                                   # Q8 Circles: tried 130 s, then left
    ]


async def seed(db):
    admin = User(name="A", email="a@t", hashed_password="x", role="admin")
    me = User(name="Riya Sharma", email="me@t", hashed_password="x", role="student")
    others = [User(name=f"O{i}", email=f"o{i}@t", hashed_password="x", role="student") for i in range(11)]
    db.add_all([admin, me, *others]); await db.commit()
    attempts = []
    for t in range(5):
        d = BASE + timedelta(days=3 * t)
        qz = Quiz(title=f"Mock {t}", creator_id=admin.id, status="published", category="jee_main", created_at=d, updated_at=d)
        db.add(qz); await db.commit()
        qs = [Question(quiz_id=qz.id, order_index=i, section=f"{s} A", text="q", subject=s, chapter=ch, question_type=qt,
                       positive_marks=p, negative_marks=n, correct_answer=0, raw_answer="5" if qt == "numerical" else None,
                       created_at=d, updated_at=d)
              for i, (s, ch, qt, p, n) in enumerate(LAYOUT)]
        db.add_all(qs); await db.commit()
        sess = QuizSession(quiz_id=qz.id, status="active", started_at=d); db.add(sess); await db.commit()
        for o in others:                                          # the batch gets everything right → all "easy"
            a = Attempt(session_id=sess.id, student_id=o.id, status="submitted", started_at=d,
                        submitted_at=d + timedelta(hours=3), time_taken_sec=5000, total_marks=32, score=32)
            db.add(a); await db.flush()
            for q in qs:
                if q.question_type == "numerical":
                    db.add(Answer(attempt_id=a.id, question_id=q.id, response_text="5", is_correct=True, marks_awarded=4, time_taken_sec=60))
                else:
                    db.add(Answer(attempt_id=a.id, question_id=q.id, selected_option=0, is_correct=True, marks_awarded=4, time_taken_sec=60))
        rows = my_answers(t)
        a = Attempt(session_id=sess.id, student_id=me.id, status="submitted", started_at=d, submitted_at=d + timedelta(hours=3),
                    time_taken_sec=5000, total_marks=32, score=sum(r[2] for r in rows))
        db.add(a); await db.flush()
        for q, (sel, ok, m, sec) in zip(qs, rows):
            db.add(Answer(attempt_id=a.id, question_id=q.id, selected_option=sel, is_correct=ok, marks_awarded=m, time_taken_sec=sec))
        attempts.append((a.id, qs))
        await db.commit()
    return admin, me, attempts


async def main():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with sf() as db:
        admin, me, attempts = await seed(db)
        last_id, last_qs = attempts[-1]

        # ── before any syllabus: Electrostatics looks like a weakness ─────────────
        p0 = await ps.student_progress(db, me.id)
        assert p0["syllabus"]["is_set"] is False and p0["tests_taken"] == 5
        weak0 = {c["chapter"]: c for c in p0["weak_chapters"]}
        assert ES in weak0 and weak0[ES]["diagnosis"] == "avoiding", weak0.keys()
        t0 = p0["timeline"][-1]
        assert t0["syllabus"]["coverage_pct"] == 100.0 and t0["syllabus"]["score_pct"] == t0["score_pct"]
        rep0 = await ps.attempt_report(db, last_id)
        ask = {(c["subject"], c["chapter"]) for c in rep0["syllabus"]["ask_chapters"]}
        assert ask == {("Physics", ES), ("Mathematics", CIR)}, ask           # left completely, no status yet
        assert rep0["percentile_reliable"] is False and rep0["reliable_from"] == 30   # 12 students only

        # ── A: map, suggestions, saving with history ───────────────────────────────
        await er.set_reason(db, attempts[0][0], attempts[0][1][2].id, "not_studied")   # Electrostatics tagged once
        await db.commit()
        m = await sy.get_map(db, me.id)
        phy = {c["chapter"]: c for c in next(s for s in m["subjects"] if s["subject"] == "Physics")["chapters"]}
        assert phy[ES]["suggestion"]["status"] == "not_started" and phy[ROT]["suggestion"]["status"] == "done", (phy[ES], phy[ROT])
        assert m["is_set"] is False and m["coverage_pct"] == 0.0 and m["suggestions"] >= 2
        n = await sy.set_statuses(db, me.id, [
            {"subject": "Physics", "chapter": ES, "status": "not_started"},
            {"subject": "Physics", "chapter": ROT, "status": "done"},
            {"subject": "Chemistry", "chapter": KIN, "status": "done"},
            {"subject": "Mathematics", "chapter": PROB, "status": "half"},
            {"subject": "Mathematics", "chapter": CIR, "status": "done"},
        ])
        await db.commit()
        assert n == 5
        assert await sy.set_statuses(db, me.id, [{"subject": "Physics", "chapter": ROT, "status": "done"}]) == 0   # unchanged: no new log row
        m = await sy.get_map(db, me.id)
        assert m["is_set"] and m["counts"]["done"] == 3 and m["counts"]["half"] == 1 and m["counts"]["not_started"] == 1
        assert (await db.execute(select(func.count()).select_from(ChapterStatusLog))).scalar() == 5

        # ── B: unstudied chapter leaves weak lists; on-syllabus score is separate ──
        p = await ps.student_progress(db, me.id)
        assert p["syllabus"]["is_set"]
        assert ES not in {c["chapter"] for c in p["weak_chapters"]}, [c["chapter"] for c in p["weak_chapters"]]
        assert ES not in {c["chapter"] for c in p["chapters"]}
        out = {c["chapter"]: c for c in p["syllabus"]["outside_chapters"]}
        assert out[ES]["questions"] == 5 and out[ES]["max"] == 20.0 and out[ES]["status"] == "not_started", out
        t = p["timeline"][-1]
        assert t["syllabus"]["coverage_pct"] == 87.5 and t["syllabus"]["outside_max"] == 4.0, t["syllabus"]   # 28 of 32 marks
        assert t["syllabus"]["score_pct"] > t["score_pct"]                       # same marks, smaller denominator
        assert t["percentile_reliable"] is False and p["batch"]["small_batch_tests"] == 5
        # easy-question leak no longer counts the unstudied chapter
        easy = next((l for l in p["leaks"] if l["kind"] == "easy"), None)
        assert easy is None or easy["questions"] == p0_easy(p0) - 5, (easy, p0_easy(p0))
        rep = await ps.attempt_report(db, last_id)
        assert rep["syllabus"]["outside"]["questions"] == 1 and rep["syllabus"]["outside"]["chapters"][0]["chapter"] == ES
        assert rep["syllabus"]["ask_chapters"] == []                              # both chapters now have a status
        es_row = next(c for c in rep["chapters"] if c["chapter"] == ES)
        assert es_row["outside_syllabus"] is True

        # ── D: attempt strategy ────────────────────────────────────────────────────
        st = p["attempt_strategy"]
        types = {(x["subject"], x["question_type"]): x for x in st["types"]}
        maths = types[("Mathematics", "single_correct")]
        assert maths["verdict"] == "skip" and maths["accuracy"] == 0.0 and maths["marks_per_attempt"] == -1.0, maths
        assert maths["break_even_accuracy"] == 20.0
        assert st["free_blanks"]["questions"] == 5 and st["free_blanks"]["per_test"] == 1.0, st["free_blanks"]
        assert st["safe_marks"]["marks_per_test"] == 8.0 and st["safe_marks"]["chapters"] == [KIN, CIR], st["safe_marks"]   # Circles left + Kinetics numerical blank
        assert st["time_sinks"]["skipped_after_trying"] == 5
        kinds = [r["kind"] for r in st["rules"]]
        assert kinds[:3] == ["free_blanks", "negative_type", "safe_marks"], kinds
        assert ("Physics", "single_correct") in types and types[("Physics", "single_correct")]["attempted"] == 10  # Electrostatics left out

        # ── E: mistake loop ─────────────────────────────────────────────────────────
        loop = p["mistake_loop"]
        ch = {c["chapter"]: c for c in loop["chapters"]}
        assert ch[PROB]["repeats"] == 4 and ch[PROB]["tests_wrong"] == 5, ch[PROB]
        assert ch[ROT]["repeats"] == 3 and ch[ROT]["tests_wrong"] == 4, ch[ROT]
        assert ch[KIN]["repeats"] == 0 and ch[KIN]["open"] == 1                   # clean afterwards, not re-solved yet
        assert loop["closed"] == 0 and loop["total"] == 5 * 2 + 4 + 1
        assert [x["repeat_rate"] for x in loop["series"]] == [66.7, 100.0, 100.0, 50.0], loop["series"]
        lc = loop["last_check"]["rows"]
        assert {r["chapter"]: r["status"] for r in lc} == {PROB: "repeated", ROT: "fixed"}, lc
        # re-solving the Kinetics question in the notebook closes it (its chapter was right in the next 2 tests)
        kin_q = attempts[0][1][3]
        item = MistakeItem(student_id=me.id, question_id=kin_q.id, quiz_id=kin_q.quiz_id, origin="wrong")
        db.add(item); await db.flush()
        db.add(MistakeReview(student_id=me.id, item_id=item.id, question_id=kin_q.id, result="correct"))
        await db.commit()
        p2 = await ps.student_progress(db, me.id)
        assert p2["mistake_loop"]["closed"] == 1 and p2["mistake_loop"]["solved_in_notebook"] == 1
        # a Rotational question re-solved in the notebook stays open: the chapter was wrong again next test
        rot_q = attempts[0][1][0]
        item2 = MistakeItem(student_id=me.id, question_id=rot_q.id, quiz_id=rot_q.quiz_id, origin="wrong", status="mastered")
        db.add(item2); await db.commit()
        p3 = await ps.student_progress(db, me.id)
        assert p3["mistake_loop"]["closed"] == 1 and p3["mistake_loop"]["solved_in_notebook"] == 2
        rc = (await ps.attempt_report(db, last_id))["repeat_check"]
        assert rc["previous_title"] == "Mock 3" and rc["repeated"] == 1 and rc["fixed"] == 1, rc
        first = await ps.attempt_report(db, attempts[0][0])
        assert first["repeat_check"] is None                                      # no earlier test

        # ── C: next steps (at most 3) ──────────────────────────────────────────────
        ns = p["next_steps"]
        assert ns["syllabus_set"] and len(ns["items"]) == 3, ns
        assert [i["kind"] for i in ns["items"]] == ["repeat", "leak", "rule"], ns["items"]
        assert ns["items"][0]["chapter"] == PROB and ns["items"][0]["questions"], ns["items"][0]
        assert ns["items"][1]["chapter"] != PROB and ns["items"][1]["chapter"] != ES
        assert ns["items"][2]["rule"] == "free_blanks"

        # ── F: suggested reasons ───────────────────────────────────────────────────
        rs = await er.attempt_reasons(db, last_id)
        sug = {i["number"]: i["suggested"] for i in rs["items"]}
        assert sug[3] == "not_studied" and sug[6] == "misread" and sug[8] == "unsure" and sug[7] is None and sug[5] is None, sug
        assert rs["suggested"] == 3
        await er.set_reason(db, last_id, last_qs[5].id, "calculation"); await db.commit()
        rs = await er.attempt_reasons(db, last_id)
        assert next(i for i in rs["items"] if i["number"] == 6)["suggested"] is None   # tagged → no suggestion

        # ── API ──────────────────────────────────────────────────────────────────
        import main as app_main
        from database.config import get_db
        from utils.dependencies import get_current_user

        async def _db():
            async with sf() as s:
                yield s
        who = {"u": me}
        app_main.app.dependency_overrides[get_db] = _db
        app_main.app.dependency_overrides[get_current_user] = lambda: who["u"]
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app_main.app), base_url="http://t") as c:
            r = await c.get("/syllabus/me")
            assert r.status_code == 200 and r.json()["counts"]["done"] == 3
            r = await c.put("/syllabus/me", json={"items": [{"subject": "Physics", "chapter": "Ray Optics", "status": "half"},
                                                            {"subject": "Mathematics", "chapter": PROB, "status": "unset"}]})
            assert r.status_code == 200 and r.json()["changed"] == 2, r.text
            phy = {x["chapter"]: x["status"] for x in r.json()["subjects"][0]["chapters"]}
            assert phy["Ray Optics"] == "half"
            mat = {x["chapter"]: x["status"] for x in r.json()["subjects"][2]["chapters"]}
            assert mat[PROB] is None
            assert (await c.put("/syllabus/me", json={"items": [{"subject": "Physics", "chapter": "Probability", "status": "done"}]})).status_code == 422
            assert (await c.put("/syllabus/me", json={"items": [{"subject": "Physics", "chapter": ROT, "status": "maybe"}]})).status_code == 422
            assert (await c.put("/syllabus/me", json={"items": []})).status_code == 422
            r = await c.get(f"/progress/attempts/{last_id}/report")
            assert r.status_code == 200 and "syllabus" in r.json() and "repeat_check" in r.json()
            r = await c.get("/progress/me")
            assert r.status_code == 200 and {"next_steps", "mistake_loop", "attempt_strategy", "syllabus"} <= set(r.json())
            r = await c.get(f"/progress/attempts/{last_id}/reasons")
            assert r.status_code == 200 and "suggested" in r.json()["items"][0]
            who["u"] = admin
            assert (await c.put("/syllabus/me", json={"items": [{"subject": "Physics", "chapter": ROT, "status": "done"}]})).status_code == 403
            r = await c.get(f"/syllabus/students/{me.id}")
            assert r.status_code == 200 and r.json()["counts"]["done"] == 3
            assert (await c.get("/syllabus/students/nobody")).status_code == 404
        app_main.app.dependency_overrides.clear()

        # nothing was ever deleted: rows only grow (unset keeps the row)
        assert (await db.execute(select(func.count()).select_from(ChapterStatus).where(ChapterStatus.student_id == me.id))).scalar() == 6
        unset = (await db.execute(select(ChapterStatus.status).where(ChapterStatus.chapter == PROB))).scalar()
        assert unset == "unset"
        assert (await db.execute(select(func.count()).select_from(Answer))).scalar() == 5 * 8 * 12

    # ── pure checks ──────────────────────────────────────────────────────────────
    # status on the test date comes from the dated history; before the first entry, the first entry counts
    d = lambda n: BASE + timedelta(days=n)
    hist = sy.SyllabusScope(
        [{"subject": "Physics", "chapter": ES, "status": "done"}],
        [{"subject": "Physics", "chapter": ES, "status": "not_started", "changed_at": d(2)},
         {"subject": "Physics", "chapter": ES, "status": "done", "changed_at": d(8)},
         {"subject": "Physics", "chapter": "electrostatics", "status": "unset", "changed_at": d(20)},
         {"subject": "Physics", "chapter": ES, "status": "done", "changed_at": d(25)}])
    assert hist.status_at("Physics", ES, d(0)) == "not_started"
    assert hist.status_at("Physics", ES, d(5)) == "not_started"
    assert hist.status_at("Physics", ES, d(9)) == "done"
    assert hist.status_at("Physics", ES, d(21)) is None                   # cleared for a while
    assert hist.scope_of({"subject": "Physics", "chapter": ES, "reason": None}, d(3)) == "out"
    assert hist.scope_of({"subject": "Physics", "chapter": ES, "reason": None}, d(9)) == "in"
    assert hist.status_now("Physics", ES) == "done" and hist.is_set
    # marked by mistake and cleared again: older tests are back to "unknown" (counted as studied)
    oops = sy.SyllabusScope([], [{"subject": "Physics", "chapter": ROT, "status": "not_started", "changed_at": d(30)},
                                 {"subject": "Physics", "chapter": ROT, "status": "unset", "changed_at": d(31)}])
    assert oops.status_at("Physics", ROT, d(1)) is None
    assert oops.scope_of({"subject": "Physics", "chapter": ROT, "reason": None}, d(1)) == "in"
    scope = sy.SyllabusScope([], [])
    assert scope.scope_of({"subject": "Physics", "chapter": ROT, "reason": "not_studied"}, None) == "out"
    assert scope.scope_of({"subject": "Physics", "chapter": ROT, "reason": None}, None) == "in"   # unknown counts as studied
    assert sc.suggest_reason({"kind": "skipped", "time": 0}, None, True) == "time"
    assert sc.suggest_reason({"kind": "wrong", "time": 300}, None, False) == "concept"
    assert sc.suggest_reason({"kind": "wrong", "time": 90}, "done", False) is None
    await engine.dispose()
    print("test_study_coach PASSED")


def p0_easy(p0):
    e = next((l for l in p0["leaks"] if l["kind"] == "easy"), None)
    return e["questions"] if e else 0


if __name__ == "__main__":
    asyncio.run(main())
