"""
Analytics Service: test analytics for one session or a whole quiz (all its sessions).
All results are plain dicts, serializable directly as JSON.

Rules (same as the result page):
- Only questions with an answer key count (a question without a key gives no marks to anyone).
- Every question of the test counts for every student: a question that was never opened is "skipped".
- correct / partial / wrong / skipped come from crud.session.evaluate_answer, so numerical and
  one-or-more-correct answers (stored as text) are not mistaken for skipped ones.
- accuracy = correct ÷ attempted (attempted = answered, not skipped); "score %" = marks ÷ full marks.
- A student only ever gets their own attempt back.
"""
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from crud.session import _pos_neg, evaluate_answer, has_answer_key
from models.all_models import Attempt, AttemptStatus, Question, QuizSession

DONE = [AttemptStatus.submitted, AttemptStatus.auto_submitted]
BUCKET_LABELS = ["0-20%", "21-40%", "41-60%", "61-80%", "81-100%"]


def _pct(a: float, b: float) -> float:
    return round(a / b * 100, 1) if b else 0.0


def _num(x: float) -> float:
    """2 decimals, and no '-0'."""
    x = round(float(x or 0), 2)
    return 0.0 if x == 0 else x


def _label(q: Question) -> str:
    txt = (q.text or "").strip()
    if not txt:
        return f"Q{(q.order_index or 0) + 1} (picture question)"
    return txt[:80] + "…" if len(txt) > 80 else txt


def _bucket(score: float, total: float) -> int:
    """0-20 … 81-100 % (a negative score goes in the first bucket, never the last)."""
    pct = score / total if total else 0
    return max(0, min(int(pct * 5), 4))


def _kind(q: Question, ans) -> str:
    if ans is None:
        return "skipped"
    k = evaluate_answer(q, ans.selected_option, ans.response_text)["kind"]
    return "skipped" if k == "ungraded" else k


def _build(attempts: list, questions: list, with_questions: bool) -> dict[str, Any]:
    """Everything except session information, from submitted attempts and the test's questions."""
    keyed = [q for q in questions if has_answer_key(q)]
    full_marks = sum(_pos_neg(q)[0] for q in keyed)
    sections = list(dict.fromkeys(q.section or "General" for q in keyed))
    n = len(attempts)

    # per question, totals across students
    qs = {q.id: {"correct": 0, "partial": 0, "wrong": 0, "skipped": 0, "time": 0} for q in keyed}
    # per section, totals across students
    ss = {s: {"score": 0.0, "correct": 0, "partial": 0, "wrong": 0, "skipped": 0, "time": 0} for s in sections}
    sec_q = {s: [q for q in keyed if (q.section or "General") == s] for s in sections}

    students = []
    scores, times = [], []
    for att in sorted(attempts, key=lambda a: (-(a.score or 0), a.time_taken_sec or 0)):
        by_q = {a.question_id: a for a in (att.answers or [])}
        my_sec = {s: {"section": s, "score": 0.0, "total_marks": _num(sum(_pos_neg(q)[0] for q in sec_q[s])),
                      "total_questions": len(sec_q[s]), "correct": 0, "partial": 0, "wrong": 0, "skipped": 0,
                      "time_taken_sec": 0} for s in sections}
        q_rows = []
        for q in keyed:
            ans = by_q.get(q.id)
            kind = _kind(q, ans)
            marks = float(ans.marks_awarded or 0) if ans and kind != "skipped" else 0.0
            secs = int(ans.time_taken_sec or 0) if ans else 0
            s = q.section or "General"
            qs[q.id][kind] += 1
            qs[q.id]["time"] += secs
            ss[s][kind] += 1
            ss[s]["score"] += marks
            ss[s]["time"] += secs
            m = my_sec[s]
            m[kind] += 1
            m["score"] += marks
            m["time_taken_sec"] += secs
            if with_questions:
                q_rows.append({
                    "question_id": q.id,
                    "order_index": q.order_index or 0,
                    "section": s,
                    "question_text": _label(q),
                    "result": kind,
                    "is_correct": kind == "correct",
                    "marks_awarded": _num(marks),
                    "time_taken_sec": secs,
                })
        for m in my_sec.values():
            attempted = m["correct"] + m["partial"] + m["wrong"]
            m["score"] = _num(m["score"])
            m["attempted"] = attempted
            m["score_pct"] = _pct(m["score"], m["total_marks"])
            m["accuracy_pct"] = _pct(m["correct"], attempted)
        score = float(att.score or 0)
        scores.append(score)
        times.append(int(att.time_taken_sec or 0))
        correct = sum(m["correct"] for m in my_sec.values())
        attempted = sum(m["attempted"] for m in my_sec.values())
        row = {
            "student_id": att.student_id,
            "student_name": att.student.name if att.student else "Student",
            "score": _num(score),
            "total_marks": _num(full_marks),
            "score_pct": _pct(score, full_marks),
            "accuracy_pct": _pct(correct, attempted),
            "correct": correct,
            "attempted": attempted,
            "total_questions": len(keyed),
            "time_taken_sec": int(att.time_taken_sec or 0),
            "rank": att.rank,
            "submitted_at": att.submitted_at.isoformat() if att.submitted_at else None,
            "section_breakdown": list(my_sec.values()),
        }
        if with_questions:
            row["question_breakdown"] = sorted(q_rows, key=lambda x: x["order_index"])
        students.append(row)

    question_stats = []
    for q in keyed:
        c = qs[q.id]
        attempted = c["correct"] + c["partial"] + c["wrong"]
        question_stats.append({
            "question_id": q.id,
            "number": (q.order_index or 0) + 1,
            "question_text": _label(q),
            "section": q.section or "General",
            "total_answers": n,
            "attempted": attempted,
            "correct": c["correct"],
            "partial": c["partial"],
            "wrong": c["wrong"],
            "skipped": c["skipped"],
            "accuracy": round(c["correct"] / n, 3) if n else 0,      # share of all students who got it fully right
            "accuracy_pct": _pct(c["correct"], n),
            "avg_time_sec": round(c["time"] / n, 1) if n else 0,
        })

    section_stats = []
    for s in sections:
        c = ss[s]
        nq = len(sec_q[s])
        attempted = c["correct"] + c["partial"] + c["wrong"]
        sec_full = sum(_pos_neg(q)[0] for q in sec_q[s])
        section_stats.append({
            "section": s,
            "total_questions": nq,
            "total_marks": _num(sec_full),
            "avg_score": _num(c["score"] / n) if n else 0,
            "score_pct": _pct(c["score"], sec_full * n),
            "accuracy_pct": _pct(c["correct"], attempted),          # correct ÷ attempted
            "attempt_pct": _pct(attempted, nq * n),                 # how much of the section was answered
            "correct": c["correct"], "partial": c["partial"], "wrong": c["wrong"], "skipped": c["skipped"],
            "avg_time_sec": round(c["time"] / (nq * n), 1) if nq and n else 0,   # per question per student
        })

    buckets = [0] * 5
    for s in scores:
        buckets[_bucket(s, full_marks)] += 1

    by_acc = sorted(question_stats, key=lambda x: (x["accuracy"], x["number"]))
    total_c = sum(q["correct"] for q in question_stats)
    total_att = sum(q["attempted"] for q in question_stats)
    avg_score = sum(scores) / n if n else 0
    most_skipped = max(question_stats, key=lambda x: x["skipped"], default=None)
    return {
        "total_submitted": n,
        "average_score": _num(avg_score),
        "highest_score": _num(max(scores)) if scores else 0,
        "lowest_score": _num(min(scores)) if scores else 0,
        "total_marks": _num(full_marks),
        "average_score_pct": _pct(avg_score, full_marks),
        "average_accuracy": round(total_c / total_att, 3) if total_att else 0,
        "average_accuracy_pct": _pct(total_c, total_att),         # correct ÷ attempted, all students
        "average_time_sec": round(sum(times) / n, 1) if n else 0,
        "score_distribution": {"labels": BUCKET_LABELS, "values": buckets},
        "question_stats": sorted(question_stats, key=lambda x: x["number"]),
        "section_stats": section_stats,
        "students": students,
        "hardest_question": by_acc[0] if len(by_acc) > 1 else None,
        "easiest_question": by_acc[-1] if len(by_acc) > 1 else None,
        "most_skipped": most_skipped if most_skipped and most_skipped["skipped"] > 0 else None,
    }


