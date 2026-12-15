"""
Phase 8: "why did I get it wrong" tags, last-N-tests filter and the top-leaks card.
Runs on SQLite in memory: python test_error_reasons.py
"""
import asyncio, os, sys
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from sqlalchemy import select
from models.all_models import Base, User, Quiz, Question, QuizSession, Attempt, Answer, MistakeItem
from services import progress_service as ps, error_reasons as er, notebook_service as nb


async def seed(db):
    admin = User(name="A", email="a@t", hashed_password="x", role="admin")
    me = User(name="Me", email="me@t", hashed_password="x", role="student")
    others = [User(name=f"O{i}", email=f"o{i}@t", hashed_password="x", role="student") for i in range(10)]   # 11 takers: "easy" needs 10+
    db.add_all([admin, me, *others]); await db.commit()
    base = datetime(2026, 10, 1)
    attempts = []
    for t in range(7):
        d = base + timedelta(days=3 * t)
        qz = Quiz(title=f"Mock {t}", creator_id=admin.id, status="published", created_at=d, updated_at=d)
        db.add(qz); await db.commit()
        qs = []
        for i in range(6):
            subj = ["Physics", "Chemistry", "Mathematics"][i // 2]
            qs.append(Question(quiz_id=qz.id, order_index=i, section=f"{subj} A", text="q", subject=subj,
                               chapter="Kinematics" if subj == "Physics" else "Bonding" if subj == "Chemistry" else "Calculus",
                               positive_marks=4, negative_marks=1, question_type="single_correct", correct_answer=0,
                               created_at=d, updated_at=d))
        db.add_all(qs); await db.commit()
        sess = QuizSession(quiz_id=qz.id, status="active", started_at=d); db.add(sess); await db.commit()
        # others get everything right (so every question is "easy" for the batch)
        for o in others:
            a = Attempt(session_id=sess.id, student_id=o.id, status="submitted", started_at=d,
                        submitted_at=d + timedelta(hours=3), time_taken_sec=5000, total_marks=24, score=24)
            db.add(a); await db.flush()
            for q in qs:
                db.add(Answer(attempt_id=a.id, question_id=q.id, selected_option=0, is_correct=True, marks_awarded=4, time_taken_sec=60))
        # me: Physics Q1 wrong and rushed (10 s), Physics Q2 wrong after 5 min, Chemistry right, Maths Q5 skipped, Q6 right
        a = Attempt(session_id=sess.id, student_id=me.id, status="submitted", started_at=d,
                    submitted_at=d + timedelta(hours=3), time_taken_sec=5000, total_marks=24, score=4 * 3 - 2)
        db.add(a); await db.flush()
        rows = [(1, False, -1, 10), (1, False, -1, 300), (0, True, 4, 60), (0, True, 4, 60), (None, False, 0, 20), (0, True, 4, 60)]
        for q, (sel, ok, m, tsec) in zip(qs, rows):
            db.add(Answer(attempt_id=a.id, question_id=q.id, selected_option=sel, is_correct=ok, marks_awarded=m, time_taken_sec=tsec))
        attempts.append((a.id, qs))
        await db.commit()
    return me, others, attempts


async def main():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with sf() as db:
        me, others, attempts = await seed(db)

        # 1. Reasons list for one attempt: the 2 wrong answers and the skipped one (right answers are not listed)
        aid, qs = attempts[-1]
        data = await er.attempt_reasons(db, aid)
        assert data["total"] == 3 and data["tagged"] == 0, data
        assert {i["number"]: i["kind"] for i in data["items"]} == {1: "wrong", 2: "wrong", 5: "skipped"}
        assert data["items"][0]["marks_lost"] == 5.0

        # 2. Set / clear; a right answer refuses a tag
        assert await er.set_reason(db, aid, qs[0].id, "calculation") == "ok"
        assert await er.set_reason(db, aid, qs[2].id, "calculation") == "not_wrong"     # right answer
        # the same 9 reasons fit wrong and skipped questions; the old "guess" is no longer offered
        assert [r["key"] for r in er.labels()] == ["not_studied", "formula", "time", "unsure", "fear", "concept",
                                                   "calculation", "not_understood", "misread"]
        assert all(r["wrong"] and r["skipped"] for r in er.labels())
        assert await er.set_reason(db, aid, qs[4].id, "guess") == "bad_reason"          # skipped
        assert await er.set_reason(db, aid, qs[0].id, "guess") == "bad_reason"          # wrong
        assert await er.set_reason(db, aid, qs[1].id, "not_understood") == "ok"         # new reason, wrong answer
        assert await er.set_reason(db, aid, qs[1].id, None) == "ok"
        assert await er.set_reason(db, aid, qs[4].id, "fear") == "ok"                   # new reason, skipped
        assert await er.set_reason(db, aid, "nope", "calculation") == "not_found"
        assert await er.set_reason(db, aid, attempts[0][1][0].id, "time") == "not_found" # question of another test
        # skipped question: with an answer row (Q5) and with none at all (Q5 row removed below)
        assert await er.set_reason(db, aid, qs[4].id, "time") == "ok"
        await db.commit()
        data = await er.attempt_reasons(db, aid)
        assert data["tagged"] == 2 and next(i for i in data["items"] if i["number"] == 5)["reason"] == "time"
        row = (await db.execute(select(Answer).where(Answer.attempt_id == aid, Answer.question_id == qs[4].id))).scalar_one()
        await db.delete(row); await db.commit()
        assert await er.set_reason(db, aid, qs[4].id, "unsure") == "ok"                 # creates a blank answer row
        await db.commit()
        data = await er.attempt_reasons(db, aid)
        assert next(i for i in data["items"] if i["number"] == 5) == {**next(i for i in data["items"] if i["number"] == 5), "kind": "skipped", "reason": "unsure", "marks_lost": 4.0}
        assert await er.set_reason(db, aid, qs[4].id, None) == "ok"
        await db.commit()
        data = await er.attempt_reasons(db, aid)
        assert data["tagged"] == 1 and next(i for i in data["items"] if i["number"] == 1)["reason"] == "calculation"
        assert await er.set_reason(db, aid, qs[0].id, None) == "ok"
        await db.commit()
        assert (await er.attempt_reasons(db, aid))["tagged"] == 0

        # Tag Q1 of every test as calculation, Q2 of the last 3 tests as concept
        for i, (a_id, q_list) in enumerate(attempts):
            await er.set_reason(db, a_id, q_list[0].id, "calculation")
            if i >= 4:
                await er.set_reason(db, a_id, q_list[1].id, "concept")
        await db.commit()

        # 3. Last-N filter
        full = await ps.student_progress(db, me.id)
        assert full["tests_taken"] == 7 and full["range"] == {"last": None, "tests_total": 7, "choices": [5, 10, 20]}
        last5 = await ps.student_progress(db, me.id, last=5)
        assert last5["tests_taken"] == 5 and last5["range"]["last"] == 5
        assert [t["quiz_title"] for t in last5["timeline"]] == [f"Mock {t}" for t in range(2, 7)]
        last10 = await ps.student_progress(db, me.id, last=10)
        assert last10["tests_taken"] == 7 and last10["range"]["last"] is None   # fewer tests than asked: same as all

        # 4. Reason summary
        rs = full["error_reasons"]
        assert rs["tagged"] == 10 and rs["untagged"] == 11, rs
        assert [r["reason"] for r in rs["rows"]] == ["calculation", "concept"]
        assert rs["rows"][0]["questions"] == 7 and rs["rows"][0]["marks_lost"] == 35.0 and rs["rows"][0]["subjects"] == {"Physics": 7}

        # 5. Top leaks: numbers come from the answers, at most one student-tagged reason
        leaks = full["leaks"]
        assert 1 <= len(leaks) <= 3
        kinds = [l["kind"] for l in leaks]
        assert kinds.count("reason") <= 1
        assert leaks == sorted(leaks, key=lambda l: (-l["marks_lost"], -l["questions"]))
        easy = next(l for l in leaks if l["kind"] == "easy")
        # 2 wrong (5 lost each) + 1 skipped (4 lost) per test, all "easy" because the batch got them right
        assert easy["questions"] == 21 and easy["marks_lost"] == 98.0 and easy["tests"] == 7 and easy["per_test"] == 14.0, easy
        for l in leaks:
            assert l["source"] in ("observed", "you_marked") and l["detail"] and l["action"]
        reason = next((l for l in leaks if l["kind"] == "reason"), None)
        if reason:
            assert reason["source"] == "you_marked" and reason["reason"] == "calculation" and reason["subject"] == "Physics"
        all_kinds = {l["kind"] for l in ps._top_leaks(
            ps.Cohorts(await ps._load(db)),
            [s for s in ps.Cohorts(await ps._load(db)).by_attempt.values() if s["student_id"] == me.id], [], limit=10)}
        assert {"easy", "rushed", "slow", "negative", "reason"} <= all_kinds, all_kinds
        # "easy" judged from too few students is not shown (11 takers here; pretend 50 are needed)
        old_min = ps.EASY_MIN_TAKERS
        ps.EASY_MIN_TAKERS = 50
        few = {l["kind"] for l in ps._top_leaks(
            ps.Cohorts(await ps._load(db)),
            [s for s in ps.Cohorts(await ps._load(db)).by_attempt.values() if s["student_id"] == me.id], [], limit=10)}
        ps.EASY_MIN_TAKERS = old_min
        assert "easy" not in few, few
        # a skipped question's tag counts too
        for a_id, q_list in attempts:
            await er.set_reason(db, a_id, q_list[4].id, "unsure")
        await db.commit()
        rs = (await ps.student_progress(db, me.id))["error_reasons"]
        unsure = next(r for r in rs["rows"] if r["reason"] == "unsure")
        assert unsure["skipped"] == 7 and unsure["wrong"] == 0 and unsure["marks_lost"] == 28.0 and rs["untagged"] == 4, rs

        # 6. Notebook: item shows the reason and can set it
        await nb.sync_from_history(db, me.id); await db.commit()
        due = await nb.due_items(db, me.id, include_upcoming=True, limit=60)
        tagged = [d for d in due if d["reason"] == "calculation"]
        assert tagged and all(d["can_tag"] for d in tagged)
        skipped = [d for d in due if d["origin"] == "skipped"]
        assert skipped and all(d["can_tag"] for d in skipped) and all(d["reason"] == "unsure" for d in skipped)
        assert await er.set_reason_for_item(db, me.id, tagged[0]["item_id"], "misread") == "ok"
        assert await er.set_reason_for_item(db, others[0].id, tagged[0]["item_id"], "misread") == "not_found"
        assert await er.set_reason_for_item(db, me.id, skipped[0]["item_id"], "guess") == "bad_reason"
        assert await er.set_reason_for_item(db, me.id, skipped[0]["item_id"], "concept") == "ok"
        await db.commit()
        due = await nb.due_items(db, me.id, include_upcoming=True, limit=60)
        assert next(d for d in due if d["item_id"] == tagged[0]["item_id"])["reason"] == "misread"

    # 7. HTTP: owner only, unknown reason refused, last must be 5/10/20 (no app startup tasks)
    import httpx
    import main as app_main
    from database.config import get_db
    from utils.dependencies import get_current_user
    async def _db():
        async with sf() as s:
            yield s
            await s.commit()
    current = {"u": me}
    app_main.app.dependency_overrides[get_db] = _db
    app_main.app.dependency_overrides[get_current_user] = lambda: current["u"]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app_main.app), base_url="http://t") as c:
        r = await c.get(f"/progress/attempts/{aid}/reasons"); assert r.status_code == 200 and r.json()["total"] == 3, r.text
        r = await c.put(f"/progress/attempts/{aid}/reasons", json={"question_id": qs[4].id, "reason": "guess"}); assert r.status_code == 422
        r = await c.put(f"/progress/attempts/{aid}/reasons", json={"question_id": qs[1].id, "reason": "time"}); assert r.status_code == 200, r.text
        r = await c.put(f"/progress/attempts/{aid}/reasons", json={"question_id": qs[1].id, "reason": "lazy"}); assert r.status_code == 422
        r = await c.put(f"/progress/attempts/{aid}/reasons", json={"question_id": qs[2].id, "reason": "time"}); assert r.status_code == 400
        r = await c.get("/progress/me?last=5"); assert r.status_code == 200 and r.json()["tests_taken"] == 5, r.text
        assert (await c.get("/progress/me?last=7")).status_code == 422
        # "Chapter not studied yet" shows up on My Progress (API response is JSON-safe)
        r = await c.put(f"/progress/attempts/{aid}/reasons", json={"question_id": qs[1].id, "reason": "not_studied"}); assert r.status_code == 200, r.text
        r = await c.get("/progress/me"); assert r.status_code == 200, r.text
        ns = r.json()["not_studied"]
        assert "chapters" in ns and "studied_now" in ns, ns
        assert any(ch["chapter"] == qs[1].chapter for ch in ns["chapters"] + ns["studied_now"]), ns
        current["u"] = others[0]
        assert (await c.put(f"/progress/attempts/{aid}/reasons", json={"question_id": qs[1].id, "reason": "time"})).status_code == 403
        assert (await c.get(f"/progress/attempts/{aid}/reasons")).status_code == 403
    await engine.dispose()
    print("test_error_reasons PASSED")

asyncio.run(main())
