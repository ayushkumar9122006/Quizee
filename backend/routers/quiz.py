from pydantic import BaseModel
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status, UploadFile, File, Form
from fastapi.encoders import jsonable_encoder
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from database.config import get_db
from schemas.quiz import (
    QuizCreate, QuizUpdate, QuizOut, QuizStudentOut, QuizSummaryOut,
    QuizAvailabilityUpdate,
    BulkImportAnalyzeResponse, BulkImportConfirmRequest,
    QuestionChapterBulkUpdate, AnswerKeyBulkUpdate,
)
from schemas.session import StartQuizResponse
from crud.quiz import (
    create_quiz, get_quiz, update_quiz, delete_quiz, publish_quiz,
    add_questions_to_quiz, list_quiz_summaries
)
from services.pdf_importer_service import analyze_pdf
from utils.dependencies import require_admin, get_current_user
from models.all_models import User, UserRole, QuizStatus, SessionStatus, AttemptStatus, QuizSession, Attempt, Quiz
from typing import List
from datetime import datetime, timezone, timedelta
import zoneinfo
import asyncio
import base64

IST = zoneinfo.ZoneInfo("Asia/Kolkata")

router = APIRouter(prefix="/quizzes", tags=["Quizzes"])


@router.post("/", response_model=QuizOut, status_code=status.HTTP_201_CREATED)
async def create(
    data: QuizCreate,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    from services.media_service import is_enabled, move_quiz_images_to_cloudinary
    quiz = await create_quiz(db, data, admin.id)
    out = await get_quiz(db, quiz.id)
    if is_enabled():
        # save now, move images to Cloudinary after the response (an imported paper has ~200)
        await db.commit()
        background.add_task(move_quiz_images_to_cloudinary, quiz.id)
    return out


@router.get("/my", response_model=List[QuizSummaryOut])
async def my_quizzes(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Admin's quizzes as lightweight cards (no questions / images / PDFs)."""
    return await list_quiz_summaries(db, creator_id=admin.id)


@router.get("/published", response_model=List[QuizSummaryOut])
async def published_quizzes(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Published quizzes as lightweight cards. Full questions come from GET /quizzes/{id} once a test starts."""
    cards = await list_quiz_summaries(db, published_only=True)
    if user.role == UserRole.student:   # tests limited to one plan are hidden from the other plan
        from services.billing_service import access_for, viewer_plans, visible_to
        plans = await viewer_plans(db, user)
        cards = [c for c in cards if visible_to(c.get("audience"), plans)]
        access = await access_for(db, user)   # locked = can't start it now (trial: free tests only)
        for c in cards:
            c["locked"] = not access.can_start(c.get("category"), bool(c.get("is_free")))
    open_ids = set((await db.execute(
        select(QuizSession.quiz_id).join(Attempt, Attempt.session_id == QuizSession.id)
        .where(Attempt.student_id == user.id, Attempt.status == AttemptStatus.in_progress.value)
    )).scalars().all())
    for c in cards:
        c["in_progress"] = c["id"] in open_ids
    return cards


class PaperLinkIn(BaseModel):
    partner_id: Optional[str] = None   # None = unlink


@router.put("/{quiz_id}/paper-link")
async def link_papers(quiz_id: str, data: PaperLinkIn, db: AsyncSession = Depends(get_db), admin: User = Depends(require_admin)):
    """JEE Advanced: link this test (Paper 1) with another (Paper 2) for a combined score and rank; partner None unlinks."""
    import uuid
    quiz = (await db.execute(select(Quiz).where(Quiz.id == quiz_id))).scalar_one_or_none()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")
    # leave any old group first
    if quiz.paper_group:
        for q in (await db.execute(select(Quiz).where(Quiz.paper_group == quiz.paper_group))).scalars().all():
            q.paper_group, q.paper_no = None, None
    if data.partner_id:
        partner = (await db.execute(select(Quiz).where(Quiz.id == data.partner_id))).scalar_one_or_none()
        if not partner or partner.id == quiz.id:
            raise HTTPException(status_code=400, detail="Choose another test as Paper 2.")
        if partner.paper_group:
            for q in (await db.execute(select(Quiz).where(Quiz.paper_group == partner.paper_group))).scalars().all():
                q.paper_group, q.paper_no = None, None
        group = str(uuid.uuid4())
        quiz.paper_group, quiz.paper_no = group, 1
        partner.paper_group, partner.paper_no = group, 2
    await db.flush()
    return {"ok": True, "paper_group": quiz.paper_group}


@router.get("/{quiz_id}/combined-result")
async def combined_result(quiz_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """
    Paper 1 + Paper 2 together, like the real JEE Advanced: the student's total, and rank / percentile
    among students who wrote both papers (ties: less total time first).
    """
    quiz = (await db.execute(select(Quiz).where(Quiz.id == quiz_id))).scalar_one_or_none()
    if not quiz or not quiz.paper_group:
        return {"linked": False}
    papers = (await db.execute(
        select(Quiz.id, Quiz.title, Quiz.paper_no, Quiz.total_marks).where(Quiz.paper_group == quiz.paper_group).order_by(Quiz.paper_no)
    )).all()
    ids = [p.id for p in papers]
    rows = (await db.execute(
        select(Attempt.student_id, QuizSession.quiz_id, Attempt.score, Attempt.total_marks, Attempt.time_taken_sec)
        .join(QuizSession, Attempt.session_id == QuizSession.id)
        .where(QuizSession.quiz_id.in_(ids), Attempt.status.in_([AttemptStatus.submitted.value, AttemptStatus.auto_submitted.value]))
    )).all()
    per: dict = {}
    for r in rows:
        per.setdefault(r.student_id, {})[r.quiz_id] = r
    both = {sid: v for sid, v in per.items() if len(v) == len(ids)}
    mine = per.get(user.id, {})
    out = {
        "linked": True,
        "papers": [{"quiz_id": p.id, "title": p.title, "paper_no": p.paper_no,
                    "score": mine[p.id].score if p.id in mine else None,
                    "total_marks": (mine[p.id].total_marks if p.id in mine else p.total_marks)} for p in papers],
        "complete": user.id in both,
        "participants": len(both),
    }
    if user.id in both:
        totals = sorted(((sum(a.score for a in v.values()), sum(a.time_taken_sec or 0 for a in v.values()), sid) for sid, v in both.items()),
                        key=lambda x: (-x[0], x[1]))
        my_score = sum(a.score for a in both[user.id].values())
        rank = next(i for i, t in enumerate(totals, 1) if t[2] == user.id)
        out.update({
            "score": round(my_score, 2),
            "total_marks": round(sum(a.total_marks for a in both[user.id].values()), 2),
            "rank": rank,
            "percentile": round(100.0 * sum(1 for t in totals if t[0] <= my_score) / len(totals), 2),
            "topper_score": round(totals[0][0], 2),
        })
    return out


@router.get("/{quiz_id}")
async def get_one(
    quiz_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")
    if user.role == UserRole.student:
        from services.billing_service import viewer_plans, visible_to
        if not visible_to(quiz.audience, await viewer_plans(db, user)):
            raise HTTPException(status_code=403, detail="This test is not part of your plan.")
        return QuizStudentOut.model_validate(quiz)
    return QuizOut.model_validate(quiz)


@router.patch("/{quiz_id}", response_model=QuizOut)
async def update(
    quiz_id: str,
    data: QuizUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    quiz = await update_quiz(db, quiz_id, data)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")
    from services.stats_store import invalidate_quiz
    await invalidate_quiz(db, quiz_id)
    return quiz


@router.post("/{quiz_id}/publish", response_model=QuizOut)
async def publish(
    quiz_id: str,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    quiz = await publish_quiz(db, quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")
    return quiz


@router.patch("/{quiz_id}/availability", response_model=QuizOut)
async def update_availability(
    quiz_id: str,
    data: QuizAvailabilityUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")
    quiz.availability_start = data.availability_start
    quiz.availability_end = data.availability_end
    await db.flush()
    return await get_quiz(db, quiz_id)


@router.post("/{quiz_id}/start-attempt", response_model=StartQuizResponse)
async def start_quiz_attempt(
    quiz_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    Starts or resumes an attempt for a published quiz based on admin-defined availability.
    Enforces server-side time validation and deadline clamping.
    """
    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")

    if quiz.status != QuizStatus.published and user.role != UserRole.admin:
        raise HTTPException(status_code=400, detail="This quiz is not published yet.")

    now = datetime.now(timezone.utc)

    # Server-side availability validation
    if quiz.availability_start:
        start_tz = quiz.availability_start
        if start_tz.tzinfo is None:
            start_tz = start_tz.replace(tzinfo=timezone.utc)
        if now < start_tz:
            start_ist = start_tz.astimezone(IST)
            raise HTTPException(
                status_code=400,
                detail=f"This quiz is scheduled to start on {start_ist.strftime('%d %B %Y, %I:%M %p IST')}. Not available yet.",
            )

    if quiz.availability_end:
        end_tz = quiz.availability_end
        if end_tz.tzinfo is None:
            end_tz = end_tz.replace(tzinfo=timezone.utc)
        if now > end_tz:
            end_ist = end_tz.astimezone(IST)
            raise HTTPException(
                status_code=400,
                detail=f"This quiz ended on {end_ist.strftime('%d %B %Y, %I:%M %p IST')}. The test window is closed.",
            )

    # Verify if student already submitted
    has_submitted = await db.execute(
        select(Attempt.id)
        .join(QuizSession, Attempt.session_id == QuizSession.id)
        .where(
            QuizSession.quiz_id == quiz_id,
            Attempt.student_id == user.id,
            Attempt.status.in_([AttemptStatus.submitted, AttemptStatus.auto_submitted]),
        )
    )
    if has_submitted.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="You have already completed this test.")

    # Find or create the active session for this quiz. Students who press Start at the same moment
    # take turns here (lock per quiz, released at commit), so only one session is ever created;
    # before this, simultaneous first starts could create two and every later start failed (500).
    if db.bind.dialect.name == "postgresql":
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"quiz_session:{quiz_id}"})

    # The student's unfinished attempt, in whichever active session holds it
    attempt = (await db.execute(
        select(Attempt)
        .join(QuizSession, Attempt.session_id == QuizSession.id)
        .where(
            QuizSession.quiz_id == quiz_id,
            QuizSession.status == SessionStatus.active,
            Attempt.student_id == user.id,
            Attempt.status == AttemptStatus.in_progress,
        )
        .order_by(Attempt.started_at.asc())
        .limit(1)
    )).scalar_one_or_none()

    if attempt:
        session = await db.get(QuizSession, attempt.session_id)
    else:
        # Oldest active session (a database that already has two keeps working: everyone joins the first)
        session = (await db.execute(
            select(QuizSession)
            .where(QuizSession.quiz_id == quiz_id, QuizSession.status == SessionStatus.active)
            .order_by(QuizSession.created_at.asc(), QuizSession.id.asc())
            .limit(1)
        )).scalar_one_or_none()
    if not session:
        session = QuizSession(
            quiz_id=quiz_id,
            status=SessionStatus.active,
            started_at=datetime.utcnow(),
            max_students=1000,
        )
        db.add(session)
        await db.flush()
    resumed = False
    if not attempt and user.role != UserRole.admin:
        # Trial / pass check only for NEW tests: a test already started is never blocked
        from services.billing_service import access_for, plan_for_category, plans, viewer_plans, visible_to
        if not visible_to(quiz.audience, await viewer_plans(db, user)):
            raise HTTPException(status_code=403, detail="This test is not part of your plan.")
        access = await access_for(db, user)
        why = access.lock_reason(quiz.category, bool(quiz.is_free))
        if why:
            need = plans()[plan_for_category(quiz.category)]
            if why == "trial":
                msg = "On the free trial you can write only the free tests. Subscribe to unlock this test and all others."
            elif why == "trial_over":
                from database.config import settings as _settings
                msg = f"Your {_settings.trial_days}-day free trial has ended. Subscribe to continue writing tests."
            elif why == "advanced":
                msg = f"JEE Advanced tests need the JEE Main + Advanced plan (₹{need['price_paise'] // 100} for {need['days']} days)."
            else:
                msg = "Your pass has ended. Subscribe to continue writing tests."
            raise HTTPException(status_code=402, detail=msg)
    if attempt:
        resumed = True
    else:
        attempt = Attempt(
            session_id=session.id,
            student_id=user.id,
            status=AttemptStatus.in_progress,
            started_at=datetime.utcnow(),
        )
        db.add(attempt)
        await db.flush()

    # Calculate test duration and deadline clamping
    # T_effective = min(T_quiz, T_window remaining)
    base_duration_sec = int(round(quiz.effective_total_duration_minutes * 60))

    started_at_utc = attempt.started_at.replace(tzinfo=timezone.utc) if attempt.started_at.tzinfo is None else attempt.started_at
    deadline_duration = started_at_utc + timedelta(seconds=base_duration_sec)

    effective_deadline = deadline_duration
    if quiz.availability_end:
        end_tz = quiz.availability_end.replace(tzinfo=timezone.utc) if quiz.availability_end.tzinfo is None else quiz.availability_end
        effective_deadline = min(deadline_duration, end_tz)

    # Remaining time from now until effective deadline
    remaining_sec = int((effective_deadline - now).total_seconds())

    if remaining_sec <= 0:
        # Time is up - auto-finalize attempt if in progress
        from crud.session import submit_attempt
        from schemas.session import AttemptSubmit
        await submit_attempt(db, attempt.id, AttemptSubmit(answers=[]), quiz.questions, auto=True)
        end_ist = effective_deadline.astimezone(IST)
        raise HTTPException(
            status_code=400,
            detail=f"The test window has closed on {end_ist.strftime('%d %B %Y, %I:%M %p IST')}. Test has been submitted.",
        )

    from models.all_models import Answer
    saved_rows = (await db.execute(select(Answer).where(Answer.attempt_id == attempt.id))).scalars().all()
    return StartQuizResponse(
        saved_answers=[
            {
                "question_id": a.question_id, "selected_option": a.selected_option,
                "response_text": a.response_text, "marked_for_review": a.marked_for_review,
                "time_taken_sec": a.time_taken_sec or 0,
            }
            for a in saved_rows
        ],
        session_id=session.id,
        attempt_id=attempt.id,
        quiz_id=quiz.id,
        duration_sec=remaining_sec,
        started_at=attempt.started_at,
        resumed=resumed,
        effective_deadline=effective_deadline,
        tab_switches=attempt.tab_switches or 0,
    )


