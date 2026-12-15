"""
QuizForge — Database Models
All SQLAlchemy ORM models in one file for clarity.
Import via: from models import User, Quiz, Question ...
"""
import uuid
import enum
from datetime import datetime
from sqlalchemy import (
    String, Integer, Float, Boolean, Text, DateTime,
    ForeignKey, JSON, Index, UniqueConstraint
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from database.config import Base


def new_uuid() -> str:
    return str(uuid.uuid4())


# ── Enums ──────────────────────────────────────────────────────────────────────

class UserRole(str, enum.Enum):
    admin   = "admin"
    student = "student"


class QuizStatus(str, enum.Enum):
    draft     = "draft"
    published = "published"
    archived  = "archived"


class SessionStatus(str, enum.Enum):
    waiting   = "waiting"    # room created, waiting for students
    active    = "active"     # quiz in progress
    completed = "completed"  # all submitted or time expired


class AttemptStatus(str, enum.Enum):
    in_progress = "in_progress"
    submitted   = "submitted"
    auto_submitted = "auto_submitted"


class ContentType(str, enum.Enum):
    text  = "text"
    image = "image"
    both  = "both"


# ── Users ─────────────────────────────────────────────────────────────────────

class User(Base):
    """
    Stores both admins and students.
    Role determines what they can do.
    """
    __tablename__ = "users"

    id          : Mapped[str]      = mapped_column(String(36), primary_key=True, default=new_uuid)
    email       : Mapped[str]      = mapped_column(String(255), unique=True, nullable=False, index=True)
    name        : Mapped[str]      = mapped_column(String(255), nullable=False)
    hashed_password: Mapped[str]   = mapped_column(String(255), nullable=False)
    role        : Mapped[UserRole] = mapped_column(String(20), default=UserRole.student.value, nullable=False)
    is_active   : Mapped[bool]     = mapped_column(Boolean, default=True, nullable=False)
    avatar_url  : Mapped[str|None] = mapped_column(String(500), nullable=True)
    target_marks: Mapped[float|None] = mapped_column(Float, nullable=True)  # student's JEE goal, out of 300
    daily_goal  : Mapped[int]   = mapped_column(Integer, default=10, server_default="10", nullable=False)  # questions to revise per day (streak)
    access_until: Mapped[datetime|None] = mapped_column(DateTime, nullable=True)  # JEE Main plan access ends (UTC); set on first check
    advanced_until: Mapped[datetime|None] = mapped_column(DateTime, nullable=True)  # JEE Main + Advanced plan access ends (covers Main too)
    trial_until: Mapped[datetime|None] = mapped_column(DateTime, nullable=True)  # Free tag (free tests only) ends; first check starts a 7-day one
    reminder_sent_for: Mapped[datetime|None] = mapped_column(DateTime, nullable=True)  # access_until the "2 days left" email was sent for
    email_opt_out: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)  # no announcement emails (unsubscribe link)
    created_at  : Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at  : Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # relationships
    quizzes     : Mapped[list["Quiz"]]         = relationship("Quiz", back_populates="creator", cascade="all, delete-orphan")
    attempts    : Mapped[list["Attempt"]]      = relationship("Attempt", back_populates="student", cascade="all, delete-orphan")
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship("RefreshToken", back_populates="user", cascade="all, delete-orphan")


class RefreshToken(Base):
    """Stored refresh tokens for JWT rotation."""
    __tablename__ = "refresh_tokens"

    id         : Mapped[str]      = mapped_column(String(36), primary_key=True, default=new_uuid)
    token      : Mapped[str]      = mapped_column(String(512), unique=True, nullable=False, index=True)
    user_id    : Mapped[str]      = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at : Mapped[datetime] = mapped_column(DateTime, nullable=False)
    revoked    : Mapped[bool]     = mapped_column(Boolean, default=False, nullable=False)
    created_at : Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    user : Mapped["User"] = relationship("User", back_populates="refresh_tokens")


