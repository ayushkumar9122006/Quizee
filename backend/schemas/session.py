from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional, List
from models.all_models import SessionStatus, AttemptStatus


class SessionOut(BaseModel):
    id: str
    quiz_id: str
    status: SessionStatus
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    created_at: datetime
    max_students: int

    model_config = {"from_attributes": True}


class AnswerSubmit(BaseModel):
    question_id: str
    selected_option: Optional[int] = None   # None = skipped
    marked_for_review: bool = False
    response_text: Optional[str] = None
    time_taken_sec: int = 0


class AttemptSubmit(BaseModel):
    answers: List[AnswerSubmit]
    time_taken_sec: int = 0


class LeaderboardEntryOut(BaseModel):
    rank: int
    student_id: Optional[str] = None
    student_name: str
    score: float
    total_marks: float
    accuracy: float
    time_taken_sec: int
    submitted_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class AttemptOut(BaseModel):
    id: str
    session_id: str
    student_id: str
    score: float
    total_marks: float
    accuracy: float = 0.0
    correct_count: int = 0
    incorrect_count: int = 0
    skipped_count: int = 0
    marked_count: int = 0
    total_questions: int = 0
    attempted_count: int = 0
    status: AttemptStatus
    started_at: datetime
    submitted_at: Optional[datetime] = None
    time_taken_sec: int
    rank: Optional[int] = None

    model_config = {"from_attributes": True}


class AnswerResultOut(BaseModel):
    """
    Per-question breakdown for one submitted attempt.
    This is the single source of truth for "was this correct" —
    it is only ever populated AFTER the backend has scored the
    attempt, so it can safely reveal correct_answer.
    """
    question_id: str
    selected_option: Optional[int] = None
    response_text: Optional[str] = None
    marked_for_review: bool = False
    correct_answer: Optional[int] = None
    raw_answer: Optional[str] = None
    is_correct: bool
    marks_awarded: float


class AttemptResultOut(AttemptOut):
    results: List[AnswerResultOut] = []


class StudentAttemptHistoryItemOut(BaseModel):
    id: str
    session_id: str
    student_id: str
    quiz_id: str
    quiz_title: str
    score: float
    total_marks: float
    percentage: float
    accuracy: float = 0.0
    correct_count: int = 0
    incorrect_count: int = 0
    skipped_count: int = 0
    marked_count: int = 0
    total_questions: int = 0
    attempted_count: int = 0
    total_participants: int = 0
    status: AttemptStatus
    auto: bool = False
    started_at: datetime
    submitted_at: Optional[datetime] = None
    date: str
    time_taken_sec: int
    rank: Optional[int] = None
    has_solution_pdf: bool = False
    solution_pdf_name: Optional[str] = None
    questions: List[dict] = []
    answers: dict = {}
    section_breakdown: List[dict] = []
    question_times: dict = {}


class SavedAnswerOut(BaseModel):
    question_id: str
    selected_option: Optional[int] = None
    response_text: Optional[str] = None
    marked_for_review: bool = False
    time_taken_sec: int = 0


class StartQuizResponse(BaseModel):
    session_id: str
    attempt_id: str
    quiz_id: str
    duration_sec: int
    started_at: datetime
    resumed: bool = False
    effective_deadline: Optional[datetime] = None
    # answers autosaved to the server (lets a student resume on another device)
    saved_answers: List[SavedAnswerOut] = []
    # tab-switch strikes already recorded on the server for this attempt
    tab_switches: int = 0


class StrikesIn(BaseModel):
    count: int = Field(ge=0, le=3)


class StrikesOut(BaseModel):
    tab_switches: int


class AutosaveOut(BaseModel):
    saved: int
    saved_at: datetime

