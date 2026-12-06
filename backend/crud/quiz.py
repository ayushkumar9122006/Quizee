from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from sqlalchemy.orm import selectinload
from models.all_models import Quiz, Question, Option, QuizStatus, ContentType
from schemas.quiz import QuizCreate, QuizUpdate
from services.jee_syllabus import infer_subject, canonical_chapter, subject_of_chapter
from typing import Optional, List
import uuid


def tag_fields(q_data, fallback_subject: Optional[str] = None) -> dict:
    """
    Normalise subject / chapter / chapter_source from an incoming question payload.
    - subject: explicit value, else inferred from the section name ("Physics – Section A")
    - chapter: must be a known syllabus chapter (unknown names are dropped)
    - chapter_source: ai | keyword | admin (defaults to admin when a chapter is given)
    """
    chapter = canonical_chapter(getattr(q_data, "chapter", None))
    subject = infer_subject(getattr(q_data, "subject", None), getattr(q_data, "section", None), fallback_subject)
    if chapter:
        subject = subject_of_chapter(chapter) or subject
    source = getattr(q_data, "chapter_source", None)
    if chapter:
        source = source if source in ("ai", "keyword", "admin") else "admin"
    else:
        source = None
    conf = getattr(q_data, "chapter_confidence", None) if source in ("ai", "keyword") else None
    tag_text = (getattr(q_data, "tag_text", None) or "").strip()[:4000] or None
    return {"subject": subject, "chapter": chapter, "chapter_source": source, "chapter_confidence": conf, "tag_text": tag_text}


def _new_id() -> str:
    return str(uuid.uuid4())


async def create_quiz(db: AsyncSession, data: QuizCreate, creator_id: str) -> Quiz:
    total_q = len(data.questions) or 1
    if data.total_duration_minutes is not None:
        tot_min = round(float(data.total_duration_minutes), 2)
        per_q_min = round(tot_min / total_q, 2)
        time_per_q_sec = int(round(per_q_min * 60))
    else:
        time_per_q_sec = data.time_per_q_sec or 300
        tot_min = round((time_per_q_sec * total_q) / 60.0, 2)

    if data.solution_pdf:
        from services.pdf_compress import shrink_data_url
        data.solution_pdf = await shrink_data_url(data.solution_pdf, 15 * 1024 * 1024)

    quiz = Quiz(
        title=data.title,
        description=data.description,
        instructions=data.instructions,
        solution_pdf=data.solution_pdf,
        solution_pdf_name=data.solution_pdf_name,
        availability_start=data.availability_start,
        availability_end=data.availability_end,
        creator_id=creator_id,
        time_per_q_sec=time_per_q_sec,
        total_duration_minutes=tot_min,
        is_public=data.is_public,
        tags=data.tags,
        subject=data.subject,
        difficulty=data.difficulty,
        category=data.category,
        audience=data.audience,
    )
    db.add(quiz)
    await db.flush()

    total_marks = 0.0
    for i, q_data in enumerate(data.questions):
        q_type = getattr(q_data, "question_type", "single_correct") or "single_correct"
        pos_marks = float(q_data.positive_marks if q_data.positive_marks is not None else (4.0 if q_type == "numerical" else (q_data.marks or 1.0)))
        neg_marks = float(q_data.negative_marks if q_data.negative_marks is not None else (1.0 if q_type == "numerical" else 0.0))
        question = Question(
            quiz_id=quiz.id,
            order_index=i,
            section=q_data.section,
            **tag_fields(q_data, data.subject),
            text=q_data.text,
            question_image=q_data.question_image,
            content_type=q_data.content_type,
            correct_answer=q_data.correct_answer,
            raw_answer=getattr(q_data, "raw_answer", None),
            question_type=getattr(q_data, "question_type", "single_correct") or "single_correct",
            match_data=getattr(q_data, "match_data", None),
            explanation=q_data.explanation,
            explanation_image=getattr(q_data, "explanation_image", None),
            marks=pos_marks,
            positive_marks=pos_marks,
            negative_marks=neg_marks,
            diagram=q_data.diagram,
        )
        db.add(question)
        await db.flush()
        total_marks += pos_marks

        for j, opt in enumerate(q_data.options):
            option = Option(
                question_id=question.id,
                order_index=j,
                text=opt.text,
                image=opt.image,
                content_type=opt.content_type,
            )
            db.add(option)

    quiz.total_marks = total_marks
    await db.flush()
    return quiz


async def get_quiz(db: AsyncSession, quiz_id: str) -> Optional[Quiz]:
    result = await db.execute(
        select(Quiz)
        .options(
            selectinload(Quiz.questions).selectinload(Question.options)
        )
        .where(Quiz.id == quiz_id)
    )
    return result.scalar_one_or_none()


