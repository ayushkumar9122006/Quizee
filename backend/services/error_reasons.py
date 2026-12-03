"""
"Why did I get it wrong / leave it?" — the student's own reason for a wrong,
partly right or not attempted question, saved on answers.error_reason (a blank
answer row is created for a question that was never opened).

Facts (time, marks, batch difficulty) come from the saved answers; the reason
is the one thing only the student knows, so they tap it themselves. Progress
pages show tagged reasons as "you marked", never as a guess about the student.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.all_models import Answer, Attempt, MistakeItem, Question, QuizSession

REASONS: dict[str, str] = {
    "concept": "Concept not clear",
    "formula": "Formula slip",
    "calculation": "Calculation mistake",
    "misread": "Misread the question",
    "guess": "Guessed",
    "time": "Time pressure",
    "unsure": "Not sure, left it",
}

# Which reasons fit which outcome (a skipped question cannot be a calculation slip)
WRONG_REASONS = ("concept", "formula", "calculation", "misread", "guess", "time")
SKIP_REASONS = ("concept", "formula", "time", "unsure")

REASON_ACTIONS: dict[str, str] = {
    "concept": "Re-read the theory for these chapters, then solve 10 easy questions before harder ones.",
    "formula": "Make a one-page formula sheet for these chapters and revise it the day before each test.",
    "calculation": "Write every step and re-check the arithmetic before marking; practise numericals without a calculator.",
    "misread": "Underline what is asked (units, 'not', 'incorrect', 'one or more') before you start solving.",
    "guess": "Attempt only when you can rule out at least two options; a blank costs nothing.",
    "time": "Leave a question after 3 minutes and come back to it; finish the easy ones first.",
    "unsure": "Practise these chapters until you can rule out two options; then attempting is worth the risk.",
}


def labels() -> list[dict]:
    return [{"key": k, "label": v, "wrong": k in WRONG_REASONS, "skipped": k in SKIP_REASONS} for k, v in REASONS.items()]


def fits(kind: str, reason: Optional[str]) -> bool:
    if reason is None:
        return True
    return reason in (SKIP_REASONS if kind == "skipped" else WRONG_REASONS)


async def attempt_reasons(db: AsyncSession, attempt_id: str) -> Optional[dict]:
    """Wrong, partly right and not attempted questions of one submitted attempt, with the reason set on each."""
    from services import progress_service as ps
    data = await ps._load(db, attempt_ids=[attempt_id])
    if not data["attempts"]:
        return None
    att = data["attempts"][0]
    s = ps._summarize(att, data["questions"].get(att["quiz_id"], []), data["answers"].get(att["id"], {}))
    items = [
        {
            "question_id": pq["question_id"], "number": pq["number"], "subject": pq["subject"],
            "chapter": pq["chapter"], "kind": pq["kind"], "time_sec": pq["time"],
            "marks": pq["marks"], "marks_lost": ps._r(pq["max"] - pq["marks"], 2), "reason": pq["reason"],
        }
        for pq in s["per_question"] if pq["kind"] in ("wrong", "partial", "skipped")
    ]
    return {"attempt_id": attempt_id, "reasons": labels(), "items": items,
            "tagged": sum(1 for i in items if i["reason"]), "total": len(items)}


async def set_reason(db: AsyncSession, attempt_id: str, question_id: str, reason: Optional[str]) -> str:
    """
    Save (or clear, reason=None) the reason on one answer.
    Returns "ok", "not_found", "not_wrong" (a correct answer takes no reason)
    or "bad_reason" (e.g. "calculation" on a question that was not attempted).
    """
    from services.notebook_service import _kind_of
    ans = (await db.execute(
        select(Answer).where(Answer.attempt_id == attempt_id, Answer.question_id == question_id)
    )).scalar_one_or_none()
    if ans is None:
        # never opened in the test: it is a skipped question if it belongs to this test
        quiz_id = (await db.execute(
            select(QuizSession.quiz_id).join(Attempt, Attempt.session_id == QuizSession.id).where(Attempt.id == attempt_id)
        )).scalar_one_or_none()
        q_quiz = (await db.execute(select(Question.quiz_id).where(Question.id == question_id))).scalar_one_or_none()
        if quiz_id is None or q_quiz != quiz_id:
            return "not_found"
        if not fits("skipped", reason):
            return "bad_reason"
        if reason is None:
            return "ok"
        db.add(Answer(attempt_id=attempt_id, question_id=question_id, selected_option=None, response_text=None,
                      is_correct=False, marks_awarded=0.0, time_taken_sec=0, error_reason=reason))
        await db.flush()
        return "ok"
    kind = _kind_of(ans)
    if kind == "correct":
        return "not_wrong"
    if not fits(kind, reason):
        return "bad_reason"
    ans.error_reason = reason
    await db.flush()
    return "ok"


async def set_reason_for_item(db: AsyncSession, student_id: str, item_id: str, reason: Optional[str]) -> str:
    """Same, from a Mistake Notebook item (writes to the answer in the test it came from)."""
    item = (await db.execute(
        select(MistakeItem).where(MistakeItem.id == item_id, MistakeItem.student_id == student_id)
    )).scalar_one_or_none()
    if item is None:
        return "not_found"
    if not item.source_attempt_id:
        return "not_wrong"
    owner = (await db.execute(select(Attempt.student_id).where(Attempt.id == item.source_attempt_id))).scalar_one_or_none()
    if owner != student_id:
        return "not_found"
    return await set_reason(db, item.source_attempt_id, item.question_id, reason)


async def reasons_for_items(db: AsyncSession, items: list[tuple[str, Optional[str], str]]) -> dict[str, Optional[str]]:
    """{item_id: reason} for [(item_id, source_attempt_id, question_id)]."""
    pairs = [(a, q) for _, a, q in items if a]
    if not pairs:
        return {}
    att_ids = sorted({a for a, _ in pairs})
    found = {
        (r.attempt_id, r.question_id): r.error_reason
        for r in (await db.execute(
            select(Answer.attempt_id, Answer.question_id, Answer.error_reason).where(Answer.attempt_id.in_(att_ids))
        )).all()
    }
    return {iid: found.get((a, q)) for iid, a, q in items if a}
