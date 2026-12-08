"""
Progress Router — long-term performance analytics for JEE full-syllabus tests.

Student:
  GET  /progress/me?last=5|10|20&category=…      own progress for one test category (all or the latest N tests)
  GET  /progress/attempts/{attempt_id}/report    one test: rank, percentile, subject ranks, mistakes by chapter
  GET  /progress/attempts/{attempt_id}/reasons   wrong + skipped questions of one test with the student's "why" tag
  PUT  /progress/attempts/{attempt_id}/reasons   set / clear the tag on one of them (owner only)
Admin:
  GET  /progress/students                        every student with trend + weakest chapter
  GET  /progress/students/{student_id}           one student's full progress
  GET  /progress/batch                           batch-wide weak chapters and per-test averages
  POST /progress/chapters/suggest                AI/keyword chapter suggestions (import review screen)
Any user:
  GET  /progress/syllabus                        JEE subjects → chapters
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.config import get_db, settings
from models.all_models import Attempt, User, UserRole
from schemas.quiz import ChapterSuggestRequest, ChapterSuggestion
from services import error_reasons as er
from services.chapter_tagger import suggest_many
from services.jee_syllabus import syllabus_payload
from services.progress_service import LAST_CHOICES, attempt_report, batch_insights, student_progress, students_page
from utils.dependencies import get_current_user, require_admin

router = APIRouter(prefix="/progress", tags=["Progress Analytics"])


@router.get("/syllabus")
async def syllabus(user: User = Depends(get_current_user)):
    return {"subjects": syllabus_payload(), "ai_enabled": bool(settings.openrouter_api_key)}


def _last(last: Optional[int]) -> Optional[int]:
    if last in (None, 0):
        return None
    if last not in LAST_CHOICES:
        raise HTTPException(status_code=422, detail=f"last must be one of {list(LAST_CHOICES)}")
    return last


@router.get("/me")
async def my_progress(last: Optional[int] = None, category: Optional[str] = None,
                      db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    return await student_progress(db, user.id, _last(last), category)


class ReasonIn(BaseModel):
    question_id: str
    reason: Optional[str] = None   # None clears it


async def _own_attempt(db: AsyncSession, attempt_id: str, user: User, write: bool = False) -> None:
    owner = (await db.execute(select(Attempt.student_id).where(Attempt.id == attempt_id))).scalar_one_or_none()
    if owner is None:
        raise HTTPException(status_code=404, detail="Attempt not found")
    if owner != user.id and (write or user.role != UserRole.admin):
        raise HTTPException(status_code=403, detail="You can only tag your own answers")


@router.get("/attempts/{attempt_id}/reasons")
async def get_reasons(attempt_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await _own_attempt(db, attempt_id, user)
    data = await er.attempt_reasons(db, attempt_id)
    if data is None:
        raise HTTPException(status_code=404, detail="This attempt has not been submitted yet")
    return data


@router.put("/attempts/{attempt_id}/reasons")
async def put_reason(attempt_id: str, payload: ReasonIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await _own_attempt(db, attempt_id, user, write=True)
    if payload.reason is not None and payload.reason not in er.REASONS:
        raise HTTPException(status_code=422, detail="Unknown reason")
    res = await er.set_reason(db, attempt_id, payload.question_id, payload.reason)
    if res == "not_found":
        raise HTTPException(status_code=404, detail="Answer not found")
    if res == "not_wrong":
        raise HTTPException(status_code=400, detail="A correct answer needs no reason")
    if res == "bad_reason":
        raise HTTPException(status_code=422, detail="That reason can no longer be chosen. Please pick one of the reasons shown.")
    await db.commit()
    return {"question_id": payload.question_id, "reason": payload.reason}


@router.get("/attempts/{attempt_id}/report")
async def report(attempt_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    owner = (await db.execute(select(Attempt.student_id).where(Attempt.id == attempt_id))).scalar_one_or_none()
    if owner is None:
        raise HTTPException(status_code=404, detail="Attempt not found")
    if user.role != UserRole.admin and owner != user.id:
        raise HTTPException(status_code=403, detail="You can only view your own test report")
    data = await attempt_report(db, attempt_id)
    if not data:
        raise HTTPException(status_code=404, detail="This attempt has not been submitted yet")
    return data


@router.get("/students")
async def students(
    page: int = 1, per_page: int = 50, q: str = "", trend: str = "",
    db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin),
):
    """Paged student list (50 per page) with search by name / email and a trend filter."""
    return await students_page(db, page, per_page, q, trend)


@router.get("/students/{student_id}")
async def student_detail(student_id: str, last: Optional[int] = None, category: Optional[str] = None,
                         db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin)):
    u = (await db.execute(select(User.id).where(User.id == student_id))).scalar_one_or_none()
    if not u:
        raise HTTPException(status_code=404, detail="Student not found")
    return await student_progress(db, student_id, _last(last), category)


@router.get("/batch")
async def batch(
    page: int = 1, per_page: int = 50, q: str = "", trend: str = "",
    db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin),
):
    return await batch_insights(db, page, per_page, q, trend)


@router.post("/chapters/suggest", response_model=list[ChapterSuggestion])
async def suggest(payload: ChapterSuggestRequest, admin: User = Depends(require_admin)):
    results = await suggest_many([i.model_dump() for i in payload.items], use_ai=payload.use_ai)
    return [ChapterSuggestion(**r) for r in results]
