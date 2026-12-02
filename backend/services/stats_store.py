"""
Saved analytics: the progress pages read these instead of every raw answer.

  attempt_stats — one row per submitted attempt, written right after submit
                  (and rebuilt on demand when missing or out of date):
                  score / time / subject buckets in small columns, and the
                  attempt's totals, chapter and question-type buckets as JSON.
  quiz_stats    — per-test batch numbers (question difficulty, chapter
                  accuracy), cached and refreshed when new attempts arrive.

StoredCohorts behaves like progress_service.Cohorts, but other students'
attempts are the light saved rows; only the student being viewed gets full
summaries (with per-question detail) built from their own answers.

Anything that changes how attempts are scored or tagged (answer keys, chapter
tags, edited questions) calls invalidate_quiz(); rows are rebuilt on next use.
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Iterable, Optional

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from models.all_models import Attempt, AttemptStats, Question, Quiz, QuizSession, QuizStats, User
from services import progress_service as ps

# Bump when the summary format or the way it is computed changes: old rows are rebuilt.
STATS_VERSION = 1
QUIZ_STATS_MAX_AGE = timedelta(minutes=10)   # refresh a test's batch numbers at most this often
REBUILD_CHUNK = 250                          # attempts rebuilt per step

_F = ("questions", "attempted", "correct", "partial", "wrong", "skipped", "time_sec", "score", "max", "negative")
_SEP = "\x1f"   # subject / chapter key separator inside JSON


# ── compact (de)serialisation ────────────────────────────────────────────────

def _pack(b: dict) -> list:
    return [b[f] for f in _F]


def _unpack(v: list) -> dict:
    return ps._finish({f: (v[i] if i < len(v) else 0) for i, f in enumerate(_F)})


def _unpack_raw(v: list) -> dict:
    """Bucket counts without the derived percentages (enough for sums and chapter history)."""
    return {"questions": v[0], "attempted": v[1], "correct": v[2], "partial": v[3], "wrong": v[4], "skipped": v[5],
            "time_sec": v[6], "score": round(v[7], 2), "max": round(v[8], 2), "negative": round(v[9], 2)}


def _row_from_summary(s: dict) -> dict:
    return {
        "attempt_id": s["attempt_id"],
        "quiz_id": s["quiz_id"],
        "student_id": s["student_id"],
        "session_id": s["session_id"],
        "version": STATS_VERSION,
        "submitted_at": s["date"],
        "score": s["score"],
        "total_marks": s["total_marks"],
        "score_pct": s["score_pct"],
        "time_taken_sec": s["time_taken_sec"],
        "auto_submitted": bool(s["auto_submitted"]),
        "subjects": json.dumps({k: _pack(v) for k, v in s["subjects"].items()}, separators=(",", ":")),
        "data": json.dumps({
            "t": _pack(s["totals"]),
            "c": {f"{k[0]}{_SEP}{k[1]}": _pack(v) for k, v in s["chapters"].items()},
            "q": {k: _pack(v) for k, v in s["question_types"].items()},
        }, separators=(",", ":")),
        "computed_at": datetime.utcnow(),
    }


def _light(r, with_data: bool = False) -> dict:
    """A saved row as a summary dict (no per-question detail)."""
    out = {
        "attempt_id": r.attempt_id,
        "student_id": r.student_id,
        "quiz_id": r.quiz_id,
        "session_id": r.session_id,
        "date": r.submitted_at,
        "score": r.score,
        "total_marks": r.total_marks,
        "score_pct": r.score_pct,
        "time_taken_sec": r.time_taken_sec,
        "auto_submitted": r.auto_submitted,
        # other students' subjects: only what rank / topper / batch comparisons read
        "subjects": {k: {"score": round(v[7], 2), "time_sec": v[6], "max": round(v[8], 2), "score_pct": ps._pct(v[7], v[8])}
                     for k, v in json.loads(r.subjects or "{}").items()},
        "per_question": [],
    }
    if with_data:
        d = json.loads(r.data or "{}")
        out["totals"] = _unpack(d.get("t") or [])
        out["chapters"] = {tuple(k.split(_SEP, 1)): _unpack_raw(v) for k, v in (d.get("c") or {}).items()}
        out["question_types"] = {k: _unpack_raw(v) for k, v in (d.get("q") or {}).items()}
    return out


async def _upsert(db: AsyncSession, model, rows: list[dict], key: str) -> None:
    if not rows:
        return
    dialect = db.bind.dialect.name if db.bind is not None else "postgresql"
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    cols = [c for c in rows[0] if c != key]
    for i in range(0, len(rows), 500):
        stmt = insert(model).values(rows[i:i + 500])
        stmt = stmt.on_conflict_do_update(index_elements=[key], set_={c: getattr(stmt.excluded, c) for c in cols})
        await db.execute(stmt)


# ── attempt rows ─────────────────────────────────────────────────────────────

async def save_attempt_stats(db: AsyncSession, attempt_ids: Iterable[str] = (), quiz_ids: Iterable[str] = ()) -> int:
    """(Re)build saved rows for these attempts, or for every submitted attempt of these quizzes."""
    attempt_ids, quiz_ids = list(attempt_ids), list(quiz_ids)
    if not attempt_ids and not quiz_ids:
        return 0
    data = await ps._load(db, quiz_ids or None, attempt_ids=attempt_ids or None)
    rows = []
    for att in data["attempts"]:
        s = ps._summarize(att, data["questions"].get(att["quiz_id"], []), data["answers"].get(att["id"], {}))
        rows.append(_row_from_summary(s))
    await _upsert(db, AttemptStats, rows, "attempt_id")
    return len(rows)


async def ensure_attempt_stats(db: AsyncSession, quiz_ids: Optional[Iterable[str]] = None) -> int:
    """Build any missing / out-of-date rows for these quizzes (None = all). Returns rows built."""
    q = (
        select(Attempt.id, QuizSession.quiz_id)
        .join(QuizSession, Attempt.session_id == QuizSession.id)
        .outerjoin(AttemptStats, AttemptStats.attempt_id == Attempt.id)
        .where(Attempt.status.in_(ps.DONE))
        .where((AttemptStats.attempt_id.is_(None)) | (AttemptStats.version != STATS_VERSION))
    )
    if quiz_ids is not None:
        quiz_ids = list(set(quiz_ids))
        if not quiz_ids:
            return 0
        q = q.where(QuizSession.quiz_id.in_(quiz_ids))
    missing = (await db.execute(q)).all()
    if not missing:
        return 0
    import asyncio
    by_quiz: dict[str, list[str]] = defaultdict(list)
    for aid, qid in missing:
        by_quiz[qid].append(aid)
    built = 0
    for qid, ids in by_quiz.items():
        for i in range(0, len(ids), REBUILD_CHUNK):   # small chunks: other requests get a turn in between
            built += await save_attempt_stats(db, attempt_ids=ids[i:i + REBUILD_CHUNK])
            await asyncio.sleep(0)
    await db.flush()
    return built


async def invalidate_quiz(db: AsyncSession, quiz_id: str) -> None:
    """Scores, keys or chapter tags of a test changed: drop its saved numbers (rebuilt on next use)."""
    await db.execute(delete(AttemptStats).where(AttemptStats.quiz_id == quiz_id))
    await db.execute(delete(QuizStats).where(QuizStats.quiz_id == quiz_id))
    _BATCH_CACHE.clear()


async def record_submission(db: AsyncSession, attempt_id: str) -> None:
    """Called after a submit is committed. Never raises: a missing row is rebuilt later."""
    try:
        await save_attempt_stats(db, attempt_ids=[attempt_id])
        await db.commit()
    except Exception as e:
        await db.rollback()
        print(f"[stats] could not save attempt stats for {attempt_id[:8]}: {e}")


# ── per-test batch numbers ───────────────────────────────────────────────────

async def quiz_stats(db: AsyncSession, quiz_ids: Iterable[str]) -> dict[str, dict]:
    """{quiz_id: {"difficulty": {qid: {"p","level","n"}}, "chapter_accuracy": {(subj, ch): pct}, "chapters": {(subj, ch): bucket}}}"""
    quiz_ids = list(set(quiz_ids))
    if not quiz_ids:
        return {}
    counts = dict((await db.execute(
        select(AttemptStats.quiz_id, func.count()).where(AttemptStats.quiz_id.in_(quiz_ids)).group_by(AttemptStats.quiz_id)
    )).all())
    cached = {r.quiz_id: r for r in (await db.execute(select(QuizStats).where(QuizStats.quiz_id.in_(quiz_ids)))).scalars().all()}
    now = datetime.utcnow()
    out, fresh_rows = {}, []
    for qid in quiz_ids:
        c = cached.get(qid)
        n = counts.get(qid, 0)
        usable = c is not None and c.version == STATS_VERSION and (
            c.attempts == n or (now - c.computed_at) < QUIZ_STATS_MAX_AGE
        )
        if usable:
            out[qid] = _decode_quiz_stats(json.loads(c.data or "{}"))
            continue
        raw = await _build_quiz_stats(db, qid)
        fresh_rows.append({"quiz_id": qid, "version": STATS_VERSION, "attempts": n,
                           "data": json.dumps(raw, separators=(",", ":")), "computed_at": now})
        out[qid] = _decode_quiz_stats(raw)
    await _upsert(db, QuizStats, fresh_rows, "quiz_id")
    return out


async def _build_quiz_stats(db: AsyncSession, quiz_id: str) -> dict:
    """Difficulty from one SQL aggregate over the test's answers; chapters from the saved rows."""
    questions = (await db.execute(
        select(Question.id, Question.correct_answer, Question.raw_answer, Question.question_type)
        .where(Question.quiz_id == quiz_id)
    )).all()
    from types import SimpleNamespace
    graded = {q.id for q in questions if ps.has_answer_key(SimpleNamespace(**q._mapping))}
    # n = submitted attempts in which the question counts (answered, or it existed when they submitted)
    rows = (await db.execute(text("""
        SELECT q.id AS qid,
               SUM(CASE WHEN an.is_correct THEN 1 ELSE 0 END) AS ok,
               COUNT(*) AS n
        FROM attempts a
        JOIN quiz_sessions s ON s.id = a.session_id
        JOIN questions q ON q.quiz_id = s.quiz_id
        LEFT JOIN answers an ON an.attempt_id = a.id AND an.question_id = q.id
        WHERE s.quiz_id = :quiz AND a.status IN ('submitted', 'auto_submitted')
          AND (an.id IS NOT NULL OR q.created_at <= COALESCE(a.submitted_at, a.started_at))
        GROUP BY q.id
    """), {"quiz": quiz_id})).all()
    difficulty = {r.qid: [int(r.ok or 0), int(r.n or 0)] for r in rows if r.qid in graded}

    chapters: dict[str, list] = {}
    for (blob,) in (await db.execute(select(AttemptStats.data).where(AttemptStats.quiz_id == quiz_id))).all():
        for k, v in (json.loads(blob or "{}").get("c") or {}).items():
            acc = chapters.get(k)
            if acc is None:
                chapters[k] = list(v)
            else:
                for i, x in enumerate(v):
                    acc[i] += x
    return {"d": difficulty, "c": chapters}


