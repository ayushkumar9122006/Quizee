"""
Email students from the notice board.

Admin:
  GET    /admin/email/summary        students per audience, opted out, sent today / daily limit
  GET    /admin/email/people?q=      search users to pick ("Chosen people")
  POST   /admin/email/preview        the email as one student will see it (HTML)
  POST   /admin/email/send           send now in the background; returns the run with live counts
  GET    /admin/email/history        last 20 runs
  GET    /admin/email/{id}           one run (the page polls it while sending)
Anyone with the link:
  POST   /email/unsubscribe          {token, subscribe?}: stop (or restart) these emails, no login
"""
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from database.config import get_db
from models.all_models import EmailBroadcast, Notice, User
from services import broadcast_service as bs
from services.email_service import _mask_email
from utils.dependencies import require_admin

router = APIRouter(tags=["Email students"])


class SendIn(BaseModel):
    subject: str = Field(default="", max_length=200)
    message: str = Field(default="", max_length=10000)
    audience: str = "all"
    user_ids: list[str] = Field(default_factory=list, max_length=bs.MAX_SELECTED)
    notice_id: Optional[str] = None


class UnsubIn(BaseModel):
    token: str = Field(min_length=10, max_length=600)
    subscribe: bool = False


async def _filled(db: AsyncSession, data: SendIn) -> tuple[str, str]:
    """Subject and message; a notice fills whatever was left empty."""
    subject, message = data.subject.strip(), data.message.strip()
    if data.notice_id:
        n = await db.get(Notice, data.notice_id)
        if n is None:
            raise HTTPException(404, "Notice not found")
        subject = subject or n.title
        message = message or bs.notice_message(n)
    if len(subject) < 3:
        raise HTTPException(400, "Write a subject (at least 3 characters).")
    if len(message) < 3:
        raise HTTPException(400, "Write a message.")
    if data.audience not in bs.AUDIENCES:
        raise HTTPException(400, "Unknown audience")
    if data.audience == "selected" and not data.user_ids:
        raise HTTPException(400, "Choose at least one person.")
    return subject, message


@router.get("/admin/email/summary")
async def summary(db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    return {**await bs.counts(db), "labels": bs.AUDIENCE_LABELS}


@router.get("/admin/email/people")
async def people(q: str = "", db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    stmt = select(User).where(User.is_active.is_(True))
    q = q.strip()
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(User.email.ilike(like), User.name.ilike(like)))
    rows = (await db.execute(stmt.order_by(User.role.desc(), User.name).limit(30))).scalars().all()
    from datetime import datetime
    now = datetime.utcnow()
    return [{"id": u.id, "name": u.name, "email": u.email, "role": u.role if isinstance(u.role, str) else u.role.value,
             "tag": bs._tag_of(u, now), "opted_out": bool(u.email_opt_out)} for u in rows]


@router.post("/admin/email/preview")
async def preview(data: SendIn, request: Request, db: AsyncSession = Depends(get_db),
                  admin: User = Depends(require_admin)):
    subject, message = await _filled(db, data)
    people = await bs.recipients(db, data.audience, data.user_ids)
    sample = next((u for u in people if not u.email_opt_out), None) or admin
    text, html_ = bs.render(sample.name, subject, message, sample.id,
                             base=bs.app_url(request.headers.get("origin")))
    return {"subject": subject, "html": html_, "text": text, "sample_name": sample.name,
            "recipients": len(people), "opted_out": sum(1 for u in people if u.email_opt_out)}


@router.post("/admin/email/send")
async def send(data: SendIn, request: Request, background: BackgroundTasks, db: AsyncSession = Depends(get_db),
               admin: User = Depends(require_admin)):
    subject, message = await _filled(db, data)
    b, ids = await bs.create(db, admin, subject, message, data.audience, data.user_ids, data.notice_id)
    if not b.recipients:
        raise HTTPException(400, "Nobody matches this audience yet.")
    await db.commit()
    if ids:
        background.add_task(bs.run, b.id, ids, origin=request.headers.get("origin"))
    return bs.out(b)


@router.get("/admin/email/history")
async def history(db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    return await bs.history(db)


@router.get("/admin/email/{broadcast_id}")
async def one(broadcast_id: str, db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)):
    b = await db.get(EmailBroadcast, broadcast_id)
    if b is None:
        raise HTTPException(404, "Not found")
    return bs.out(b)


@router.post("/email/unsubscribe")
async def unsubscribe(data: UnsubIn, db: AsyncSession = Depends(get_db)):
    uid = bs.user_of_token(data.token)
    user = await db.get(User, uid) if uid else None
    if user is None:
        raise HTTPException(400, "This link is not valid.")
    user.email_opt_out = not data.subscribe
    return {"ok": True, "email": _mask_email(user.email), "subscribed": data.subscribe}
