from pydantic import BaseModel, Field, field_validator, model_validator
from datetime import datetime
from typing import Optional, List, Any
from decimal import Decimal
from models.all_models import QuizStatus, ContentType
import re as _re

# PDF text layers can hold control characters (e.g. NUL from maths fonts); Postgres rejects NUL in text.
_CTRL_RE = _re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(v):
    if isinstance(v, str):
        return _CTRL_RE.sub("", v)
    if isinstance(v, list):
        return [clean_text(x) for x in v]
    return v


class _CleanModel(BaseModel):
    """Strips control characters from every string field before validation."""

    @model_validator(mode="before")
    @classmethod
    def _strip_control_chars(cls, data):
        if isinstance(data, dict):
            return {k: clean_text(v) for k, v in data.items()}
        return data


class OptionCreate(_CleanModel):
    order_index: int
    text: str = ""
    image: Optional[str] = None
    content_type: ContentType = ContentType.text


class OptionOut(BaseModel):
    id: str
    order_index: int
    text: str
    image: Optional[str] = None
    content_type: ContentType

    model_config = {"from_attributes": True}


class QuestionCreate(_CleanModel):
    order_index: int = 0
    section: str = "General"
    subject: Optional[str] = None
    chapter: Optional[str] = None
    chapter_source: Optional[str] = None
    chapter_confidence: Optional[float] = None
    tag_text: Optional[str] = None
    text: str = ""
    question_image: Optional[str] = None
    content_type: ContentType = ContentType.text
    correct_answer: Optional[int] = None
    raw_answer: Optional[str] = None
    match_data: Optional[str] = None
    question_type: str = "single_correct"
    explanation: Optional[str] = None
    explanation_image: Optional[str] = None   # worked solution as a picture (from the solution PDF)
    marks: float = 1.0
    positive_marks: Optional[float] = None
    negative_marks: Optional[float] = None
    diagram: Optional[str] = None
    options: List[OptionCreate] = []


class QuestionOut(BaseModel):
    id: str
    order_index: int
    section: str
    subject: Optional[str] = None
    chapter: Optional[str] = None
    chapter_source: Optional[str] = None
    chapter_confidence: Optional[float] = None
    text: str
    question_image: Optional[str] = None
    content_type: ContentType
    correct_answer: Optional[int] = None
    raw_answer: Optional[str] = None
    match_data: Optional[str] = None
    question_type: str = "single_correct"
    explanation: Optional[str] = None
    explanation_image: Optional[str] = None
    marks: float
    positive_marks: float = 1.0
    negative_marks: float = 0.0
    diagram: Optional[str] = None
    options: List[OptionOut] = []
    created_at: datetime

    model_config = {"from_attributes": True}


# Test categories (decide which subscription plan unlocks a test)
QUIZ_CATEGORIES = ("jee_main", "jee_advanced", "part_syllabus", "formula")
# Who sees a test: every student, or only students on one plan
AUDIENCES = ("all", "main", "advanced")


class QuizCreate(_CleanModel):
    title: str = Field(min_length=2, max_length=500)
    description: Optional[str] = None
    instructions: Optional[str] = None
    solution_pdf: Optional[str] = None
    solution_pdf_name: Optional[str] = None
    availability_start: Optional[datetime] = None
    availability_end: Optional[datetime] = None
    time_per_q_sec: int = Field(default=300, ge=10, le=3600)
    total_duration_minutes: Optional[float] = None
    is_public: bool = False
    tags: Optional[List[str]] = None
    subject: Optional[str] = None
    difficulty: Optional[str] = None
    category: str = "jee_main"
    audience: str = "all"
    questions: List[QuestionCreate] = []

    @field_validator("audience")
    @classmethod
    def validate_audience(cls, v: str) -> str:
        if v not in AUDIENCES:
            raise ValueError("audience must be all, main or advanced")
        return v

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: str) -> str:
        if v not in QUIZ_CATEGORIES:
            raise ValueError(f"category must be one of {', '.join(QUIZ_CATEGORIES)}")
        return v

    @field_validator("total_duration_minutes")
    @classmethod
    def validate_total_duration(cls, v: Optional[float]) -> Optional[float]:
        if v is None:
            return None
        if v <= 0:
            raise ValueError("Total quiz duration must be greater than 0")
        dec = Decimal(str(v))
        if dec.as_tuple().exponent < -2:
            raise ValueError("Total quiz duration cannot have more than 2 decimal places")
        return float(round(dec, 2))