def _decode_quiz_stats(raw: dict) -> dict:
    diff = {}
    for qid, (ok, n) in (raw.get("d") or {}).items():
        p = ok / n if n else 0.0
        level = None
        if n >= ps.MIN_RATED_COHORT:
            level = "easy" if p >= ps.EASY_P else "hard" if p < ps.HARD_P else "medium"
        diff[qid] = {"p": round(p, 3), "level": level, "n": n}
    chapters = {tuple(k.split(_SEP, 1)): _unpack(v) for k, v in (raw.get("c") or {}).items()}
    return {
        "difficulty": diff,
        "chapters": chapters,
        "chapter_accuracy": {k: ps._pct(b["correct"], b["attempted"]) for k, b in chapters.items()},
    }


# ── cohorts built from saved rows ────────────────────────────────────────────

class StoredCohorts(ps.Cohorts):
    """Same interface as Cohorts; other students' attempts are light saved rows."""

    def __init__(self, quizzes: dict, users: dict, rows: list[dict], full: list[dict], qstats: dict):
        self.data = {"quizzes": quizzes, "users": users}
        self.by_quiz = defaultdict(list)
        self.by_attempt = {}
        self._difficulty_cache = {}
        self._qstats = qstats
        full_by_id = {s["attempt_id"]: s for s in full}
        for r in rows:
            s = full_by_id.get(r["attempt_id"], r)
            self.by_quiz[s["quiz_id"]].append(s)
            self.by_attempt[s["attempt_id"]] = s
        self._percentiles: dict[str, dict] = {}

    def question_difficulty(self, quiz_id: str) -> dict[str, dict]:
        return (self._qstats.get(quiz_id) or {}).get("difficulty", {})

    def chapter_batch_accuracy(self, quiz_id: str) -> dict:
        return (self._qstats.get(quiz_id) or {}).get("chapter_accuracy", {})

    def ranks(self, quiz_id: str) -> dict[str, tuple[int, float, int]]:
        """{attempt_id: (rank, percentile, n)} for a whole test in one sort (same rules as standing())."""
        if quiz_id in self._percentiles:
            return self._percentiles[quiz_id]
        cohort = self.by_quiz[quiz_id]
        n = len(cohort)
        order = sorted(cohort, key=lambda c: (-c["score"], c["time_taken_sec"]))
        scores_sorted = sorted(c["score"] for c in cohort)
        import bisect
        out = {}
        rank = 0
        prev = None
        for i, c in enumerate(order):
            key = (c["score"], c["time_taken_sec"])
            if key != prev:
                rank = i + 1
                prev = key
            le = bisect.bisect_right(scores_sorted, c["score"])
            out[c["attempt_id"]] = (rank, ps._r(100.0 * le / n, 2) if n else None, n)
        self._percentiles[quiz_id] = out
        return out