@router.get("/{quiz_id}/delete-info")
async def delete_info(
    quiz_id: str,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """What deleting this test will erase (shown in the admin's confirmation box)."""
    from sqlalchemy import func
    from services.media_service import quiz_image_urls
    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")
    row = (await db.execute(
        select(func.count(Attempt.id), func.count(func.distinct(Attempt.student_id)))
        .join(QuizSession, Attempt.session_id == QuizSession.id)
        .where(QuizSession.quiz_id == quiz_id)
    )).one()
    return {
        "title": quiz.title,
        "questions": len(quiz.questions or []),
        "attempts": row[0],
        "students": row[1],
        "images": len(quiz_image_urls(quiz)),
    }


@router.delete("/{quiz_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(
    quiz_id: str,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    from services.media_service import quiz_image_urls, delete_images
    from models.all_models import Question, Option
    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")
    urls = quiz_image_urls(quiz)
    if urls:
        # keep any image another test still uses (e.g. a copied question)
        url_list = list(urls)
        cols = (Question.question_image, Question.diagram, Question.explanation_image)
        for col in cols:
            used = (await db.execute(select(col).where(Question.quiz_id != quiz_id, col.in_(url_list)))).scalars().all()
            urls.difference_update(used)
        used = (await db.execute(
            select(Option.image).join(Question, Option.question_id == Question.id)
            .where(Question.quiz_id != quiz_id, Option.image.in_(url_list))
        )).scalars().all()
        urls.difference_update(used)
    deleted = await delete_quiz(db, quiz_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Quiz not found")
    from services.stats_store import _BATCH_CACHE
    _BATCH_CACHE.clear()
    if urls:
        await db.commit()   # images go only after the test is really gone
        background.add_task(delete_images, list(urls))


@router.get("/{quiz_id}/analytics")
async def quiz_analytics(
    quiz_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Aggregate analytics for a quiz across all sessions (admin gets all, student gets isolated data)."""
    from services.analytics_service import get_quiz_analytics
    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")
    student_id = user.id if user.role == UserRole.student else None
    data = await get_quiz_analytics(db, quiz_id, student_id=student_id)
    if student_id and not data.get("total_submitted"):
        # a student sees analytics only for a test they have submitted
        raise HTTPException(status_code=403, detail="Analytics opens after you submit this test.")
    data["quiz_title"] = quiz.title
    data["quiz_id"]    = quiz_id
    return data


MAX_SOLUTION_UPLOAD = 40 * 1024 * 1024   # accepted upload; bigger ones are refused
MAX_SOLUTION_STORED = 15 * 1024 * 1024   # kept in the database; bigger uploads are compressed first


@router.post("/{quiz_id}/solution-pdf")
async def upload_solution_pdf(
    quiz_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    if not (file.filename and file.filename.lower().endswith(".pdf")):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")

    content = await file.read()
    mb = 1024 * 1024
    if len(content) > MAX_SOLUTION_UPLOAD:
        raise HTTPException(status_code=400, detail=f"This PDF is {len(content) / mb:.0f} MB. The largest PDF you can upload is {MAX_SOLUTION_UPLOAD // mb} MB: please split it into parts.")
    if len(content) > MAX_SOLUTION_STORED:
        # big scans / photos: shrink the pictures in a worker thread (keeps /health answering)
        from services.pdf_compress import shrink_to_fit
        try:
            content = await asyncio.to_thread(shrink_to_fit, content, MAX_SOLUTION_STORED)
        except Exception as e:
            print(f"[solution-pdf] compress failed: {e}")
            raise HTTPException(status_code=400, detail="Could not read this PDF. Please check the file and try again.")
        if len(content) > MAX_SOLUTION_STORED:
            raise HTTPException(status_code=400, detail=f"This PDF is still {len(content) / mb:.0f} MB after compressing (limit {MAX_SOLUTION_STORED // mb} MB). Please split it into two parts or reduce the pictures.")

    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")

    b64 = base64.b64encode(content).decode("utf-8")
    data_url = f"data:application/pdf;base64,{b64}"
    quiz.solution_pdf = data_url
    quiz.solution_pdf_name = file.filename
    await db.flush()
    return {"status": "ok", "filename": file.filename}


@router.get("/{quiz_id}/solution-pdf")
async def get_solution_pdf(
    quiz_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    quiz = await get_quiz(db, quiz_id)
    if not quiz or not quiz.solution_pdf:
        raise HTTPException(status_code=404, detail="Solution PDF not found for this quiz")

    # If student, verify student completed an attempt for a session of this quiz
    if user.role == UserRole.student:
        from sqlalchemy import select
        from models.all_models import Attempt, QuizSession, AttemptStatus
        has_attempt = await db.execute(
            select(Attempt.id)
            .join(QuizSession, Attempt.session_id == QuizSession.id)
            .where(
                QuizSession.quiz_id == quiz_id,
                Attempt.student_id == user.id,
                Attempt.status.in_([AttemptStatus.submitted, AttemptStatus.auto_submitted])
            )
        )
        if not has_attempt.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="You must complete this quiz before viewing the solution PDF")

    data_url = quiz.solution_pdf
    filename = quiz.solution_pdf_name or f"{quiz.title}_Solution.pdf"
    if data_url.startswith("data:"):
        _, b64_data = data_url.split(",", 1)
        pdf_bytes = base64.b64decode(b64_data)
    else:
        with open(data_url, "rb") as f:
            pdf_bytes = f.read()

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"'
        }
    )


@router.delete("/{quiz_id}/solution-pdf")
async def delete_solution_pdf(
    quiz_id: str,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")
    quiz.solution_pdf = None
    quiz.solution_pdf_name = None
    await db.flush()
    return {"status": "ok"}


# ── Bulk Import Endpoints ──────────────────────────────────────────────────────

NO_QUESTIONS_MESSAGE = (
    "No questions were found in this PDF. Questions should be numbered like \"Q1.\" or \"1.\". "
    "If this is a scanned copy, please upload the original digital PDF."
)


async def _read_import_pdf(file: UploadFile) -> bytes:
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File must be a PDF document.")
    file_bytes = await file.read()   # limit to 50 MB
    if len(file_bytes) > 50 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="PDF size exceeds 50MB limit.")
    return file_bytes


def _analyze_blocking(file_bytes: bytes, filename: str, pos: float, neg: float, section: str, subject: str):
    """The parser is pure CPU work: always called in a worker thread so the server keeps answering
    (Render restarts the service when /health stops replying)."""
    import gc
    try:
        return asyncio.run(analyze_pdf(
            file_bytes=file_bytes, filename=filename, default_pos_marks=pos, default_neg_marks=neg,
            default_section=section, default_subject=subject or None,
        ))
    finally:
        gc.collect()


@router.post("/import/analyze-pdf", response_model=BulkImportAnalyzeResponse)
async def import_analyze_pdf(
    file: UploadFile = File(...),
    default_pos_marks: float = Form(4.0),
    default_neg_marks: float = Form(1.0),
    default_section: str = Form("General"),
    default_subject: str = Form(""),
    admin: User = Depends(require_admin),
):
    """
    Accepts an uploaded PDF, performs hybrid layout analysis,
    extracts all questions, images/diagrams, options, and printed answers,
    and returns a structured intermediate representation for admin review.
    Does NOT save anything directly to the database.
    (Kept for older pages; the admin page now uses /import/analyze-pdf/start + /import/jobs/{id}.)
    """
    file_bytes = await _read_import_pdf(file)

    from services.pdf_importer_service import pdf_text_check
    problem = pdf_text_check(file_bytes)
    if problem:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=problem)

    try:
        response = await asyncio.to_thread(
            _analyze_blocking, file_bytes, file.filename, default_pos_marks, default_neg_marks, default_section, default_subject)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to analyze PDF: {str(e)}"
        )
    if response.total_questions == 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=NO_QUESTIONS_MESSAGE)
    return response


@router.post("/import/analyze-pdf/start")
async def import_analyze_pdf_start(
    file: UploadFile = File(...),
    default_pos_marks: float = Form(4.0),
    default_neg_marks: float = Form(1.0),
    default_section: str = Form("General"),
    default_subject: str = Form(""),
    admin: User = Depends(require_admin),
):
    """
    Same as /import/analyze-pdf, but returns {"job_id"} at once and reads the PDF in the background,
    so a big paper on the small server is never cut off by the browser's time limit.
    Poll GET /quizzes/import/jobs/{job_id}.
    """
    from services import import_jobs
    file_bytes = await _read_import_pdf(file)
    if import_jobs.running_for(admin.id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="A PDF you sent is still being read. Wait for it to finish, then try again.")
    if import_jobs.running_count() >= import_jobs.MAX_RUNNING:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail="The server is reading other PDFs right now. Try again in a minute.")
    filename = file.filename

    def work():
        from services.pdf_importer_service import pdf_text_check
        problem = pdf_text_check(file_bytes)
        if problem:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=problem)
        response = _analyze_blocking(file_bytes, filename, default_pos_marks, default_neg_marks, default_section, default_subject)
        if response.total_questions == 0:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=NO_QUESTIONS_MESSAGE)
        return jsonable_encoder(response)

    return {"job_id": import_jobs.start(admin.id, work)}


@router.get("/import/jobs/{job_id}")
async def import_job_status(job_id: str, admin: User = Depends(require_admin)):
    """running → {"status": "running", "elapsed_sec"}; done → {"status": "done", "result": <analyze-pdf reply>};
    a failed read answers with the same error the old endpoint gave."""
    from services import import_jobs
    job = import_jobs.get(job_id, admin.id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="This PDF is no longer being read (the server may have restarted). Press Extract again.")
    if job["status"] == "running":
        return {"status": "running", "elapsed_sec": import_jobs.elapsed(job)}
    if job["status"] == "error":
        raise HTTPException(status_code=job["code"] or 500, detail=job["error"])
    return {"status": "done", "elapsed_sec": import_jobs.elapsed(job), "result": job["result"]}


@router.post("/{quiz_id}/import/confirm", response_model=QuizOut)
async def import_confirm_questions(
    quiz_id: str,
    payload: BulkImportConfirmRequest,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """
    Appends admin-approved questions to the specified quiz.
    Ensures that only questions approved and reviewed by the admin
    are saved to the production database.
    """
    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")
    if quiz.creator_id != admin.id:
        raise HTTPException(status_code=403, detail="Only quiz creator can import questions")

    if not payload.questions:
        raise HTTPException(status_code=400, detail="No questions provided for import")

    from services.media_service import is_enabled, move_quiz_images_to_cloudinary
    updated_quiz = await add_questions_to_quiz(db, quiz_id, payload.questions)
    if is_enabled():
        await db.commit()
        background.add_task(move_quiz_images_to_cloudinary, quiz_id)
    from services.stats_store import invalidate_quiz
    await invalidate_quiz(db, quiz_id)
    return updated_quiz



# ── Chapter tagging (for cross-test weakness analysis) ─────────────────────────

@router.put("/{quiz_id}/chapters", response_model=QuizOut)
async def update_question_chapters(
    quiz_id: str,
    payload: QuestionChapterBulkUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Admin confirms / edits subject + chapter for questions of a quiz (stored as source=admin)."""
    from services.jee_syllabus import canonical_chapter, normalize_subject, subject_of_chapter

    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")
    by_id = {q.id: q for q in quiz.questions}
    bad = []
    for u in payload.updates:
        q = by_id.get(u.question_id)
        if not q:
            bad.append(u.question_id)
            continue
        chapter = canonical_chapter(u.chapter)
        if u.chapter and not chapter:
            raise HTTPException(status_code=400, detail=f"Unknown chapter: {u.chapter}")
        subject = normalize_subject(u.subject) or subject_of_chapter(chapter)
        if chapter and subject and subject_of_chapter(chapter) != subject:
            raise HTTPException(status_code=400, detail=f"Chapter '{chapter}' is not part of {subject}")
        q.subject = subject
        q.chapter = chapter
        q.chapter_source = "admin" if chapter else None
        q.chapter_confidence = None
    if bad:
        raise HTTPException(status_code=400, detail=f"Questions not in this quiz: {', '.join(bad[:5])}")
    from services.stats_store import invalidate_quiz
    await invalidate_quiz(db, quiz_id)   # chapter tags changed: rebuild saved progress numbers
    await db.flush()
    db.expire_all()
    return await get_quiz(db, quiz_id)


@router.post("/{quiz_id}/chapters/auto-tag", response_model=QuizOut)
async def auto_tag_chapters(
    quiz_id: str,
    overwrite_suggestions: bool = False,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """
    Suggest chapters (AI when configured, keywords otherwise) for questions that
    have no chapter yet. Admin-confirmed tags are never overwritten; earlier
    AI/keyword suggestions are only replaced when overwrite_suggestions=true.
    """
    from services.chapter_tagger import suggest_many, question_text_for_tagging
    from services.jee_syllabus import infer_subject

    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")

    targets = [
        q for q in quiz.questions
        if q.chapter_source != "admin" and (not q.chapter or overwrite_suggestions)
    ]
    items = [
        {
            "key": q.id,
            "text": q.tag_text or question_text_for_tagging(q.text, [{"text": o.text} for o in q.options]),
            "subject": q.subject or infer_subject(q.section, quiz.subject),
            "image": q.question_image or q.diagram,
        }
        for q in targets
    ]
    results = await suggest_many(items)
    by_id = {q.id: q for q in targets}
    for r in results:
        q = by_id.get(r["key"])
        if not q:
            continue
        if r.get("read_text") and not q.tag_text:
            q.tag_text = r["read_text"][:4000]
        if r.get("subject") and not q.subject:
            q.subject = r["subject"]
        if r.get("chapter"):
            q.subject = r["subject"] or q.subject
            q.chapter = r["chapter"]
            q.chapter_source = r["source"]
            q.chapter_confidence = r.get("confidence")
    from services.stats_store import invalidate_quiz
    await invalidate_quiz(db, quiz_id)   # chapter tags changed: rebuild saved progress numbers
    await db.flush()
    db.expire_all()
    return await get_quiz(db, quiz_id)


@router.put("/{quiz_id}/answer-keys")
async def update_answer_keys(
    quiz_id: str,
    payload: AnswerKeyBulkUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """
    Set or correct answer keys. Every submitted attempt of the quiz is re-scored
    immediately (like a revised JEE answer key), ranks and analytics follow.
    """
    import re as _re
    from crud.session import rescore_quiz, has_answer_key
    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")
    by_id = {q.id: q for q in quiz.questions}
    for u in payload.updates:
        q = by_id.get(u.question_id)
        if not q:
            raise HTTPException(status_code=400, detail=f"Question {u.question_id} is not in this quiz")
        t = q.question_type or "single_correct"
        n_opts = len(q.options or [])
        if t == "numerical":
            raw = (u.raw_answer or "").strip()
            if raw and not _re.fullmatch(r"[-+]?\d+(\.\d{1,2})?(\s*(or|\|)\s*[-+]?\d+(\.\d{1,2})?)*", raw, _re.IGNORECASE):
                raise HTTPException(status_code=400, detail=f"Q{q.order_index + 1}: numerical answer must be a number with up to 2 decimals (several accepted values: \"41.56 or 42\")")
            q.raw_answer = raw or None
        elif t == "multi_correct":
            letters = sorted(set(_re.findall(r"[A-Fa-f]", u.raw_answer or "")), key=str.upper)
            letters = [l.upper() for l in letters]
            if any(ord(l) - 65 >= n_opts for l in letters):
                raise HTTPException(status_code=400, detail=f"Q{q.order_index + 1}: option letter out of range")
            q.raw_answer = ", ".join(letters) or None
            q.correct_answer = None
        else:
            if u.correct_answer is not None and not (0 <= u.correct_answer < max(n_opts, 1)):
                raise HTTPException(status_code=400, detail=f"Q{q.order_index + 1}: option out of range")
            q.correct_answer = u.correct_answer
            q.raw_answer = chr(65 + u.correct_answer) if u.correct_answer is not None else None
    await db.flush()
    rescored = await rescore_quiz(db, quiz_id)
    db.expire_all()
    fresh = await get_quiz(db, quiz_id)
    return {
        "rescored_attempts": rescored,
        "missing_key_count": sum(1 for q in fresh.questions if not has_answer_key(q)),
        "quiz": QuizOut.model_validate(fresh),
    }
