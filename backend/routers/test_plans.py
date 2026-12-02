"""
Test planner: the admin uploads test schedules (PDF or image) for all students or one plan.

  GET    /test-plans                 plans this user may see (admin: all), newest first
  GET    /test-plans/{id}/file       the file itself
  POST   /test-plans                 admin: upload (multipart: title, audience, note, file)
  DELETE /test-plans/{id}            admin: remove
"""
import base64

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.config import get_db
from models.all_models import TestPlan, User, UserRole
from services.billing_service import viewer_plans, visible_to
from utils.dependencies import get_current_user, require_admin

router = APIRouter(prefix="/test-plans", tags=["Test planner"])

MAX_BYTES = 10 * 1024 * 1024
ALLOWED = {"application/pdf", "image/png", "image/jpeg", "image/webp"}


def _out(p: TestPlan) -> dict:
    return {"id": p.id, "title": p.title, "note": p.note, "audience": p.audience,
            "file_name": p.file_name, "file_type": p.file_type, "has_file": bool(p.file_data), "created_at": p.created_at}


@router.get("")
async def list_plans(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    rows = (await db.execute(
        select(TestPlan.id, TestPlan.title, TestPlan.note, TestPlan.audience, TestPlan.file_name, TestPlan.file_type,
               (TestPlan.file_data.isnot(None)).label("has_file"), TestPlan.created_at).order_by(TestPlan.created_at.desc())
    )).all()
    plans = None if user.role == UserRole.admin else await viewer_plans(db, user)
    return [dict(r._mapping) for r in rows if visible_to(r.audience, plans)]


@router.get("/{plan_id}/file")
async def plan_file(plan_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    p = (await db.execute(select(TestPlan).where(TestPlan.id == plan_id))).scalar_one_or_none()
    if not p or not p.file_data:
        raise HTTPException(status_code=404, detail="File not found")
    if user.role != UserRole.admin and not visible_to(p.audience, await viewer_plans(db, user)):
        raise HTTPException(status_code=403, detail="This plan is not for your subscription.")
    raw = base64.b64decode(p.file_data.split(",", 1)[1])
    name = (p.file_name or "test-plan").replace('"', "")
    return Response(content=raw, media_type=p.file_type or "application/octet-stream",
                    headers={"Content-Disposition": f'inline; filename="{name}"'})


@router.post("")
async def upload_plan(title: str = Form(...), audience: str = Form("all"), note: str = Form(""),
                      file: UploadFile = File(None),
                      db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin)):
    if audience not in ("all", "main", "advanced"):
        raise HTTPException(status_code=400, detail="audience must be all, main or advanced")
    if not title.strip():
        raise HTTPException(status_code=400, detail="Please give the plan a title.")
    data = ctype = fname = None
    if file is not None and file.filename:
        raw = await file.read()
        if len(raw) > MAX_BYTES:
            raise HTTPException(status_code=400, detail="File must be under 10 MB.")
        ctype = file.content_type or ""
        if ctype not in ALLOWED and file.filename.lower().endswith(".pdf"):
            ctype = "application/pdf"
        if ctype not in ALLOWED:
            raise HTTPException(status_code=400, detail="Upload a PDF or an image (PNG / JPG).")
        data = f"data:{ctype};base64," + base64.b64encode(raw).decode("ascii")
        fname = file.filename[:255]
    if not data and not note.strip():
        raise HTTPException(status_code=400, detail="Add a file or write the plan in the note.")
    p = TestPlan(title=title.strip()[:200], audience=audience, note=note.strip() or None,
                 file_name=fname, file_type=ctype, file_data=data, creator_id=admin.id)
    db.add(p)
    await db.flush()
    return _out(p)


@router.delete("/{plan_id}")
async def delete_plan(plan_id: str, db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin)):
    p = (await db.execute(select(TestPlan).where(TestPlan.id == plan_id))).scalar_one_or_none()
    if not p:
        raise HTTPException(status_code=404, detail="Plan not found")
    await db.delete(p)
    return {"ok": True}
