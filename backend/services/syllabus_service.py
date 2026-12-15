"""
"My Syllabus": each student marks every chapter Done / Half done / Not started.

Why: students write full-syllabus mocks long before they finish the syllabus. Questions from a
chapter they have not started are not a weakness, so analytics must not rank those chapters as
"weak", call them "avoiding" or count them as "easy marks dropped". This module decides, for every
question of every test, whether it was inside the student's syllabus ON THE TEST DATE:

  out   — the chapter was "Not started" on that date, or the student tagged the question
          "Chapter not studied yet"
  half  — the chapter was "Half done" (counted as studied, but shown separately)
  in    — "Done", or no status given (unknown counts as studied: nothing is hidden by default)

The status on a date comes from chapter_status_log (every change is kept, nothing is deleted).
For a test older than the first entry of a chapter, the first entry is used: a student who sets up
the map today describes where they stood in their recent tests too.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.all_models import Answer, Attempt, AttemptStatus, ChapterStatus, ChapterStatusLog, Question, Quiz, QuizSession
from services.jee_syllabus import SUBJECTS, SYLLABUS, canonical_chapter, infer_subject

STATUSES = ("done", "half", "not_started")
SET_STATUSES = STATUSES + ("unset",)
LABELS = {"done": "Done", "half": "Half done", "not_started": "Not started"}
WEIGHT = {"done": 1.0, "half": 0.5, "not_started": 0.0}
NOT_STUDIED = "not_studied"


def _key(subject: Optional[str], chapter: Optional[str]) -> tuple[str, str]:
    ch = canonical_chapter(chapter) or (chapter or "").strip()
    return (subject or "").strip(), ch.lower()


class SyllabusScope:
    """Chapter statuses of one student, with their history."""

    def __init__(self, current: Iterable[dict] = (), log: Iterable[dict] = ()):
        self.current: dict[tuple[str, str], dict] = {}
        for r in current:
            if r["status"] in STATUSES:
                self.current[_key(r["subject"], r["chapter"])] = r
        self.history: dict[tuple[str, str], list[tuple[datetime, str]]] = defaultdict(list)
        for r in sorted(log, key=lambda r: r["changed_at"]):
            self.history[_key(r["subject"], r["chapter"])].append((r["changed_at"], r["status"]))

    @property
    def is_set(self) -> bool:
        return bool(self.current)

    def status_now(self, subject: str, chapter: str) -> Optional[str]:
        r = self.current.get(_key(subject, chapter))
        return r["status"] if r else None

    def status_at(self, subject: str, chapter: str, when: Optional[datetime]) -> Optional[str]:
        k = _key(subject, chapter)
        h = self.history.get(k)
        if not h:
            st = self.status_now(subject, chapter)
            return st
        if when is None:
            st = h[-1][1]
        else:
            before = [s for t, s in h if t <= when]
            if before:
                st = before[-1]
            elif h[-1][1] not in STATUSES:
                # The student cleared this chapter again: nothing known for tests before the first mark.
                return None
            else:
                # Marked only after this test: the first mark is the best guess for the test day.
                st = h[0][1]
        return st if st in STATUSES else None

    def scope_of(self, pq: dict, when: Optional[datetime]) -> str:
        if pq.get("reason") == NOT_STUDIED:
            return "out"
        st = self.status_at(pq["subject"], pq["chapter"], when)
        if st == "not_started":
            return "out"
        return "half" if st == "half" else "in"


EMPTY_SCOPE = SyllabusScope()


async def load_scope(db: AsyncSession, student_id: str) -> SyllabusScope:
    cur = (await db.execute(
        select(ChapterStatus.subject, ChapterStatus.chapter, ChapterStatus.status, ChapterStatus.updated_at)
        .where(ChapterStatus.student_id == student_id)
    )).all()
    log = (await db.execute(
        select(ChapterStatusLog.subject, ChapterStatusLog.chapter, ChapterStatusLog.status, ChapterStatusLog.changed_at)
        .where(ChapterStatusLog.student_id == student_id)
    )).all()
    return SyllabusScope([dict(r._mapping) for r in cur], [dict(r._mapping) for r in log])


# ── applying the scope to progress summaries ─────────────────────────────────

def apply_scope(summaries: Iterable[dict], scope: SyllabusScope) -> None:
    """Mark every question of these (full) summaries with pq["scope"] = in | half | out."""
    for s in summaries:
        for pq in s.get("per_question") or []:
            pq["scope"] = scope.scope_of(pq, s.get("date"))


def in_view(s: dict) -> dict:
    """The same summary with only the questions inside the student's syllabus (scope in / half)."""
    from services import progress_service as ps
    total = ps._blank_bucket()
    subjects: dict = defaultdict(ps._blank_bucket)
    chapters: dict = defaultdict(ps._blank_bucket)
    qtypes: dict = defaultdict(ps._blank_bucket)
    keep = [pq for pq in s.get("per_question") or [] if pq.get("scope", "in") != "out"]
    for pq in keep:
        args = (pq["kind"], pq["marks"], pq["max"], pq["time"])
        ps._add(total, *args)
        ps._add(subjects[pq["subject"]], *args)
        ps._add(chapters[(pq["subject"], pq["chapter"])], *args)
        ps._add(qtypes[pq["question_type"]], *args)
    return {
        **s,
        "totals": ps._finish(total),
        "subjects": {k: ps._finish(v) for k, v in subjects.items()},
        "chapters": {k: ps._finish(v) for k, v in chapters.items()},
        "question_types": {k: ps._finish(v) for k, v in qtypes.items()},
        "per_question": keep,
    }


