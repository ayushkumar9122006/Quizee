"""
My Syllabus — each student marks how far they have studied every chapter (services/syllabus_service.py).

Student:
  GET /syllabus/me     chapters per subject with status, coverage, suggestions from past tests
  PUT /syllabus/me     {items: [{subject, chapter, status}]}  status: done | half | not_started | unset
Admin:
  GET /syllabus/students/{student_id}   a student's map (read only)
"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.config import get_db
from models.all_models import User, UserRole
from services import syllabus_service as sy
from utils.dependencies import get_current_user, require_admin

router = APIRouter(prefix="/syllabus", tags=["My Syllabus"])


class StatusIn(BaseModel):
    subject: str = Field(max_length=40)
    chapter: str = Field(max_length=120)
    status: Literal["done", "half", "not_started", "unset"]


class StatusesIn(BaseModel):
    items: list[StatusIn] = Field(min_length=1, max_length=200)
    source: Literal["student", "suggestion", "after_test"] = "student"


@router.get("/me")
async def my_syllabus(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    return await sy.get_map(db, user.id)


@router.put("/me")
async def set_my_syllabus(data: StatusesIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role == UserRole.admin:
        raise HTTPException(status_code=403, detail="The syllabus map is for students")
    items = []
    for it in data.items:
        name = sy.valid_chapter(it.subject, it.chapter)
        if not name:
            raise HTTPException(status_code=422, detail=f"Unknown chapter: {it.subject} · {it.chapter}")
        items.append({"subject": it.subject, "chapter": name, "status": it.status})
    changed = await sy.set_statuses(db, user.id, items, data.source)
    await db.commit()
    return {"changed": changed, **(await sy.get_map(db, user.id))}


@router.get("/students/{student_id}")
async def student_syllabus(student_id: str, db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin)):
    if not (await db.execute(select(User.id).where(User.id == student_id))).scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Student not found")
    return await sy.get_map(db, student_id)
