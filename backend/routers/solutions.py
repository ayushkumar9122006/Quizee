"""
Per-question solutions for an existing test, read from a solution PDF.

POST   /quizzes/{id}/solutions/read  (admin, PDF upload) → one picture per question, matched by number (preview)
PUT    /quizzes/{id}/solutions       (admin) save the pictures the admin kept → questions.explanation_image
DELETE /quizzes/{id}/solutions       (admin) remove every per-question solution of the test

The PDF needs "Q1." style headers (same as the question format). With "Solution" headings only the
part under the heading is kept; otherwise the whole block of each question is its solution.
Matching: same subject + type, k-th with k-th (right even when the test's sections are in another
order than the PDF), by number, or in order; the one whose "Answer:" lines agree most with the
test's answer key wins, and each question shows whether its answer agrees.
"""
import asyncio
import json
import re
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


def _subject_of(q) -> Optional[str]:
    for v in (getattr(q, "subject", None), getattr(q, "section", None)):
        m = re.search(r"phys|chem|math", v or "", re.IGNORECASE)
        if m:
            return {"phys": "Physics", "chem": "Chemistry", "math": "Mathematics"}[m.group(0).lower()]
    return None


def _is_number(a: Optional[str]) -> bool:
    return bool(a) and bool(re.fullmatch(r"[-+]?\d+(?:\.\d+)?(?:\s*(?:to|–|-|or)\s*[-+]?\d+(?:\.\d+)?)?", a.strip()))


def _group_key_sol(s) -> tuple:
    numeric = s.get("kind") == "Numerical" or (not s.get("kind") and _is_number(s.get("answer")))
    return (s.get("subject"), numeric)


def _group_key_q(q) -> tuple:
    return (_subject_of(q), (q.question_type or "") == "numerical")


def match_by_group(solutions: list, questions: list) -> list:
    """Same subject + same type (numerical or not), k-th with k-th: right even when the test's sections
    were put in another order than the PDF (e.g. Mathematics first)."""
    if not solutions or any(not s.get("subject") for s in solutions) or any(not _subject_of(q) for q in questions):
        return []
    want: dict = {}
    for i, q in enumerate(questions):
        want.setdefault(_group_key_q(q), []).append(i)
    taken: dict = {}
    pairs = []
    for s in solutions:
        k = _group_key_sol(s)
        idx = want.get(k, [])
        n = taken.get(k, 0)
        if n < len(idx):
            pairs.append((idx[n], s))
            taken[k] = n + 1
    return pairs


def answer_agrees(q, answer: Optional[str]) -> Optional[bool]:
    """Does the PDF's "Answer: …" agree with the test's key? None when either is missing."""
    from crud.session import evaluate_answer, has_answer_key
    if not answer or not has_answer_key(q):
        return None
    a = answer.strip().replace("−", "-").replace("–", "-")
    t = (q.question_type or "single_correct")
    # option letters at the start: "(B) 176", "B", "(A), (C)", "A and C"; the option text after them
    # ("(A) A, B only") is not read as more letters
    head = re.match(r"^(?:\(\s*[A-Da-d]\s*\)|[A-D](?![A-Za-z0-9]))(?:\s*(?:,|and|&)?\s*(?:\(\s*[A-Da-d]\s*\)|[A-D](?![A-Za-z0-9])))*", a)
    letters = re.findall(r"[A-D]", head.group(0).upper()) if head else re.findall(r"\b([A-D])\b", a.upper())
    if t == "numerical":
        num = re.search(r"-?\d+(?:\.\d+)?", a)
        if not num:
            return False
        r = evaluate_answer(q, None, num.group(0))
    elif t == "multi_correct":
        r = evaluate_answer(q, None, json.dumps(sorted(set(letters)))) if letters else {"kind": "wrong"}
    else:
        if head and a.startswith("("):
            letters = letters[:1]          # "(A) A, B": the option is A, the rest is its text
        if len(set(letters)) != 1:
            return False
        r = evaluate_answer(q, ord(letters[0]) - 65, None)
    return r["kind"] == "correct"