def split(s: dict) -> dict:
    """Overall vs on-syllabus numbers of one summary (scope already applied)."""
    from services import progress_service as ps
    b_in, b_out = ps._blank_bucket(), ps._blank_bucket()
    out_chapters: dict = defaultdict(lambda: {"questions": 0, "max": 0.0})
    half_q = 0
    for pq in s.get("per_question") or []:
        sc = pq.get("scope", "in")
        ps._add(b_out if sc == "out" else b_in, pq["kind"], pq["marks"], pq["max"], pq["time"])
        if sc == "out":
            c = out_chapters[(pq["subject"], pq["chapter"])]
            c["questions"] += 1
            c["max"] += pq["max"]
        elif sc == "half":
            half_q += 1
    i, o = ps._finish(b_in), ps._finish(b_out)
    total_max = i["max"] + o["max"]
    return {
        "on_syllabus": {"score": i["score"], "max": i["max"], "score_pct": i["score_pct"], "accuracy": i["accuracy"],
                        "questions": i["questions"], "attempted": i["attempted"], "correct": i["correct"],
                        "wrong": i["wrong"], "skipped": i["skipped"], "half_done_questions": half_q},
        "outside": {"questions": o["questions"], "max": o["max"], "attempted": o["attempted"], "correct": o["correct"],
                    "wrong": o["wrong"], "net": o["score"],
                    "chapters": [{"subject": k[0], "chapter": k[1], "questions": v["questions"], "max": ps._r(v["max"], 2)}
                                 for k, v in sorted(out_chapters.items(), key=lambda kv: -kv[1]["max"])]},
        "coverage_pct": ps._pct(i["max"], total_max),
    }


# ── the map: read, suggest, save ─────────────────────────────────────────────

async def _evidence(db: AsyncSession, student_id: str) -> dict[tuple[str, str], dict]:
    """Per chapter: last 'not studied' tag date and how many questions were answered right, from past tests."""
    rows = (await db.execute(
        select(Question.subject, Question.section, Quiz.subject.label("quiz_subject"), Question.chapter,
               Answer.error_reason, Answer.is_correct, Attempt.submitted_at)
        .join(Answer, Answer.question_id == Question.id)
        .join(Attempt, Attempt.id == Answer.attempt_id)
        .join(QuizSession, QuizSession.id == Attempt.session_id)
        .join(Quiz, Quiz.id == QuizSession.quiz_id)
        .where(Attempt.student_id == student_id, Question.chapter.isnot(None),
               Attempt.status.in_([AttemptStatus.submitted.value, AttemptStatus.auto_submitted.value]))
    )).all()
    ev: dict = defaultdict(lambda: {"tagged_at": None, "tagged": 0, "correct": 0, "last_correct_at": None})
    for r in rows:
        subj = r.subject or infer_subject(r.section, r.quiz_subject)
        if subj not in SUBJECTS:
            continue
        e = ev[_key(subj, r.chapter)]
        when = r.submitted_at
        if r.error_reason == NOT_STUDIED:
            e["tagged"] += 1
            if when and (e["tagged_at"] is None or when > e["tagged_at"]):
                e["tagged_at"] = when
        elif r.is_correct:
            e["correct"] += 1
            if when and (e["last_correct_at"] is None or when > e["last_correct_at"]):
                e["last_correct_at"] = when
    return ev