class PasswordResetOTP(Base):
    """Stores secure, hashed OTP and reset tokens for student & admin password recovery."""
    __tablename__ = "password_reset_otps"

    id         : Mapped[str]          = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id    : Mapped[str]          = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role       : Mapped[str]          = mapped_column(String(20), nullable=False) # "admin" or "student"
    hashed_otp : Mapped[str]          = mapped_column(String(255), nullable=False)
    reset_token: Mapped[str|None]     = mapped_column(String(255), unique=True, nullable=True, index=True)
    expires_at : Mapped[datetime]     = mapped_column(DateTime, nullable=False)
    consumed   : Mapped[bool]         = mapped_column(Boolean, default=False, nullable=False)
    attempts   : Mapped[int]          = mapped_column(Integer, default=0, nullable=False)
    created_at : Mapped[datetime]     = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    user : Mapped["User"] = relationship("User")


# ── Quiz ──────────────────────────────────────────────────────────────────────

class Quiz(Base):
    """
    Top-level quiz entity created by an admin.
    Contains metadata + all questions via relationship.
    """
    __tablename__ = "quizzes"

    id             : Mapped[str]        = mapped_column(String(36), primary_key=True, default=new_uuid)
    title          : Mapped[str]        = mapped_column(String(500), nullable=False)
    description    : Mapped[str|None]   = mapped_column(Text, nullable=True)
    creator_id     : Mapped[str]        = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    status         : Mapped[QuizStatus] = mapped_column( String(20), default=QuizStatus.draft.value, nullable=False)
    time_per_q_sec : Mapped[int]        = mapped_column(Integer, default=300, nullable=False)  # seconds
    total_duration_minutes: Mapped[float|None] = mapped_column(Float, nullable=True) # Authoritative total quiz duration in minutes (max 2 decimals)
    total_marks    : Mapped[float]      = mapped_column(Float, default=0.0, nullable=False)     # auto-computed
    is_public      : Mapped[bool]       = mapped_column(Boolean, default=False, nullable=False)
    tags           : Mapped[list|None]  = mapped_column(JSON, nullable=True)     # ["math","algebra"]
    subject        : Mapped[str|None]   = mapped_column(String(255), nullable=True)
    difficulty     : Mapped[str|None]   = mapped_column(String(50), nullable=True)  # easy/medium/hard
    category       : Mapped[str]        = mapped_column(String(30), default="jee_main", server_default="jee_main", nullable=False)  # jee_main | jee_advanced | part_syllabus | formula
    audience       : Mapped[str]        = mapped_column(String(20), default="all", server_default="all", nullable=False)  # who sees it: all | main | advanced (plan)
    is_free        : Mapped[bool]       = mapped_column(Boolean, default=False, server_default="false", nullable=False)  # free test: open to trial (unpaid) students
    paper_group    : Mapped[str|None]   = mapped_column(String(36), nullable=True, index=True)  # JEE Advanced: Paper 1 + Paper 2 share a group
    paper_no       : Mapped[int|None]   = mapped_column(Integer, nullable=True)                 # 1 or 2 within the group
    instructions   : Mapped[str|None]   = mapped_column(Text, nullable=True)
    solution_pdf   : Mapped[str|None]   = mapped_column(Text, nullable=True)     # base64 data URL or path
    solution_pdf_name: Mapped[str|None] = mapped_column(String(255), nullable=True) # original filename
    availability_start: Mapped[datetime|None] = mapped_column(DateTime(timezone=True), nullable=True)
    availability_end  : Mapped[datetime|None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at     : Mapped[datetime]   = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at     : Mapped[datetime]   = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    @property
    def has_solution_pdf(self) -> bool:
        return bool(self.solution_pdf)

    @property
    def effective_total_duration_minutes(self) -> float:
        """Returns authoritative total duration in minutes (2 decimals), falling back to time_per_q_sec for legacy quizzes."""
        if self.total_duration_minutes is not None:
            return round(self.total_duration_minutes, 2)
        total_q = len(self.questions) if self.questions else 1
        return round((self.time_per_q_sec * total_q) / 60.0, 2)

    @property
    def time_per_question_min(self) -> float:
        """Returns per-question duration in minutes (2 decimals)."""
        tot = self.effective_total_duration_minutes
        total_q = len(self.questions) if self.questions else 1
        return round(tot / total_q, 2)

    # relationships
    creator   : Mapped["User"]              = relationship("User", back_populates="quizzes")
    questions : Mapped[list["Question"]]    = relationship("Question", back_populates="quiz", cascade="all, delete-orphan", passive_deletes=True, order_by="Question.order_index")
    sessions  : Mapped[list["QuizSession"]] = relationship("QuizSession", back_populates="quiz", cascade="all, delete-orphan", passive_deletes=True)


# ── Question ──────────────────────────────────────────────────────────────────

class Question(Base):
    """
    A single question inside a quiz.
    Supports text, image, or both for the question itself.
    Correct answer index refers to position in options list.
    correct_answer=None means AI will resolve it on submission.
    """
    __tablename__ = "questions"

    id             : Mapped[str]          = mapped_column(String(36), primary_key=True, default=new_uuid)
    quiz_id        : Mapped[str]          = mapped_column(String(36), ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False, index=True)
    order_index    : Mapped[int]          = mapped_column(Integer, nullable=False, default=0)
    section        : Mapped[str]          = mapped_column(String(255), default="General", nullable=False)
    # Syllabus tagging used for cross-test weakness analysis.
    # subject: Physics | Chemistry | Mathematics (section stays free-form, e.g. "Physics – Section A (MCQ)")
    subject        : Mapped[str|None]     = mapped_column(String(50), nullable=True, index=True)
    chapter        : Mapped[str|None]     = mapped_column(String(120), nullable=True, index=True)
    chapter_source : Mapped[str|None]     = mapped_column(String(20), nullable=True)  # ai | keyword | admin
    chapter_confidence: Mapped[float|None] = mapped_column(Float, nullable=True)  # of an ai / keyword suggestion; < 0.7 = "check"
    tag_text       : Mapped[str|None]     = mapped_column(Text, nullable=True)  # plain text of an image-only statement (for tagging)
    text           : Mapped[str]          = mapped_column(Text, default="", nullable=False)
    question_image : Mapped[str|None]     = mapped_column(Text, nullable=True)  # file path OR base64 data URL
    content_type   : Mapped[ContentType]  = mapped_column(String(20), default=ContentType.text.value)
    correct_answer : Mapped[int|None]     = mapped_column(Integer, nullable=True)       # 0-based index; None = AI resolves
    explanation    : Mapped[str|None]     = mapped_column(Text, nullable=True)
    explanation_image: Mapped[str|None]   = mapped_column(Text, nullable=True)
    marks          : Mapped[float]        = mapped_column(Float, default=1.0, nullable=False)
    positive_marks : Mapped[float]        = mapped_column(Float, default=1.0, nullable=False)
    negative_marks : Mapped[float]        = mapped_column(Float, default=0.0, nullable=False)
    question_type  : Mapped[str]          = mapped_column(String(50), default="single_correct", nullable=False)
    raw_answer     : Mapped[str|None]     = mapped_column(String(255), nullable=True)
    match_data     : Mapped[str|None]     = mapped_column(Text, nullable=True)   # JSON string storing structured columns: { column_1, column_2 }
    diagram        : Mapped[str|None]     = mapped_column(Text, nullable=True)   # attached diagram path OR base64 data URL
    created_at     : Mapped[datetime]     = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at     : Mapped[datetime]     = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # relationships
    quiz        : Mapped["Quiz"]           = relationship("Quiz", back_populates="questions")
    options     : Mapped[list["Option"]]   = relationship("Option", back_populates="question", cascade="all, delete-orphan", passive_deletes=True, order_by="Option.order_index")
    answers     : Mapped[list["Answer"]]   = relationship("Answer", back_populates="question", cascade="all, delete-orphan", passive_deletes=True)
    explanations: Mapped[list["Explanation"]] = relationship("Explanation", back_populates="question", cascade="all, delete-orphan", passive_deletes=True)

    __table_args__ = (
        Index("ix_questions_quiz_order", "quiz_id", "order_index"),
    )


class Option(Base):
    """
    One answer option for a question.
    Can be text, image, or both.
    """
    __tablename__ = "options"

    id           : Mapped[str]         = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id  : Mapped[str]         = mapped_column(String(36), ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True)
    order_index  : Mapped[int]         = mapped_column(Integer, nullable=False)     # 0=A, 1=B, 2=C, 3=D
    text         : Mapped[str]         = mapped_column(Text, default="", nullable=False)
    image        : Mapped[str|None]    = mapped_column(Text, nullable=True)  # file path OR base64 data URL
    content_type : Mapped[ContentType] = mapped_column(String(20), default=ContentType.text.value)
    created_at   : Mapped[datetime]    = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    question : Mapped["Question"] = relationship("Question", back_populates="options")

    __table_args__ = (
        Index("ix_options_question_order", "question_id", "order_index"),
    )


# ── Quiz Session ─────────────────────────────────────────────────────────────

class QuizSession(Base):
    """
    Internal container for the attempts of one quiz. Created automatically the
    first time a student starts the test (POST /quizzes/{id}/start-attempt).
    """
    __tablename__ = "quiz_sessions"

    id          : Mapped[str]           = mapped_column(String(36), primary_key=True, default=new_uuid)
    quiz_id     : Mapped[str]           = mapped_column(String(36), ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False, index=True)
    status      : Mapped[SessionStatus] = mapped_column(String(20), default=SessionStatus.waiting.value, nullable=False)
    started_at  : Mapped[datetime|None] = mapped_column(DateTime, nullable=True)
    ended_at    : Mapped[datetime|None] = mapped_column(DateTime, nullable=True)
    created_at  : Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    max_students: Mapped[int]           = mapped_column(Integer, default=100, nullable=False)

    # relationships
    quiz     : Mapped["Quiz"]          = relationship("Quiz", back_populates="sessions")
    attempts : Mapped[list["Attempt"]] = relationship("Attempt", back_populates="session", cascade="all, delete-orphan", passive_deletes=True)
    leaderboard_entries: Mapped[list["LeaderboardEntry"]] = relationship("LeaderboardEntry", cascade="all, delete-orphan", passive_deletes=True)


# ── Attempt ───────────────────────────────────────────────────────────────────

class Attempt(Base):
    """
    One student's attempt at one quiz session.
    Stores overall score and timing.
    """
    __tablename__ = "attempts"

    id             : Mapped[str]           = mapped_column(String(36), primary_key=True, default=new_uuid)
    session_id     : Mapped[str]           = mapped_column(String(36), ForeignKey("quiz_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id     : Mapped[str]           = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    score          : Mapped[float]         = mapped_column(Float, default=0.0, nullable=False)
    total_marks    : Mapped[float]         = mapped_column(Float, default=0.0, nullable=False)
    accuracy       : Mapped[float]         = mapped_column(Float, default=0.0, nullable=False)
    correct_count  : Mapped[int]           = mapped_column(Integer, default=0, nullable=False)
    incorrect_count: Mapped[int]           = mapped_column(Integer, default=0, nullable=False)
    skipped_count  : Mapped[int]           = mapped_column(Integer, default=0, nullable=False)
    marked_count   : Mapped[int]           = mapped_column(Integer, default=0, nullable=False)
    status         : Mapped[AttemptStatus] = mapped_column(String(20), default=AttemptStatus.in_progress.value)
    started_at     : Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    submitted_at   : Mapped[datetime|None] = mapped_column(DateTime, nullable=True)
    time_taken_sec : Mapped[int]           = mapped_column(Integer, default=0, nullable=False)
    rank           : Mapped[int|None]      = mapped_column(Integer, nullable=True)  # computed after all submit
    tab_switches   : Mapped[int]           = mapped_column(Integer, default=0, server_default="0", nullable=False)  # strikes (max 3)

    # relationships
    session  : Mapped["QuizSession"]  = relationship("QuizSession", back_populates="attempts")
    student  : Mapped["User"]         = relationship("User", back_populates="attempts")
    answers  : Mapped[list["Answer"]] = relationship("Answer", back_populates="attempt", cascade="all, delete-orphan", passive_deletes=True)

    __table_args__ = (
        UniqueConstraint("session_id", "student_id", name="uq_attempt_session_student"),
    )


# ── Answer ────────────────────────────────────────────────────────────────────

class Answer(Base):
    """
    A student's answer to one specific question in their attempt.
    selected_option is 0-based index; None means skipped.
    """
    __tablename__ = "answers"

    id              : Mapped[str]      = mapped_column(String(36), primary_key=True, default=new_uuid)
    attempt_id      : Mapped[str]      = mapped_column(String(36), ForeignKey("attempts.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id     : Mapped[str]      = mapped_column(String(36), ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True)
    selected_option : Mapped[int|None] = mapped_column(Integer, nullable=True)    # None = skipped
    response_text   : Mapped[str|None] = mapped_column(String(500), nullable=True)
    marked_for_review: Mapped[bool]    = mapped_column(Boolean, default=False, nullable=False)
    is_correct      : Mapped[bool]     = mapped_column(Boolean, default=False, nullable=False)
    marks_awarded   : Mapped[float]    = mapped_column(Float, default=0.0, nullable=False)
    time_taken_sec  : Mapped[int]      = mapped_column(Integer, default=0, nullable=False)
    answered_at     : Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    error_reason    : Mapped[str|None] = mapped_column(String(20), nullable=True)  # student's own tag on a wrong answer (services/error_reasons.py)

    # relationships
    attempt  : Mapped["Attempt"]   = relationship("Attempt", back_populates="answers")
    question : Mapped["Question"]  = relationship("Question", back_populates="answers")

    __table_args__ = (
        UniqueConstraint("attempt_id", "question_id", name="uq_answer_attempt_question"),
    )


# ── Leaderboard ───────────────────────────────────────────────────────────────

class LeaderboardEntry(Base):
    """
    Denormalized leaderboard snapshot per session.
    Updated as students submit; read for ranks and the results leaderboard.
    """
    __tablename__ = "leaderboard"

    id          : Mapped[str]      = mapped_column(String(36), primary_key=True, default=new_uuid)
    session_id  : Mapped[str]      = mapped_column(String(36), ForeignKey("quiz_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id  : Mapped[str]      = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    student_name: Mapped[str]      = mapped_column(String(255), nullable=False)
    score       : Mapped[float]    = mapped_column(Float, default=0.0, nullable=False)
    total_marks : Mapped[float]    = mapped_column(Float, default=0.0, nullable=False)
    accuracy    : Mapped[float]    = mapped_column(Float, default=0.0, nullable=False)  # 0.0–1.0
    rank        : Mapped[int]      = mapped_column(Integer, default=0, nullable=False)
    time_taken_sec: Mapped[int]    = mapped_column(Integer, default=0, nullable=False)
    submitted_at: Mapped[datetime|None] = mapped_column(DateTime, nullable=True)
    updated_at  : Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("session_id", "student_id", name="uq_leaderboard_session_student"),
        Index("ix_leaderboard_session_rank", "session_id", "rank"),
    )


# ── Explanation ───────────────────────────────────────────────────────────────

class Explanation(Base):
    """
    AI-generated or manual explanation for a question.
    Cached here so we don't call OpenRouter on every request.
    """
    __tablename__ = "explanations"

    id           : Mapped[str]      = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id  : Mapped[str]      = mapped_column(String(36), ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, unique=True)
    text         : Mapped[str]      = mapped_column(Text, nullable=False)
    is_ai        : Mapped[bool]     = mapped_column(Boolean, default=True, nullable=False)
    created_at   : Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at   : Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    question : Mapped["Question"] = relationship("Question", back_populates="explanations")


# ── Notice Board ──────────────────────────────────────────────────────────────

class NoticePriority(str, enum.Enum):
    low    = "low"
    medium = "medium"
    high   = "high"
    urgent = "urgent"


class Notice(Base):
    """
    Admin-published announcements / notices for students.
    """
    __tablename__ = "notices"

    id             : Mapped[str]           = mapped_column(String(36), primary_key=True, default=new_uuid)
    title          : Mapped[str]           = mapped_column(String(255), nullable=False)
    content        : Mapped[str]           = mapped_column(Text, nullable=False)
    priority       : Mapped[str]           = mapped_column(String(20), default=NoticePriority.medium.value, nullable=False)
    is_active      : Mapped[bool]          = mapped_column(Boolean, default=True, nullable=False, index=True)
    pinned         : Mapped[bool]          = mapped_column(Boolean, default=False, nullable=False, index=True)
    creator_id     : Mapped[str]           = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    attachment_url : Mapped[str|None]      = mapped_column(String(1000), nullable=True)
    attachment_name: Mapped[str|None]      = mapped_column(String(255), nullable=True)
    expires_at     : Mapped[datetime|None] = mapped_column(DateTime, nullable=True)
    created_at     : Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at     : Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    creator : Mapped["User"] = relationship("User")
    reads   : Mapped[list["NoticeRead"]] = relationship("NoticeRead", back_populates="notice", cascade="all, delete-orphan")


class EmailBroadcast(Base):
    """An email the admin sent to many students (notice board → Email students); services/broadcast_service.py."""
    __tablename__ = "email_broadcasts"

    id          : Mapped[str]           = mapped_column(String(36), primary_key=True, default=new_uuid)
    admin_id    : Mapped[str|None]      = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    notice_id   : Mapped[str|None]      = mapped_column(String(36), ForeignKey("notices.id", ondelete="SET NULL"), nullable=True, index=True)
    subject     : Mapped[str]           = mapped_column(String(200), nullable=False)
    message     : Mapped[str]           = mapped_column(Text, nullable=False)
    audience    : Mapped[str]           = mapped_column(String(20), nullable=False)       # all | free | main | advanced | expired | selected
    recipients  : Mapped[int]           = mapped_column(Integer, default=0, nullable=False)  # addresses it was meant for
    sent        : Mapped[int]           = mapped_column(Integer, default=0, nullable=False)
    failed      : Mapped[int]           = mapped_column(Integer, default=0, nullable=False)
    skipped     : Mapped[int]           = mapped_column(Integer, default=0, nullable=False)  # over today's limit
    opted_out   : Mapped[int]           = mapped_column(Integer, default=0, nullable=False)
    status      : Mapped[str]           = mapped_column(String(20), default="sending", nullable=False)  # sending | done | failed
    error       : Mapped[str|None]      = mapped_column(String(500), nullable=True)
    created_at  : Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    finished_at : Mapped[datetime|None] = mapped_column(DateTime, nullable=True)


class ChapterStatus(Base):
    """A student's own syllabus map: how far they have studied each chapter (services/syllabus_service.py).
    Never deleted when changed: "unset" clears it, and every change is also written to chapter_status_log."""
    __tablename__ = "chapter_status"
    __table_args__ = (UniqueConstraint("student_id", "subject", "chapter", name="uq_chapter_status_student_chapter"),)

    id          : Mapped[str]      = mapped_column(String(36), primary_key=True, default=new_uuid)
    student_id  : Mapped[str]      = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject     : Mapped[str]      = mapped_column(String(40), nullable=False)
    chapter     : Mapped[str]      = mapped_column(String(120), nullable=False)
    status      : Mapped[str]      = mapped_column(String(20), nullable=False)      # done | half | not_started | unset
    source      : Mapped[str]      = mapped_column(String(20), default="student", nullable=False)   # student | suggestion | after_test
    updated_at  : Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class ChapterStatusLog(Base):
    """Dated history of chapter_status changes: a test is judged by the status the chapter had on the test date."""
    __tablename__ = "chapter_status_log"

    id          : Mapped[str]      = mapped_column(String(36), primary_key=True, default=new_uuid)
    student_id  : Mapped[str]      = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject     : Mapped[str]      = mapped_column(String(40), nullable=False)
    chapter     : Mapped[str]      = mapped_column(String(120), nullable=False)
    status      : Mapped[str]      = mapped_column(String(20), nullable=False)
    source      : Mapped[str]      = mapped_column(String(20), default="student", nullable=False)
    changed_at  : Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class NoticeRead(Base):
    """
    Per-student read receipt tracking for notices.
    """
    __tablename__ = "notice_reads"

    id         : Mapped[str]      = mapped_column(String(36), primary_key=True, default=new_uuid)
    notice_id  : Mapped[str]      = mapped_column(String(36), ForeignKey("notices.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id    : Mapped[str]      = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    read_at    : Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    notice : Mapped["Notice"] = relationship("Notice", back_populates="reads")
    user   : Mapped["User"]   = relationship("User")

    __table_args__ = (
        UniqueConstraint("notice_id", "user_id", name="uq_notice_user_read"),
    )



# ── Mistake notebook & practice ───────────────────────────────────────────────

class MistakeItem(Base):
    """
    A question the student got wrong / skipped, scheduled for spaced re-attempts.
    Due immediately, then again 3, 7 and 21 days after each review; mastered
    after two correct re-attempts in a row. A new mistake on the same question
    (in a later test or practice) re-opens it.
    """
    __tablename__ = "mistake_items"

    id              : Mapped[str]           = mapped_column(String(36), primary_key=True, default=new_uuid)
    student_id      : Mapped[str]           = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    question_id     : Mapped[str]           = mapped_column(String(36), ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True)
    quiz_id         : Mapped[str]           = mapped_column(String(36), ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False, index=True)
    source_attempt_id: Mapped[str|None]     = mapped_column(String(36), nullable=True)
    origin          : Mapped[str]           = mapped_column(String(20), default="wrong", nullable=False)   # wrong | partial | skipped
    status          : Mapped[str]           = mapped_column(String(20), default="open", nullable=False)    # open | mastered
    correct_streak  : Mapped[int]           = mapped_column(Integer, default=0, nullable=False)
    review_count    : Mapped[int]           = mapped_column(Integer, default=0, nullable=False)
    next_due_at     : Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    last_reviewed_at: Mapped[datetime|None] = mapped_column(DateTime, nullable=True)
    last_result     : Mapped[str|None]      = mapped_column(String(20), nullable=True)                     # correct | wrong
    created_at      : Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at      : Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("student_id", "question_id", name="uq_mistake_student_question"),
        Index("ix_mistake_student_status_due", "student_id", "status", "next_due_at"),
    )


class MistakeReview(Base):
    """One re-attempt of a notebook item (feeds the daily streak and goal)."""
    __tablename__ = "mistake_reviews"

    id          : Mapped[str]      = mapped_column(String(36), primary_key=True, default=new_uuid)
    student_id  : Mapped[str]      = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    item_id     : Mapped[str]      = mapped_column(String(36), ForeignKey("mistake_items.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id : Mapped[str]      = mapped_column(String(36), nullable=False)
    result      : Mapped[str]      = mapped_column(String(20), nullable=False)      # correct | wrong
    reviewed_at : Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index("ix_mistake_reviews_student_time", "student_id", "reviewed_at"),
    )


class PracticeSet(Base):
    """A generated 'practice my weak chapters' set (untimed, instant feedback)."""
    __tablename__ = "practice_sets"

    id          : Mapped[str]           = mapped_column(String(36), primary_key=True, default=new_uuid)
    student_id  : Mapped[str]           = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    chapters    : Mapped[list]          = mapped_column(JSON, nullable=False)       # [{subject, chapter}]
    question_ids: Mapped[list]          = mapped_column(JSON, nullable=False)
    created_at  : Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at: Mapped[datetime|None] = mapped_column(DateTime, nullable=True)


class PracticeAnswer(Base):
    __tablename__ = "practice_answers"

    id          : Mapped[str]      = mapped_column(String(36), primary_key=True, default=new_uuid)
    set_id      : Mapped[str]      = mapped_column(String(36), ForeignKey("practice_sets.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id : Mapped[str]      = mapped_column(String(36), ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True)
    kind        : Mapped[str]      = mapped_column(String(20), nullable=False)      # correct | partial | wrong | skipped
    answered_at : Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("set_id", "question_id", name="uq_practice_set_question"),
    )


# ── Saved analytics (Phase 2: progress pages read these instead of every answer) ─

class AttemptStats(Base):
    """
    Per-attempt summary saved when the attempt is submitted (rebuilt on demand if
    missing or out of date). Small columns are what other students' pages need
    (rank, percentile, subject comparison); `data` holds this attempt's own
    totals / chapter / question-type buckets as compact JSON.
    """
    __tablename__ = "attempt_stats"

    attempt_id     : Mapped[str]           = mapped_column(String(36), ForeignKey("attempts.id", ondelete="CASCADE"), primary_key=True)
    quiz_id        : Mapped[str]           = mapped_column(String(36), ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id     : Mapped[str]           = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id     : Mapped[str]           = mapped_column(String(36), nullable=False)
    version        : Mapped[int]           = mapped_column(Integer, nullable=False, default=1)
    submitted_at   : Mapped[datetime|None] = mapped_column(DateTime, nullable=True)
    score          : Mapped[float]         = mapped_column(Float, nullable=False, default=0.0)
    total_marks    : Mapped[float]         = mapped_column(Float, nullable=False, default=0.0)
    score_pct      : Mapped[float]         = mapped_column(Float, nullable=False, default=0.0)
    time_taken_sec : Mapped[int]           = mapped_column(Integer, nullable=False, default=0)
    auto_submitted : Mapped[bool]          = mapped_column(Boolean, nullable=False, default=False)
    subjects       : Mapped[str]           = mapped_column(Text, nullable=False, default="{}")   # {subject: bucket}
    data           : Mapped[str]           = mapped_column(Text, nullable=False, default="{}")   # totals, chapters, question types
    computed_at    : Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class QuizStats(Base):
    """Per-test batch numbers (question difficulty, chapter accuracy), cached and refreshed when stale."""
    __tablename__ = "quiz_stats"

    quiz_id     : Mapped[str]      = mapped_column(String(36), ForeignKey("quizzes.id", ondelete="CASCADE"), primary_key=True)
    version     : Mapped[int]      = mapped_column(Integer, nullable=False, default=1)
    attempts    : Mapped[int]      = mapped_column(Integer, nullable=False, default=0)
    data        : Mapped[str]      = mapped_column(Text, nullable=False, default="{}")
    computed_at : Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


# ── Payments (Razorpay 30-day passes) ─────────────────────────────────────────

class Payment(Base):
    """
    One Razorpay order (and its payment), or a free-days grant by the admin
    (status "granted", amount 0). Access is extended only once per row.
    """
    __tablename__ = "payments"

    id                  : Mapped[str]           = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id             : Mapped[str]           = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    razorpay_order_id   : Mapped[str|None]      = mapped_column(String(64), nullable=True, unique=True)
    razorpay_payment_id : Mapped[str|None]      = mapped_column(String(64), nullable=True, unique=True)
    amount_paise        : Mapped[int]           = mapped_column(Integer, nullable=False, default=0)
    currency            : Mapped[str]           = mapped_column(String(8), nullable=False, default="INR")
    days                : Mapped[int]           = mapped_column(Integer, nullable=False, default=30)
    plan                : Mapped[str]           = mapped_column(String(20), nullable=False, default="main")   # main | advanced
    status              : Mapped[str]           = mapped_column(String(20), nullable=False, default="created")  # created | paid | failed | granted
    note                : Mapped[str|None]      = mapped_column(String(255), nullable=True)
    access_until        : Mapped[datetime|None] = mapped_column(DateTime, nullable=True)   # access end after this payment
    created_at          : Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    paid_at             : Mapped[datetime|None] = mapped_column(DateTime, nullable=True)


# ── Test planner (schedule PDFs / images per subscription plan) ───────────────

class TestPlan(Base):
    """A test schedule the admin uploads (PDF or image); students of the chosen plan see it."""
    __tablename__ = "test_plans"

    id          : Mapped[str]      = mapped_column(String(36), primary_key=True, default=new_uuid)
    title       : Mapped[str]      = mapped_column(String(200), nullable=False)
    note        : Mapped[str|None] = mapped_column(Text, nullable=True)
    audience    : Mapped[str]      = mapped_column(String(20), nullable=False, default="all")   # all | main | advanced
    file_name   : Mapped[str|None] = mapped_column(String(255), nullable=True)
    file_type   : Mapped[str|None] = mapped_column(String(100), nullable=True)
    file_data   : Mapped[str|None] = mapped_column(Text, nullable=True)      # base64 data URL (like solution PDFs)
    creator_id  : Mapped[str|None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at  : Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)


# ── Requests & feedback (students → admin) ───────────────────────────────────

class Feedback(Base):
    """A student's request (new test / topic) or feedback (on a test or the app), with the admin's status and reply."""
    __tablename__ = "feedback"

    id          : Mapped[str]           = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id     : Mapped[str]           = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    kind        : Mapped[str]           = mapped_column(String(20), nullable=False, default="app_feedback")  # test_request | test_feedback | app_feedback | bug | other
    quiz_id     : Mapped[str|None]      = mapped_column(String(36), ForeignKey("quizzes.id", ondelete="SET NULL"), nullable=True, index=True)
    quiz_title  : Mapped[str|None]      = mapped_column(String(255), nullable=True)   # kept if the test is deleted later
    rating      : Mapped[int|None]      = mapped_column(Integer, nullable=True)       # 1–5, optional
    message     : Mapped[str]           = mapped_column(Text, nullable=False)
    status      : Mapped[str]           = mapped_column(String(20), nullable=False, default="new", index=True)  # new | seen | planned | done
    admin_reply : Mapped[str|None]      = mapped_column(Text, nullable=True)
    replied_at  : Mapped[datetime|None] = mapped_column(DateTime, nullable=True)
    created_at  : Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at  : Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