class QuizUpdate(_CleanModel):
    title: Optional[str] = None
    description: Optional[str] = None
    instructions: Optional[str] = None
    solution_pdf: Optional[str] = None
    solution_pdf_name: Optional[str] = None
    availability_start: Optional[datetime] = None
    availability_end: Optional[datetime] = None
    time_per_q_sec: Optional[int] = None
    total_duration_minutes: Optional[float] = None
    status: Optional[QuizStatus] = None
    is_public: Optional[bool] = None
    tags: Optional[List[str]] = None
    subject: Optional[str] = None
    difficulty: Optional[str] = None
    category: Optional[str] = None
    audience: Optional[str] = None
    is_free: Optional[bool] = None

    @field_validator("audience")
    @classmethod
    def validate_audience(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in AUDIENCES:
            raise ValueError("audience must be all, main or advanced")
        return v

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in QUIZ_CATEGORIES:
            raise ValueError(f"category must be one of {', '.join(QUIZ_CATEGORIES)}")
        return v

    @field_validator("total_duration_minutes")
    @classmethod
    def validate_total_duration(cls, v: Optional[float]) -> Optional[float]:
        if v is None:
            return None
        if v <= 0:
            raise ValueError("Total quiz duration must be greater than 0")
        dec = Decimal(str(v))
        if dec.as_tuple().exponent < -2:
            raise ValueError("Total quiz duration cannot have more than 2 decimal places")
        return float(round(dec, 2))


class QuizAvailabilityUpdate(BaseModel):
    availability_start: Optional[datetime] = None
    availability_end: Optional[datetime] = None


class QuizOut(BaseModel):
    id: str
    title: str
    description: Optional[str] = None
    instructions: Optional[str] = None
    has_solution_pdf: bool = False   # the PDF itself is only served by GET /quizzes/{id}/solution-pdf
    solution_pdf_name: Optional[str] = None
    availability_start: Optional[datetime] = None
    availability_end: Optional[datetime] = None
    status: QuizStatus
    time_per_q_sec: int
    total_duration_minutes: Optional[float] = None
    time_per_question_min: Optional[float] = None
    total_marks: float
    is_public: bool
    tags: Optional[List[str]] = None
    subject: Optional[str] = None
    difficulty: Optional[str] = None
    category: str = "jee_main"
    audience: str = "all"
    is_free: bool = False
    locked: Optional[bool] = None
    paper_group: Optional[str] = None
    paper_no: Optional[int] = None
    creator_id: str
    created_at: datetime
    updated_at: datetime
    questions: List[QuestionOut] = []

    model_config = {"from_attributes": True}

    @model_validator(mode="after")
    def resolve_durations(self):
        questions = getattr(self, "questions", None) or []
        total_q = len(questions) if questions else getattr(self, "question_count", 1) or 1
        if self.total_duration_minutes is not None:
            self.total_duration_minutes = round(float(self.total_duration_minutes), 2)
        else:
            self.total_duration_minutes = round(((self.time_per_q_sec or 300) * total_q) / 60.0, 2)

        if self.time_per_question_min is not None:
            self.time_per_question_min = round(float(self.time_per_question_min), 2)
        else:
            self.time_per_question_min = round(self.total_duration_minutes / total_q, 2)
        return self


class QuestionStudentOut(BaseModel):
    """
    Same as QuestionOut but WITHOUT correct_answer / explanation.
    Used for any endpoint a student can call before they have submitted
    the quiz, so the answer key can never be fetched ahead of time.
    """
    id: str
    order_index: int
    section: str
    subject: Optional[str] = None
    text: str
    question_image: Optional[str] = None
    content_type: ContentType
    question_type: str = "single_correct"
    match_data: Optional[str] = None
    marks: float
    positive_marks: float = 1.0
    negative_marks: float = 0.0
    diagram: Optional[str] = None
    options: List[OptionOut] = []
    created_at: datetime

    model_config = {"from_attributes": True}


class QuizStudentOut(BaseModel):
    """Student-safe quiz payload — see QuestionStudentOut."""
    id: str
    title: str
    description: Optional[str] = None
    instructions: Optional[str] = None
    has_solution_pdf: bool = False   # the PDF itself is only served by GET /quizzes/{id}/solution-pdf
    solution_pdf_name: Optional[str] = None
    category: str = "jee_main"   # sets the subject order on the test screen
    availability_start: Optional[datetime] = None
    availability_end: Optional[datetime] = None
    status: QuizStatus
    time_per_q_sec: int
    total_duration_minutes: Optional[float] = None
    time_per_question_min: Optional[float] = None
    total_marks: float
    is_public: bool
    tags: Optional[List[str]] = None
    subject: Optional[str] = None
    difficulty: Optional[str] = None
    creator_id: str
    created_at: datetime
    updated_at: datetime
    questions: List[QuestionStudentOut] = []

    model_config = {"from_attributes": True}

    @model_validator(mode="after")
    def resolve_durations(self):
        questions = getattr(self, "questions", None) or []
        total_q = len(questions) if questions else getattr(self, "question_count", 1) or 1
        if self.total_duration_minutes is not None:
            self.total_duration_minutes = round(float(self.total_duration_minutes), 2)
        else:
            self.total_duration_minutes = round(((self.time_per_q_sec or 300) * total_q) / 60.0, 2)

        if self.time_per_question_min is not None:
            self.time_per_question_min = round(float(self.time_per_question_min), 2)
        else:
            self.time_per_question_min = round(self.total_duration_minutes / total_q, 2)
        return self


class QuizListOut(BaseModel):
    id: str
    title: str
    description: Optional[str] = None
    instructions: Optional[str] = None
    solution_pdf: Optional[str] = None
    solution_pdf_name: Optional[str] = None
    status: QuizStatus
    time_per_q_sec: int
    total_duration_minutes: Optional[float] = None
    time_per_question_min: Optional[float] = None
    total_marks: float
    subject: Optional[str] = None
    difficulty: Optional[str] = None
    question_count: int = 0
    created_at: datetime

    model_config = {"from_attributes": True}

    @model_validator(mode="after")
    def resolve_durations(self):
        total_q = getattr(self, "question_count", 1) or 1
        if self.total_duration_minutes is not None:
            self.total_duration_minutes = round(float(self.total_duration_minutes), 2)
        else:
            self.total_duration_minutes = round(((self.time_per_q_sec or 300) * total_q) / 60.0, 2)

        if self.time_per_question_min is not None:
            self.time_per_question_min = round(float(self.time_per_question_min), 2)
        else:
            self.time_per_question_min = round(self.total_duration_minutes / total_q, 2)
        return self


class QuizSectionSummary(BaseModel):
    name: str
    subject: Optional[str] = None
    count: int = 0


class QuizSummaryOut(BaseModel):
    """Lightweight quiz card for lists — no questions, images or PDFs."""
    id: str
    title: str
    description: Optional[str] = None
    instructions: Optional[str] = None
    status: QuizStatus
    time_per_q_sec: int
    total_duration_minutes: Optional[float] = None
    time_per_question_min: Optional[float] = None
    total_marks: float
    is_public: bool = False
    tags: Optional[List[str]] = None
    subject: Optional[str] = None
    difficulty: Optional[str] = None
    category: str = "jee_main"
    audience: str = "all"
    is_free: bool = False
    locked: Optional[bool] = None
    paper_group: Optional[str] = None
    paper_no: Optional[int] = None
    availability_start: Optional[datetime] = None
    availability_end: Optional[datetime] = None
    creator_id: str
    created_at: datetime
    updated_at: datetime
    question_count: int = 0
    untagged_count: int = 0
    missing_key_count: int = 0
    solution_count: int = 0
    sections: List[QuizSectionSummary] = []
    subjects: List[str] = []
    positive_marks: Optional[float] = None
    negative_marks: Optional[float] = None
    has_solution_pdf: bool = False
    solution_pdf_name: Optional[str] = None
    in_progress: bool = False   # this student has an unfinished attempt (resume, even on a new device)


# ── Bulk Import Schemas ────────────────────────────────────────────────────────

class BulkImportOptionItem(_CleanModel):
    order_index: int
    label: str = "" # "A", "B", "C", "D"
    text: str = ""
    image: Optional[str] = None # base64 data URL if cropped


class BulkImportQuestionItem(_CleanModel):
    question_number: int
    question_type: str = "single_correct" # "single_correct" | "multi_correct" | "numerical" | "assertion_reason" | "match_column"
    section: str = "General"
    subject: Optional[str] = None
    topic: Optional[str] = None
    chapter: Optional[str] = None
    chapter_source: Optional[str] = None
    text: str = ""
    tag_text: Optional[str] = None # plain reading-order text, for chapter tagging when the statement is an image
    statement_is_image: bool = False # statement (maths / tables) is shown as a crop of the PDF
    question_image: Optional[str] = None # base64 data URL of diagram or statement
    diagram: Optional[str] = None
    explanation_image: Optional[str] = None # worked solution under a "Solution" heading, as a picture
    match_data: Optional[str] = None # JSON string storing structured columns: { column_1, column_2 }
    options: List[BulkImportOptionItem] = []
    correct_answer: Optional[int] = None # 0-based option index
    raw_answer: Optional[str] = None # e.g. "C" or "A, C" or "45"
    correct_options: Optional[List[str]] = None # e.g. ["A", "B", "C"]
    positive_marks: float = 4.0
    negative_marks: float = 1.0
    source_page: int = 1
    source_pages: List[int] = []
    source_image: Optional[str] = None # 150 DPI page crop preview for side-by-side verification
    confidence: float = 1.0
    needs_review: bool = False
    review_status: str = "verified" # "verified" | "needs_review" | "missing_diagram" | "missing_option" | "answer_unverified"
    review_notes: List[str] = []


class BulkImportAnalyzeResponse(BaseModel):
    filename: str
    total_questions: int
    ready_count: int
    needs_review_count: int
    questions: List[BulkImportQuestionItem]
    detected_sections: List[str] = []   # e.g. "Physics – Section B (Numerical)", read from the paper's banners


class BulkImportConfirmRequest(BaseModel):
    questions: List[QuestionCreate]



# ── Chapter tagging schemas ───────────────────────────────────────────────────

class ChapterSuggestItem(BaseModel):
    key: str                      # caller-defined id (question id or import index)
    text: str = ""
    subject: Optional[str] = None
    image: Optional[str] = None   # statement picture (data URL or http) when there is no text


class ChapterSuggestRequest(BaseModel):
    items: List[ChapterSuggestItem] = Field(default_factory=list, max_length=60)  # keep image batches small (≈10)
    use_ai: bool = True


class ChapterSuggestion(BaseModel):
    key: str
    subject: Optional[str] = None
    chapter: Optional[str] = None
    source: Optional[str] = None
    confidence: float = 0.0
    read_text: Optional[str] = None  # text the AI read from the picture (save it as tag_text)
    read_error: Optional[str] = None  # why a picture could not be read (shown to the admin)


class QuestionChapterUpdate(BaseModel):
    question_id: str
    subject: Optional[str] = None
    chapter: Optional[str] = None


class QuestionChapterBulkUpdate(BaseModel):
    updates: List[QuestionChapterUpdate]



class AnswerKeyUpdate(BaseModel):
    question_id: str
    correct_answer: Optional[int] = None     # single correct / assertion-reason / match the column
    raw_answer: Optional[str] = None         # numerical value, or letters for multi-correct ("A, C")


class AnswerKeyBulkUpdate(BaseModel):
    updates: List[AnswerKeyUpdate]
