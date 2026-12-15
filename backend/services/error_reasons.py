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

# The 9 reasons a student can tap, for a wrong / partly right answer and for a skipped question alike
# (owner's list, Dec 2026). Keys of the older list are kept where the meaning is the same, so earlier
# tags still count; "guess" is no longer offered but old tags with it are still shown.
REASONS: dict[str, str] = {
    "not_studied": "Chapter not studied yet",
    "formula": "Formula not remembered",
    "time": "Lack of time",
    "unsure": "Not confident to solve",
    "fear": "Fear of the question",
    "concept": "Could not recall the concept (lack of revision)",
    "calculation": "Calculation mistake",
    "not_understood": "Did not understand the question",
    "misread": "Misread the question",
    "guess": "Guessed",          # old, not offered any more
}

OFFERED = ("not_studied", "formula", "time", "unsure", "fear", "concept", "calculation", "not_understood", "misread")
WRONG_REASONS = OFFERED
SKIP_REASONS = OFFERED

REASON_ACTIONS: dict[str, str] = {
    "not_studied": "Finish these chapters from the theory first, then try their questions in the next test.",
    "formula": "Make a one-page formula sheet for these chapters and revise it the day before each test.",
    "time": "Leave a question after 3 minutes and come back to it; finish the easy ones first.",
    "unsure": "Practise these chapters until you can rule out two options; then attempting is worth the risk.",
    "fear": "Read the question once calmly and write what is given; long questions are often easy steps. Practise a few such questions untimed.",
    "concept": "Revise these chapters every week (short notes, then 10 easy questions) so the ideas stay fresh.",
    "calculation": "Write every step and re-check the arithmetic before marking; practise numericals without a calculator.",
    "not_understood": "Re-read the question slowly, then look at the solution to see what it was asking; practise similar questions.",
    "misread": "Underline what is asked (units, 'not', 'incorrect', 'one or more') before you start solving.",
    "guess": "Attempt only when you can rule out at least two options; a blank costs nothing.",
}


# The 9 reasons fall into three kinds of problem, each with a different fix (used by My Progress)
GROUPS: list[dict] = [
    {"key": "knowledge", "label": "Knowledge gaps", "reasons": ("not_studied", "formula", "concept"),
     "fix": "Study: finish the chapter, make a formula sheet, revise weekly."},
    {"key": "pressure", "label": "Exam pressure", "reasons": ("time", "unsure", "fear", "guess"),
     "fix": "Exam practice: timed sections, leave hard ones early, attempt only when you can rule out options."},
    {"key": "careless", "label": "Silly mistakes", "reasons": ("calculation", "misread", "not_understood"),
     "fix": "Care: underline what is asked, write every step, re-check before you mark."},
]
GROUP_OF: dict[str, str] = {r: g["key"] for g in GROUPS for r in g["reasons"]}


def labels() -> list[dict]:
    return [{"key": k, "label": REASONS[k], "wrong": k in WRONG_REASONS, "skipped": k in SKIP_REASONS} for k in OFFERED]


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
    from services.study_coach import suggest_reason
    from services.syllabus_service import load_scope
    scope = await load_scope(db, att["student_id"])
    auto = att["status"] == ps.AttemptStatus.auto_submitted.value
    when = s["date"]
    items = []
    for pq in s["per_question"]:
        if pq["kind"] not in ("wrong", "partial", "skipped"):
            continue
        # a likely reason the student can accept with one tap (never saved on its own)
        sug = None if pq["reason"] else suggest_reason(pq, scope.status_at(pq["subject"], pq["chapter"], when), auto)
        items.append({
            "question_id": pq["question_id"], "number": pq["number"], "subject": pq["subject"],
            "chapter": pq["chapter"], "kind": pq["kind"], "time_sec": pq["time"],
            "marks": pq["marks"], "marks_lost": ps._r(pq["max"] - pq["marks"], 2), "reason": pq["reason"],
            "suggested": sug,
        })
    return {"attempt_id": attempt_id, "reasons": labels(), "items": items,
            "tagged": sum(1 for i in items if i["reason"]), "total": len(items),
            "suggested": sum(1 for i in items if i["suggested"])}


async def set_reason(db: AsyncSession, attempt_id: str, question_id: str, reason: Optional[str]) -> str:
    """
    Save (or clear, reason=None) the reason on one answer.
    Returns "ok", "not_found", "not_wrong" (a correct answer takes no reason)
    or "bad_reason" (a reason that is no longer offered, e.g. the old "guess").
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
