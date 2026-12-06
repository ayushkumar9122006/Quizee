"""
Per-question solutions for an existing test, read from a solution PDF.

POST   /quizzes/{id}/solutions/read  (admin, PDF upload) → one picture per question, matched by number (preview)
PUT    /quizzes/{id}/solutions       (admin) save the pictures the admin kept → questions.explanation_image
DELETE /quizzes/{id}/solutions       (admin) remove every per-question solution of the test

The PDF needs "Q1." style headers (same as the question format). With "Solution" headings only the
part under the heading is kept; otherwise the whole block of each question is its solution.
Numbers that restart for each subject are matched in order instead.
"""
import asyncio
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.config import get_db
from models.all_models import Question, Quiz, User
from utils.dependencies import require_admin

router = APIRouter(prefix="/quizzes", tags=["Solutions"])

MAX_UPLOAD = 40 * 1024 * 1024
MAX_IMAGE = 3 * 1024 * 1024      # one solution picture (data URL)


def _read(content: bytes) -> dict:
    import pymupdf
    from services.pdf_layout_parser import parse_solutions
    doc = pymupdf.open(stream=content, filetype="pdf")
    try:
        return parse_solutions(doc)
    finally:
        doc.close()
        try:
            pymupdf.TOOLS.store_shrink(100)
        except Exception:
            pass


async def _questions(db: AsyncSession, quiz_id: str) -> List[Question]:
    res = await db.execute(select(Question).where(Question.quiz_id == quiz_id).order_by(Question.order_index))
    return list(res.scalars().all())


def match(solutions: list, n_questions: int) -> list:
    """[(question index, solution)] — by number when numbers are unique, else in reading order."""
    nums = [s["number"] for s in solutions]
    pairs = []
    if len(set(nums)) == len(nums):
        for s in solutions:
            if 1 <= s["number"] <= n_questions:
                pairs.append((s["number"] - 1, s))
    else:   # "Q1." again for every subject
        for i, s in enumerate(solutions[:n_questions]):
            pairs.append((i, s))
    return pairs


def _preview(q: Question) -> str:
    t = (q.text or "").strip()
    return (t[:90] + "…") if len(t) > 90 else t


@router.post("/{quiz_id}/solutions/read")
async def read_solutions(
    quiz_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    if not await db.get(Quiz, quiz_id):
        raise HTTPException(status_code=404, detail="Test not found")
    if not (file.filename and file.filename.lower().endswith(".pdf")):
        raise HTTPException(status_code=400, detail="Please choose a PDF file.")
    content = await file.read()
    if len(content) > MAX_UPLOAD:
        raise HTTPException(status_code=400, detail=f"This PDF is {len(content) / 1048576:.0f} MB. The largest is {MAX_UPLOAD // 1048576} MB: please split it.")
    try:
        parsed = await asyncio.to_thread(_read, content)   # worker thread: /health keeps answering
    except Exception as e:
        print(f"[solutions] could not read PDF: {e}")
        raise HTTPException(status_code=400, detail="Could not read this PDF. Please check the file and try again.")
    del content
    sols = [s for s in parsed["solutions"] if s["image"]]
    if not sols:
        raise HTTPException(status_code=400, detail=(
            "No solutions found. Each solution must start with a question number like \"Q1.\" and the PDF must "
            "have real text (a scanned PDF cannot be read)."))

    questions = await _questions(db, quiz_id)
    pairs = match(sols, len(questions))
    used = {id(s) for _, s in pairs}
    by_index = {i: s for i, s in pairs}
    items = []
    for i, q in enumerate(questions):
        s = by_index.get(i)
        items.append({
            "question_id": q.id,
            "number": i + 1,
            "section": q.section,
            "question_text": _preview(q),
            "question_image": q.question_image if (q.question_image or "").startswith("https://") else None,
            "has_solution": bool(q.explanation_image),
            "image": s["image"] if s else None,
            "pdf_number": s["number"] if s else None,
            "pdf_page": s["page"] if s else None,
        })
    return {
        "total_questions": len(questions),
        "found": len(sols),
        "matched": len(pairs),
        "with_heading": parsed["with_heading"],
        "numbering": "by number" if len({s['number'] for s in sols}) == len(sols) else "in order",
        "missing": [it["number"] for it in items if not it["image"]],
        "extra": [s["number"] for s in sols if id(s) not in used],
        "items": items,
    }


class SolutionItem(BaseModel):
    question_id: str
    image: Optional[str] = None      # data:image/… or https URL; None removes the solution


class SaveSolutions(BaseModel):
    items: List[SolutionItem] = Field(default_factory=list, max_length=500)


@router.put("/{quiz_id}/solutions")
async def save_solutions(
    quiz_id: str,
    body: SaveSolutions,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    if not await db.get(Quiz, quiz_id):
        raise HTTPException(status_code=404, detail="Test not found")
    questions = {q.id: q for q in await _questions(db, quiz_id)}
    old_urls, saved, removed = [], 0, 0
    for it in body.items:
        q = questions.get(it.question_id)
        if not q:
            continue
        img = it.image
        if img is not None:
            if not (img.startswith("data:image/") or img.startswith("https://")):
                raise HTTPException(status_code=400, detail="Solution must be a picture.")
            if len(img) > MAX_IMAGE * 4 // 3:
                raise HTTPException(status_code=400, detail="One solution picture is too large.")
        if q.explanation_image == img:
            continue
        if q.explanation_image and "res.cloudinary.com/" in q.explanation_image:
            old_urls.append(q.explanation_image)
        q.explanation_image = img
        saved += 1 if img else 0
        removed += 0 if img else 1
    await db.commit()
    from services.media_service import delete_images, is_enabled, move_quiz_images_to_cloudinary
    if is_enabled():
        background.add_task(move_quiz_images_to_cloudinary, quiz_id)
        if old_urls:
            background.add_task(delete_images, old_urls)
    total = sum(1 for q in questions.values() if q.explanation_image)
    return {"saved": saved, "removed": removed, "with_solution": total, "total_questions": len(questions)}


@router.delete("/{quiz_id}/solutions")
async def delete_solutions(
    quiz_id: str,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    if not await db.get(Quiz, quiz_id):
        raise HTTPException(status_code=404, detail="Test not found")
    urls, n = [], 0
    for q in await _questions(db, quiz_id):
        if q.explanation_image:
            if "res.cloudinary.com/" in q.explanation_image:
                urls.append(q.explanation_image)
            q.explanation_image = None
            n += 1
    await db.commit()
    if urls:
        from services.media_service import delete_images
        background.add_task(delete_images, urls)
    return {"removed": n}