async def get_quizzes_by_creator(db: AsyncSession, creator_id: str) -> List[Quiz]:
    result = await db.execute(
        select(Quiz)
        .where(Quiz.creator_id == creator_id)
        .order_by(Quiz.created_at.desc())
    )
    return list(result.scalars().all())


async def get_published_quizzes(db: AsyncSession) -> List[Quiz]:
    result = await db.execute(
        select(Quiz)
        .where(Quiz.status == QuizStatus.published.value)
        .order_by(Quiz.created_at.desc())
    )
    return list(result.scalars().all())


async def update_quiz(db: AsyncSession, quiz_id: str, data: QuizUpdate) -> Optional[Quiz]:
    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        return None
    dump = data.model_dump(exclude_none=True)
    if dump.get("solution_pdf"):
        from services.pdf_compress import shrink_data_url
        dump["solution_pdf"] = await shrink_data_url(dump["solution_pdf"], 15 * 1024 * 1024)
    if "total_duration_minutes" in dump:
        tot_min = round(float(dump["total_duration_minutes"]), 2)
        total_q = len(quiz.questions) or 1
        per_q_min = round(tot_min / total_q, 2)
        dump["total_duration_minutes"] = tot_min
        dump["time_per_q_sec"] = int(round(per_q_min * 60))
    elif "time_per_q_sec" in dump:
        time_per_q_sec = dump["time_per_q_sec"]
        total_q = len(quiz.questions) or 1
        dump["total_duration_minutes"] = round((time_per_q_sec * total_q) / 60.0, 2)

    for field, value in dump.items():
        setattr(quiz, field, value)
    await db.flush()
    return quiz


async def delete_quiz(db: AsyncSession, quiz_id: str) -> bool:
    """
    Permanently deletes a quiz and all associated data in a single atomic transaction:
    - Quiz sessions
    - Student test attempts (all statuses: submitted, auto_submitted, in_progress)
    - Student answers and responses
    - Leaderboard records
    - Questions, options, and explanations
    """
    from models.all_models import QuizSession, Attempt, Answer, LeaderboardEntry

    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        return False

    # 1. Collect all session IDs belonging strictly to this quiz
    session_ids = (await db.execute(
        select(QuizSession.id).where(QuizSession.quiz_id == quiz_id)
    )).scalars().all()

    if session_ids:
        # 2. Collect all attempt IDs for these sessions
        attempt_ids = (await db.execute(
            select(Attempt.id).where(Attempt.session_id.in_(session_ids))
        )).scalars().all()

        if attempt_ids:
            # Delete all student answers for these attempts
            await db.execute(delete(Answer).where(Answer.attempt_id.in_(attempt_ids)))
            # Delete all student attempts for these sessions
            await db.execute(delete(Attempt).where(Attempt.id.in_(attempt_ids)))

        # Delete all leaderboard records for these sessions
        await db.execute(delete(LeaderboardEntry).where(LeaderboardEntry.session_id.in_(session_ids)))

        # Delete all sessions for this quiz
        await db.execute(delete(QuizSession).where(QuizSession.id.in_(session_ids)))

    # 3. Clean up any remaining answers linked to questions of this quiz
    question_ids = [q.id for q in (quiz.questions or [])]
    if question_ids:
        await db.execute(delete(Answer).where(Answer.question_id.in_(question_ids)))

    # 4. Delete the quiz entity (questions, options, explanations deleted via cascade)
    await db.delete(quiz)
    await db.flush()
    return True


async def publish_quiz(db: AsyncSession, quiz_id: str) -> Optional[Quiz]:
    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        return None
    quiz.status = QuizStatus.published.value
    await db.flush()
    return quiz