async def load_cohorts(
    db: AsyncSession,
    quiz_ids: Optional[Iterable[str]] = None,
    student_id: Optional[str] = None,
    need_quiz_stats: bool = True,
    with_data: bool = False,
) -> StoredCohorts:
    """
    Cohorts for these quizzes (None = all) from saved rows. The student's own
    attempts get full summaries built from their answers. with_data=True also
    reads every row's chapter / question-type buckets (batch pages).
    """
    await ensure_attempt_stats(db, quiz_ids)
    cols = [AttemptStats.attempt_id, AttemptStats.student_id, AttemptStats.quiz_id, AttemptStats.session_id,
            AttemptStats.submitted_at, AttemptStats.score, AttemptStats.total_marks, AttemptStats.score_pct,
            AttemptStats.time_taken_sec, AttemptStats.auto_submitted, AttemptStats.subjects]
    if with_data:
        cols.append(AttemptStats.data)
    q = select(*cols)
    if quiz_ids is not None:
        quiz_ids = list(set(quiz_ids))
        q = q.where(AttemptStats.quiz_id.in_(quiz_ids or ["-"]))
    rows = [_light(r, with_data) for r in (await db.execute(q)).all()]
    qids = sorted({r["quiz_id"] for r in rows})

    quizzes = {}
    if qids:
        for r in (await db.execute(
            select(Quiz.id, Quiz.title, Quiz.subject, Quiz.created_at, Quiz.availability_start).where(Quiz.id.in_(qids))
        )).all():
            quizzes[r.id] = dict(r._mapping)
    sids = sorted({r["student_id"] for r in rows})
    users = {}
    if sids:
        for i in range(0, len(sids), 5000):
            for r in (await db.execute(select(User.id, User.name, User.email).where(User.id.in_(sids[i:i + 5000])))).all():
                users[r.id] = dict(r._mapping)

    full = []
    if student_id is not None:
        own = await ps._load(db, qids, student_id=student_id)
        for att in own["attempts"]:
            full.append(ps._summarize(att, own["questions"].get(att["quiz_id"], []), own["answers"].get(att["id"], {})))
    qstats = await quiz_stats(db, qids) if (need_quiz_stats and qids) else {}
    return StoredCohorts(quizzes, users, rows, full, qstats)


