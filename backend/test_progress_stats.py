"""
Phase 2: progress pages read saved stats. Every page must give the SAME numbers
as the old way (all raw answers). Runs on SQLite in memory.
"""
import asyncio, os, random, sys
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from sqlalchemy import select, func
from models.all_models import Base, User, Quiz, Question, QuizSession, Attempt, Answer, AttemptStats
from services import progress_service as ps, stats_store, motivation_service as ms


def close(a, b, path="", tol=0.051):
    if isinstance(a, dict) and isinstance(b, dict):
        assert set(a) == set(b), f"{path}: keys {set(a) ^ set(b)}"
        for k in a:
            close(a[k], b[k], f"{path}.{k}", tol)
    elif isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        assert len(a) == len(b), f"{path}: len {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            close(x, y, f"{path}[{i}]", tol)
    elif isinstance(a, float) or isinstance(b, float):
        assert a is not None and b is not None and abs(a - b) <= tol, f"{path}: {a} != {b}"
    else:
        assert a == b, f"{path}: {a!r} != {b!r}"


async def seed(db, rnd):
    admin = User(name="A", email="a@t", hashed_password="x", role="admin")
    studs = [User(name=f"S{i}", email=f"s{i}@t", hashed_password="x", role="student", target_marks=180) for i in range(9)]
    db.add_all([admin, *studs]); await db.commit()
    chapters = {"Physics": ["Kinematics", "Optics", None], "Chemistry": ["Bonding", "Mole Concept"], "Mathematics": ["Calculus", "Algebra"]}
    base = datetime(2026, 10, 1)
    for t in range(4):
        d = base + timedelta(days=7 * t)
        qz = Quiz(title=f"Mock {t}", creator_id=admin.id, status="published", created_at=d, updated_at=d)
        db.add(qz); await db.commit()
        qs = []
        for i in range(15):
            subj = ["Physics", "Chemistry", "Mathematics"][i // 5]
            num = i % 5 == 4
            q = Question(quiz_id=qz.id, order_index=i, section=f"{subj} Section {'B' if num else 'A'}", text="q",
                         subject=subj, chapter=rnd.choice(chapters[subj]), positive_marks=4, negative_marks=0 if num else 1,
                         question_type="numerical" if num else "single_correct",
                         correct_answer=None if num else rnd.randrange(4), raw_answer="5" if num else None,
                         created_at=d, updated_at=d)
            if i == 14 and t == 1:
                q.correct_answer, q.raw_answer = None, None   # no answer key yet: ungraded
            qs.append(q)
        db.add_all(qs); await db.commit()
        sess = QuizSession(quiz_id=qz.id, status="active", started_at=d); db.add(sess); await db.commit()
        for s in studs[: 9 - t]:   # fewer students in later tests
            score = 0.0
            a = Attempt(session_id=sess.id, student_id=s.id, status=rnd.choice(["submitted", "submitted", "auto_submitted"]),
                        started_at=d, submitted_at=d + timedelta(hours=3), time_taken_sec=rnd.randint(3000, 10000), total_marks=60)
            db.add(a); await db.flush()
            for q in qs:
                r = rnd.random()
                if r < 0.2:
                    continue  # no answer row: skipped
                if r < 0.3:
                    db.add(Answer(attempt_id=a.id, question_id=q.id, selected_option=None, response_text=None, time_taken_sec=rnd.randint(5, 40)))
                    continue
                ok = rnd.random() < 0.6
                m = 4.0 if ok else -float(q.negative_marks)
                score += m
                db.add(Answer(attempt_id=a.id, question_id=q.id,
                              selected_option=None if q.question_type == "numerical" else (q.correct_answer if ok else 0) if q.correct_answer is not None else 1,
                              response_text=("5" if ok else "9") if q.question_type == "numerical" else None,
                              is_correct=ok, marks_awarded=m, time_taken_sec=rnd.randint(5, 400)))
            a.score = score
        await db.commit()
    return studs


async def main():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with sf() as db:
        studs = await seed(db, random.Random(7))
        old = ps.Cohorts(await ps._load(db))

        # 1. My Progress: identical for every student
        for s in studs:
            new = await ps.student_progress(db, s.id)
            new.pop("student"); new.pop("range"); new.pop("category"); new.pop("categories")
            close(ps._student_view(old, s.id, 180), new, f"progress[{s.name}]")
        await db.commit()
        assert (await db.execute(select(func.count()).select_from(AttemptStats))).scalar() == len(old.by_attempt)

        # 2. Rank / percentile in one sort == the old per-attempt rule
        stored = await stats_store.load_cohorts(db, None)
        for aid, s in old.by_attempt.items():
            st = old.standing(s)
            r, p, n = stored.ranks(s["quiz_id"])[aid]
            assert (r, p, n) == (st["rank"], st["percentile"], st["participants"]), aid

        # 3. Test report: identical
        real_load = stats_store.load_cohorts
        async def old_load(db_, quiz_ids=None, student_id=None, **kw):
            return ps.Cohorts(await ps._load(db_, quiz_ids))
        for aid in list(old.by_attempt)[:12]:
            new = await ps.attempt_report(db, aid)
            stats_store.load_cohorts = old_load
            try:
                ref = await ps.attempt_report(db, aid)
            finally:
                stats_store.load_cohorts = real_load
            close(ref, new, f"report[{aid[:6]}]")

        # 4. Badges: identical
        for s in studs[:4]:
            new = await ms.badges_for(db, s)
            ref = await ms.badges_for(db, s, cohorts=old)
            for b in new["badges"] + ref["badges"]:
                b.pop("new", None)
            close(ref, new, f"badges[{s.name}]")

        # 5. Admin list (paged, searchable) == each student's own progress summary
        page = await ps.students_page(db, page=1, per_page=4)
        assert page["total"] == len(studs) and page["pages"] == 3 and len(page["students"]) == 4
        all_rows = []
        for p in (1, 2, 3):
            all_rows += (await ps.students_page(db, page=p, per_page=4))["students"]
        for row in all_rows:
            v = ps._student_view(old, row["student_id"])
            last = v["summary"]["last"]
            assert row["tests_taken"] == v["tests_taken"]
            close(row["average_score_pct"], v["summary"]["average_score_pct"])
            assert (row["last_rank"], row["last_percentile"], row["trend"]) == (last["rank"], last["percentile"], v["summary"]["trend"]["label"]), row["name"]
            assert row["top_weak_chapter"] == (v["weak_chapters"][0]["chapter"] if v["weak_chapters"] else None), row["name"]
        assert (await ps.students_page(db, search="s3@t"))["total"] == 1

        # 6. Batch weak chapters == old computation over raw answers
        batch = await ps.batch_insights(db)
        stats_store._BATCH_CACHE.clear()
        by = {(c["subject"], c["chapter"]): c for c in batch["chapters"]}
        agg = {}
        for s in old.by_attempt.values():
            for k, b in s["chapters"].items():
                a = agg.setdefault(k, [0, 0, 0])
                a[0] += b["questions"]; a[1] += b["wrong"]; a[2] += b["attempted"]
        for k, (nq, w, att) in agg.items():
            if k[1] == ps.UNTAGGED:
                continue
            assert (by[k]["questions"], by[k]["wrong"], by[k]["attempted"]) == (nq, w, att), k

        # 7. A new submission / answer-key change keeps saved stats right
        before = (await db.execute(select(func.count()).select_from(AttemptStats))).scalar()
        await stats_store.invalidate_quiz(db, list(old.by_quiz)[0])
        await db.commit()
        after = (await db.execute(select(func.count()).select_from(AttemptStats))).scalar()
        assert after < before
        new = await ps.student_progress(db, studs[0].id); new.pop("student"); new.pop("range"); new.pop("category"); new.pop("categories")
        close(ps._student_view(old, studs[0].id, 180), new, "after-invalidate")
    await engine.dispose()
    print("test_progress_stats PASSED")

asyncio.run(main())