def best_match(solutions: list, questions: list) -> tuple:
    """Try subject+type, number and reading order; keep the one whose answers agree most with the key."""
    cands = [("by subject and type", match_by_group(solutions, questions)),
             ("by question number", match(solutions, len(questions)) if len({s["number"] for s in solutions}) == len(solutions) else []),
             ("in order", [(i, s) for i, s in enumerate(solutions[:len(questions)])])]
    most = max((len(p) for _, p in cands), default=0)
    best = None
    for prio, (name, pairs) in enumerate(cands):
        if not pairs or len(pairs) < most / 2:      # a way that leaves most questions out is not a match
            continue
        checks = [answer_agrees(questions[i], s.get("answer")) for i, s in pairs]
        # fewest answers that disagree with the key wins
        # on a tie: by subject / by number, whichever matches more questions (reading order never wins on
        # count: a PDF that leaves out Q6 would shift every later solution), then the way listed first
        score = (-sum(1 for c in checks if c is False), len(pairs) if name != "in order" else 0, -prio)
        if best is None or score > best[0]:
            best = (score, name, pairs)
    return (best[1], best[2]) if best else ("", [])


async def _other_tests(db: AsyncSession, sols: list, exclude_id: str, limit: int = 3) -> list:
    """Tests whose answer key fits the PDF's "Answer:" lines best (when the PDF does not fit the chosen test)."""
    from sqlalchemy.orm import load_only
    if sum(1 for s in sols if s.get("answer")) < 8:
        return []
    quizzes = (await db.execute(select(Quiz.id, Quiz.title).where(Quiz.id != exclude_id)
                                .order_by(Quiz.created_at.desc()).limit(80))).all()
    if not quizzes:
        return []
    titles = {qid: t for qid, t in quizzes}
    rows = (await db.execute(
        select(Question).options(load_only(
            Question.id, Question.quiz_id, Question.order_index, Question.section, Question.subject, Question.question_type,
            Question.correct_answer, Question.raw_answer, Question.positive_marks, Question.negative_marks, Question.marks))
        .where(Question.quiz_id.in_(list(titles))).order_by(Question.quiz_id, Question.order_index)
    )).scalars().all()
    by_quiz: dict = {}
    for q in rows:
        by_quiz.setdefault(q.quiz_id, []).append(q)
    out = []
    for qid, qs in by_quiz.items():
        _, pairs = best_match(sols, qs)
        checks = [answer_agrees(qs[i], s.get("answer")) for i, s in pairs]
        agree, compared = sum(1 for c in checks if c), sum(1 for c in checks if c is not None)
        if compared >= 8 and agree >= 0.8 * compared:
            out.append({"quiz_id": qid, "title": titles[qid], "agree": agree, "compared": compared,
                        "question_count": len(qs)})
    out.sort(key=lambda x: (-x["agree"] / x["compared"], -x["agree"]))
    return out[:limit]


def _test_answer(q) -> str:
    if q.raw_answer:
        return str(q.raw_answer)
    return chr(65 + q.correct_answer) if q.correct_answer is not None else ""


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
    how, pairs = best_match(sols, questions)
    used = {id(s) for _, s in pairs}
    by_index = {i: s for i, s in pairs}
    items = []
    agree = differ = 0
    for i, q in enumerate(questions):
        s = by_index.get(i)
        check = answer_agrees(q, s.get("answer")) if s else None
        agree += check is True
        differ += check is False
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
            "pdf_question": s.get("question") if s else None,
            "pdf_answer": s.get("answer") if s else None,
            "test_answer": _test_answer(q),
            "answer_check": "match" if check is True else "differs" if check is False else None,
        })
    wrong_test = (agree + differ) >= 8 and agree < 0.6 * (agree + differ)
    return {
        "suggestions": await _other_tests(db, sols, quiz_id) if wrong_test else [],
        "total_questions": len(questions),
        "found": len(sols),
        "matched": len(pairs),
        "with_heading": parsed["with_heading"],
        "numbering": how,
        "answers_agree": agree,
        "answers_differ": differ,
        # most answers disagree with the key: this PDF is almost surely for another test
        "wrong_test": wrong_test,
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