async def add_questions_to_quiz(db: AsyncSession, quiz_id: str, new_questions: List) -> Optional[Quiz]:
    quiz = await get_quiz(db, quiz_id)
    if not quiz:
        return None

    current_count = len(quiz.questions)
    total_marks_added = 0.0

    for i, q_data in enumerate(new_questions):
        q_type = getattr(q_data, "question_type", "single_correct") or "single_correct"
        pos_marks = float(q_data.positive_marks if q_data.positive_marks is not None else (4.0 if q_type == "numerical" else (q_data.marks or 1.0)))
        neg_marks = float(q_data.negative_marks if q_data.negative_marks is not None else (1.0 if q_type == "numerical" else 0.0))
        exp = q_data.explanation
        if not exp and getattr(q_data, "source_page", None):
            exp = f"PDF Page {q_data.source_page}"

        question = Question(
            quiz_id=quiz.id,
            order_index=current_count + i,
            section=q_data.section or "General",
            **tag_fields(q_data, quiz.subject),
            text=q_data.text or "",
            question_image=q_data.question_image,
            content_type=getattr(q_data, "content_type", None) or ContentType.text,
            correct_answer=q_data.correct_answer,
            raw_answer=getattr(q_data, "raw_answer", None),
            question_type=getattr(q_data, "question_type", "single_correct") or "single_correct",
            match_data=getattr(q_data, "match_data", None),
            explanation=exp,
            explanation_image=getattr(q_data, "explanation_image", None),
            marks=pos_marks,
            positive_marks=pos_marks,
            negative_marks=neg_marks,
            diagram=q_data.diagram,
        )
        db.add(question)
        await db.flush()
        total_marks_added += pos_marks

        for j, opt in enumerate(q_data.options):
            option = Option(
                question_id=question.id,
                order_index=j,
                text=opt.text or "",
                image=opt.image,
                content_type=getattr(opt, "content_type", None) or ContentType.text,
            )
            db.add(option)

    quiz.total_marks = float(quiz.total_marks or 0.0) + total_marks_added
    new_total_q = current_count + len(new_questions)
    if quiz.total_duration_minutes is not None and new_total_q > 0:
        per_q_min = round(quiz.total_duration_minutes / new_total_q, 2)
        quiz.time_per_q_sec = int(round(per_q_min * 60))
    await db.flush()
    db.expire_all()
    return await get_quiz(db, quiz_id)



async def list_quiz_summaries(db: AsyncSession, *, creator_id: Optional[str] = None, published_only: bool = False) -> List[dict]:
    """
    Quiz cards for lists in two queries total (was one full quiz load per quiz,
    including every base64 image and the solution PDF).
    """
    from sqlalchemy import func, case
    q = select(
        Quiz.id, Quiz.title, Quiz.description, Quiz.instructions, Quiz.status, Quiz.time_per_q_sec,
        Quiz.total_duration_minutes, Quiz.total_marks, Quiz.is_public, Quiz.tags, Quiz.subject,
        Quiz.difficulty, Quiz.category, Quiz.audience, Quiz.is_free, Quiz.paper_group, Quiz.paper_no, Quiz.availability_start, Quiz.availability_end, Quiz.creator_id,
        Quiz.created_at, Quiz.updated_at, Quiz.solution_pdf_name,
        (Quiz.solution_pdf.isnot(None)).label("has_solution_pdf"),
    ).order_by(Quiz.created_at.desc())
    if creator_id:
        q = q.where(Quiz.creator_id == creator_id)
    if published_only:
        q = q.where(Quiz.status == QuizStatus.published.value)
    quizzes = [dict(r._mapping) for r in (await db.execute(q)).all()]
    if not quizzes:
        return []
    ids = [x["id"] for x in quizzes]
    sec_rows = (await db.execute(
        select(
            Question.quiz_id, Question.section, Question.subject,
            func.count(Question.id), func.min(Question.order_index),
            func.sum(case((Question.chapter.is_(None), 1), else_=0)),
            func.max(Question.positive_marks), func.max(Question.negative_marks),
            func.sum(case((Question.explanation_image.isnot(None), 1), else_=0)),
        ).where(Question.quiz_id.in_(ids)).group_by(Question.quiz_id, Question.section, Question.subject)
    )).all()
    per_quiz: dict = {}
    for quiz_id, section, subject, cnt, first_idx, untagged, pos, neg, sols in sec_rows:
        per_quiz.setdefault(quiz_id, []).append((first_idx, section, subject, cnt, untagged or 0, pos, neg, sols or 0))
    # answer keys: same rule as scoring (crud.session.has_answer_key)
    from crud.session import has_answer_key
    missing: dict = {}
    for q in (await db.execute(
        select(Question.quiz_id, Question.question_type, Question.correct_answer, Question.raw_answer)
        .where(Question.quiz_id.in_(ids))
    )).all():
        if not has_answer_key(q):
            missing[q.quiz_id] = missing.get(q.quiz_id, 0) + 1
    out = []
    for x in quizzes:
        secs = sorted(per_quiz.get(x["id"], []), key=lambda t: t[0])
        n = sum(t[3] for t in secs)
        tot = x["total_duration_minutes"]
        if tot is None:
            tot = round(((x["time_per_q_sec"] or 300) * (n or 1)) / 60.0, 2)
        out.append({
            **x,
            "total_duration_minutes": round(float(tot), 2),
            "time_per_question_min": round(float(tot) / (n or 1), 2),
            "question_count": n,
            "untagged_count": sum(t[4] for t in secs),
            "missing_key_count": missing.get(x["id"], 0),
            "solution_count": sum(t[7] for t in secs),   # questions with a per-question solution picture
            "sections": [{"name": t[1], "subject": t[2], "count": t[3]} for t in secs],
            "subjects": list(dict.fromkeys(t[2] for t in secs if t[2])),
            "positive_marks": secs[0][5] if secs else None,
            "negative_marks": secs[0][6] if secs else None,
        })
    return out