def _suggest(e: Optional[dict]) -> Optional[dict]:
    if not e:
        return None
    if e["tagged"] and (e["last_correct_at"] is None or (e["tagged_at"] and e["tagged_at"] >= e["last_correct_at"])):
        n = e["tagged"]
        return {"status": "not_started", "why": f"You tagged {n} question{'s' if n != 1 else ''} 'Chapter not studied yet'"}
    if e["correct"] >= 3:
        return {"status": "done", "why": f"You answered {e['correct']} questions from it correctly in tests"}
    return None


async def get_map(db: AsyncSession, student_id: str) -> dict:
    scope = await load_scope(db, student_id)
    ev = await _evidence(db, student_id)
    subjects = []
    totals = {"done": 0, "half": 0, "not_started": 0, "unset": 0}
    suggestions = 0
    for subj in SUBJECTS:
        chapters = []
        weight = 0.0
        for ch, _ in SYLLABUS[subj]:
            st = scope.status_now(subj, ch)
            row = scope.current.get(_key(subj, ch))
            sug = None if st else _suggest(ev.get(_key(subj, ch)))
            if sug:
                suggestions += 1
            totals[st or "unset"] += 1
            weight += WEIGHT.get(st, 0.0)
            chapters.append({"chapter": ch, "status": st, "updated_at": row["updated_at"] if row else None,
                             "suggestion": sug})
        n = len(chapters)
        subjects.append({
            "subject": subj, "chapters": chapters,
            "coverage_pct": round(100.0 * weight / n, 1) if n else 0.0,
            "counts": {k: sum(1 for c in chapters if (c["status"] or "unset") == k) for k in totals},
        })
    n_all = sum(len(s["chapters"]) for s in subjects)
    w_all = sum(WEIGHT.get(c["status"], 0.0) for s in subjects for c in s["chapters"])
    return {
        "subjects": subjects,
        "counts": totals,
        "coverage_pct": round(100.0 * w_all / n_all, 1) if n_all else 0.0,
        "is_set": scope.is_set,
        "suggestions": suggestions,
        "labels": LABELS,
    }


def valid_chapter(subject: str, chapter: str) -> Optional[str]:
    """Canonical chapter name when it belongs to that subject, else None."""
    if subject not in SUBJECTS:
        return None
    ch = canonical_chapter(chapter)
    if not ch:
        return None
    return ch if any(c == ch for c, _ in SYLLABUS[subject]) else None


async def set_statuses(db: AsyncSession, student_id: str, items: list[dict], source: str = "student") -> int:
    """Save chapter statuses; every change is logged. Returns how many changed."""
    now = datetime.utcnow()
    existing = {
        (r.subject, r.chapter): r for r in (await db.execute(
            select(ChapterStatus).where(ChapterStatus.student_id == student_id)
        )).scalars().all()
    }
    changed = 0
    for it in items:
        subj, ch, st = it["subject"], it["chapter"], it["status"]
        row = existing.get((subj, ch))
        if row is not None and row.status == st:
            continue
        if row is None:
            if st == "unset":
                continue
            row = ChapterStatus(student_id=student_id, subject=subj, chapter=ch, status=st, source=source, updated_at=now)
            db.add(row)
            existing[(subj, ch)] = row
        else:
            row.status, row.source, row.updated_at = st, source, now
        db.add(ChapterStatusLog(student_id=student_id, subject=subj, chapter=ch, status=st, source=source, changed_at=now))
        changed += 1
    await db.flush()
    return changed