async def _questions(db: AsyncSession, quiz_id: str) -> list:
    res = await db.execute(select(Question).where(Question.quiz_id == quiz_id).order_by(Question.order_index))
    return list(res.scalars().all())


def _attempt_query(session_ids: list, student_id: Optional[str]):
    q = select(Attempt).options(selectinload(Attempt.student), selectinload(Attempt.answers)).where(
        Attempt.session_id.in_(session_ids), Attempt.status.in_(DONE))
    if student_id:
        q = q.where(Attempt.student_id == student_id)
    return q


# ── Session analytics ─────────────────────────────────────────────────────────

async def get_session_analytics(db: AsyncSession, session_id: str, student_id: str | None = None) -> dict[str, Any]:
    """Analytics for one session (a student gets only their own attempt)."""
    sess = (await db.execute(select(QuizSession).where(QuizSession.id == session_id))).scalar_one_or_none()
    if not sess:
        return {"total_submitted": 0, "message": "No submissions yet"}
    attempts = list((await db.execute(_attempt_query([session_id], student_id))).scalars().all())
    if not attempts:
        return {"total_submitted": 0, "message": "No submissions yet"}
    data = _build(attempts, await _questions(db, sess.quiz_id), with_questions=True)
    data["session_id"] = session_id
    return data


# ── Quiz-level analytics (across ALL sessions) ────────────────────────────────

async def get_quiz_analytics(db: AsyncSession, quiz_id: str, student_id: str | None = None) -> dict[str, Any]:
    """Analytics for a quiz across all its sessions (a student gets only their own attempts)."""
    sessions = list((await db.execute(
        select(QuizSession).where(QuizSession.quiz_id == quiz_id).order_by(QuizSession.created_at))).scalars().all())
    if not sessions:
        return {"total_sessions": 0, "total_attempts": 0, "total_submitted": 0, "message": "No sessions yet"}
    attempts = list((await db.execute(_attempt_query([s.id for s in sessions], student_id))).scalars().all())
    if not attempts:
        return {"total_sessions": len(sessions), "total_attempts": 0, "total_submitted": 0, "message": "No submissions yet"}

    data = _build(attempts, await _questions(db, quiz_id), with_questions=bool(student_id))
    full = data["total_marks"]
    trend = []
    for s in sessions:
        s_scores = [float(a.score or 0) for a in attempts if a.session_id == s.id]
        if s_scores:
            avg = sum(s_scores) / len(s_scores)
            trend.append({
                "session_id": s.id,
                "date": s.created_at.isoformat() if s.created_at else "",
                "count": len(s_scores),
                "avg_score": _num(avg),
                "avg_pct": _pct(avg, full),
            })
    data.update({
        "total_sessions": len(trend),          # sessions that have submissions
        "total_attempts": data["total_submitted"],
        "session_trend": trend,
    })
    return data
