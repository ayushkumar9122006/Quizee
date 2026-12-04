"""
Requests & feedback: students send a request (a new test, a topic) or feedback (on a test,
the app, a problem); the admin sees them all, sets a status and can reply.

Student:
  POST   /feedback               send one (kind, message, optional quiz_id and 1–5 rating)
  GET    /feedback/mine          own messages with status and the admin's reply
Admin:
  GET    /feedback               all messages, newest first; filter by status / kind; counts per status
  PATCH  /feedback/{id}          set status and / or reply
  DELETE /feedback/{id}          remove
"""
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database.config import get_db
from models.all_models import Feedback, Quiz, User, UserRole
from utils.dependencies import get_current_user, require_admin

router = APIRouter(prefix="/feedback", tags=["Requests & feedback"])

KINDS = {
    "test_request": "Request a test",
    "test_feedback": "Feedback on a test",
    "app_feedback": "Feedback on QuiZee",
    "bug": "Something is not working",
    "other": "Other",
}
STATUSES = ("new", "seen", "planned", "done")
DAILY_LIMIT = 20


class FeedbackIn(BaseModel):
    kind: str = "app_feedback"
    message: str = Field(min_length=3, max_length=3000)
    quiz_id: Optional[str] = None
    rating: Optional[int] = Field(default=None, ge=1, le=5)


class FeedbackUpdate(BaseModel):
    status: Optional[str] = None
    reply: Optional[str] = Field(default=None, max_length=3000)


def _out(f: Feedback, user: Optional[User] = None) -> dict:
    d = {
        "id": f.id, "kind": f.kind, "kind_label": KINDS.get(f.kind, f.kind), "quiz_id": f.quiz_id,
        "quiz_title": f.quiz_title, "rating": f.rating, "message": f.message, "status": f.status,
        "reply": f.admin_reply, "replied_at": f.replied_at, "created_at": f.created_at,
    }
    if user is not None:
        d.update({"user_id": user.id, "user_name": user.name, "user_email": user.email})
    return d


@router.post("")
async def send(data: FeedbackIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if data.kind not in KINDS:
        raise HTTPException(status_code=400, detail="Unknown type.")
    message = data.message.strip()
    if len(message) < 3:
        raise HTTPException(status_code=400, detail="Please write a few words.")
    since = datetime.utcnow() - timedelta(days=1)
    sent_today = (await db.execute(
        select(func.count()).select_from(Feedback).where(Feedback.user_id == user.id, Feedback.created_at >= since)
    )).scalar_one()
    if sent_today >= DAILY_LIMIT:
        raise HTTPException(status_code=429, detail="You have sent a lot today. Please try again tomorrow.")
    quiz_title = None
    if data.quiz_id:
        quiz = (await db.execute(select(Quiz).where(Quiz.id == data.quiz_id))).scalar_one_or_none()
        if not quiz:
            raise HTTPException(status_code=400, detail="Test not found.")
        quiz_title = quiz.title
    f = Feedback(user_id=user.id, kind=data.kind, quiz_id=data.quiz_id if quiz_title else None, quiz_title=quiz_title,
                 rating=data.rating, message=message, status="new")
    db.add(f)
    await db.flush()
    return _out(f)


@router.get("/mine")
async def mine(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    rows = (await db.execute(
        select(Feedback).where(Feedback.user_id == user.id).order_by(Feedback.created_at.desc()).limit(100)
    )).scalars().all()
    return {"kinds": KINDS, "items": [_out(f) for f in rows]}


@router.get("")
async def list_all(status: str = "", kind: str = "", page: int = 1, per_page: int = 50,
                   db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin)):
    page, per_page = max(page, 1), min(max(per_page, 1), 100)
    q = select(Feedback, User).join(User, User.id == Feedback.user_id)
    if status in STATUSES:
        q = q.where(Feedback.status == status)
    if kind in KINDS:
        q = q.where(Feedback.kind == kind)
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar_one()
    rows = (await db.execute(q.order_by(Feedback.created_at.desc()).offset((page - 1) * per_page).limit(per_page))).all()
    counts = dict((await db.execute(select(Feedback.status, func.count()).group_by(Feedback.status))).all())
    return {
        "kinds": KINDS, "statuses": list(STATUSES), "total": total, "page": page, "per_page": per_page,
        "counts": {s: int(counts.get(s, 0)) for s in STATUSES},
        "items": [_out(f, u) for f, u in rows],
    }


@router.patch("/{feedback_id}")
async def update(feedback_id: str, data: FeedbackUpdate, db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin)):
    f = (await db.execute(select(Feedback).where(Feedback.id == feedback_id))).scalar_one_or_none()
    if not f:
        raise HTTPException(status_code=404, detail="Not found")
    if data.status is not None:
        if data.status not in STATUSES:
            raise HTTPException(status_code=400, detail="Unknown status.")
        f.status = data.status
    if data.reply is not None:
        reply = data.reply.strip()
        f.admin_reply = reply or None
        f.replied_at = datetime.utcnow() if reply else None
        if reply and f.status == "new":
            f.status = "seen"
    f.updated_at = datetime.utcnow()
    await db.flush()
    u = (await db.execute(select(User).where(User.id == f.user_id))).scalar_one()
    return _out(f, u)


@router.delete("/{feedback_id}")
async def delete(feedback_id: str, db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin)):
    f = (await db.execute(select(Feedback).where(Feedback.id == feedback_id))).scalar_one_or_none()
    if not f:
        raise HTTPException(status_code=404, detail="Not found")
    await db.delete(f)
    return {"ok": True}
