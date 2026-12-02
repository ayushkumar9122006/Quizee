"""
Admin: all users, delete a user.

  GET    /admin/users?page=&q=&role=      users (50 per page), search by name / email
  DELETE /admin/users/{user_id}           delete a student (or an admin with no tests / notices)

Deleting a student removes their attempts, answers, progress, notebook, practice and payments
(database cascades), then re-ranks the tests they had written.
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from database.config import get_db
from models.all_models import Attempt, Notice, Payment, Quiz, QuizSession, QuizStats, User, UserRole
from utils.dependencies import require_admin

router = APIRouter(prefix="/admin/users", tags=["Admin users"])


@router.get("")
async def list_users(page: int = 1, per_page: int = 50, q: str = "", role: str = "",
                     db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin)):
    base = select(User)
    if q.strip():
        like = f"%{q.strip().lower()}%"
        base = base.where(or_(func.lower(User.name).like(like), func.lower(User.email).like(like)))
    if role in ("student", "admin"):
        base = base.where(User.role == role)
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar()
    per_page = max(1, min(per_page, 200))
    pages = max(1, -(-total // per_page))
    page = max(1, min(page, pages))
    users = (await db.execute(base.order_by(User.created_at.desc()).offset((page - 1) * per_page).limit(per_page))).scalars().all()
    ids = [u.id for u in users] or ["-"]
    tests = dict((await db.execute(
        select(Attempt.student_id, func.count()).where(Attempt.student_id.in_(ids)).group_by(Attempt.student_id))).all())
    created = dict((await db.execute(
        select(Quiz.creator_id, func.count()).where(Quiz.creator_id.in_(ids)).group_by(Quiz.creator_id))).all())
    counts = dict((await db.execute(select(User.role, func.count()).group_by(User.role))).all())
    return {
        "users": [{
            "id": u.id, "name": u.name, "email": u.email, "role": u.role, "joined": u.created_at,
            "is_me": u.id == admin.id, "tests_written": tests.get(u.id, 0), "tests_created": created.get(u.id, 0),
            "access_until": u.access_until, "advanced_until": u.advanced_until,
        } for u in users],
        "page": page, "pages": pages, "total": total,
        "counts": {"student": counts.get("student", 0), "admin": counts.get("admin", 0)},
    }


@router.delete("/{user_id}")
async def delete_user(user_id: str, db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin)):
    u = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    if u.id == admin.id:
        raise HTTPException(status_code=400, detail="You can't delete your own account.")
    if u.role == UserRole.admin:
        owns = (await db.execute(select(func.count()).select_from(Quiz).where(Quiz.creator_id == u.id))).scalar() \
            + (await db.execute(select(func.count()).select_from(Notice).where(Notice.creator_id == u.id))).scalar()
        if owns:
            raise HTTPException(status_code=400, detail="This admin created tests or notices. Deleting them would delete those too, so it is blocked.")
    # tests this student wrote: re-rank them and refresh their batch numbers afterwards
    rows = (await db.execute(
        select(Attempt.session_id, QuizSession.quiz_id).join(QuizSession, Attempt.session_id == QuizSession.id)
        .where(Attempt.student_id == u.id)
    )).all()
    sessions = {r[0] for r in rows}
    quizzes = {r[1] for r in rows}
    await db.delete(u)
    await db.flush()
    from crud.session import _recompute_ranks
    for sid in sessions:
        await _recompute_ranks(db, sid)
    if quizzes:
        from sqlalchemy import delete
        await db.execute(delete(QuizStats).where(QuizStats.quiz_id.in_(quizzes)))
    from services.stats_store import _BATCH_CACHE
    _BATCH_CACHE.clear()
    return {"ok": True, "deleted": {"name": u.name, "email": u.email, "tests_written": len(rows)}}