async def chapter_wrong_attempted(db: AsyncSession) -> dict:
    """{(subject, chapter): {student_id: [wrong, attempted]}} summed over every saved attempt."""
    out: dict = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    res = await db.stream(select(AttemptStats.student_id, AttemptStats.data).execution_options(yield_per=2000))
    async for sid, blob in res:
        for k, v in (json.loads(blob or "{}").get("c") or {}).items():
            cell = out[k][sid]
            cell[0] += v[4]
            cell[1] += v[1]
    return {tuple(k.split(_SEP, 1)): v for k, v in out.items()}


async def saved_attempts_for(db: AsyncSession, student_ids: list[str]) -> dict[str, list[dict]]:
    """Saved rows (with chapter data) of these students, grouped per student."""
    out: dict[str, list[dict]] = defaultdict(list)
    if not student_ids:
        return out
    cols = [AttemptStats.attempt_id, AttemptStats.student_id, AttemptStats.quiz_id, AttemptStats.session_id,
            AttemptStats.submitted_at, AttemptStats.score, AttemptStats.total_marks, AttemptStats.score_pct,
            AttemptStats.time_taken_sec, AttemptStats.auto_submitted, AttemptStats.subjects, AttemptStats.data]
    for r in (await db.execute(select(*cols).where(AttemptStats.student_id.in_(student_ids)))).all():
        out[r.student_id].append(_light(r, with_data=True))
    for v in out.values():
        v.sort(key=lambda s: s["date"] or datetime.min)
    return out


# ── admin batch page cache (one worker: an in-process cache is enough) ───────

_BATCH_CACHE: dict = {}
BATCH_CACHE_SEC = 120


async def backfill() -> None:
    """Startup job: build missing / outdated rows one test at a time, then each test's batch numbers."""
    import asyncio
    from database.config import AsyncSessionLocal
    await asyncio.sleep(5)   # let the server start answering first
    try:
        async with AsyncSessionLocal() as db:
            quiz_ids = (await db.execute(
                select(QuizSession.quiz_id).join(Attempt, Attempt.session_id == QuizSession.id)
                .where(Attempt.status.in_(ps.DONE)).distinct()
            )).scalars().all()
        built = 0
        for qid in quiz_ids:
            async with AsyncSessionLocal() as db:
                built += await ensure_attempt_stats(db, [qid])
                await quiz_stats(db, [qid])
                await db.commit()
            await asyncio.sleep(0)   # give requests a turn between tests
        if built:
            print(f"[stats] backfill: saved {built} attempt summaries across {len(quiz_ids)} tests")
    except asyncio.CancelledError:
        raise
    except Exception as e:
        print(f"[stats] backfill stopped: {e}")
