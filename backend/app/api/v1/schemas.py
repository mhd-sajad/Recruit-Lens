"""Pydantic API request and response schemas for REST endpoints."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.auth.schemas import EMAIL_PATTERN
from app.core.jd_requirements import JobRequirements
from app.core.scoring import Kind, RequirementResult, Screening, Status
from app.llm.writer import Question, Statement

Skill = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]

Weights = dict[str, Annotated[float, Field(ge=0, le=100)]]


class RequirementsEdit(BaseModel):
    """What the recruiter confirmed. When sent, this is scored instead of the reader's guess."""

    must_have_skills: list[Skill] = Field(default_factory=list, max_length=50)
    nice_to_have_skills: list[Skill] = Field(default_factory=list, max_length=50)
    min_years_experience: float = Field(default=0, ge=0, le=50)
    min_education_rank: int = Field(
        default=0, ge=0, le=4, description="0 none, 1 associate, 2 bachelor, 3 master, 4 doctorate"
    )


class JobCreateRequest(BaseModel):
    """Job requisition creation payload."""

    title: str = Field(min_length=2, max_length=255)
    department: str = Field(default="", max_length=100)
    raw_text: str = Field(min_length=20)
    weights: Weights | None = None
    requirements: RequirementsEdit | None = None


class JobExtractRequirementsRequest(BaseModel):
    """Payload to extract requirements from raw job description text."""

    raw_text: str = Field(min_length=10)


class JobExtractRequirementsResponse(BaseModel):
    """Extracted structured skills, experience, and education from a job description."""

    must_have_skills: list[str] = Field(default_factory=list)
    nice_to_have_skills: list[str] = Field(default_factory=list)
    min_years_experience: float | None = None
    min_education_rank: int = 0
    min_education_name: str | None = None
    suggested_weights: dict[str, float] = Field(default_factory=dict)


class JobUpdateRequest(BaseModel):
    """Job requisition update payload."""

    title: str | None = Field(default=None, min_length=2, max_length=255)
    department: str | None = Field(default=None, max_length=100)
    raw_text: str | None = Field(default=None, min_length=20)
    weights: Weights | None = None
    requirements: RequirementsEdit | None = None
    status: Literal["active", "closed"] | None = None


class JobResponse(BaseModel):
    """Job requisition response representation."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    title: str
    department: str
    raw_text: str
    requirements_json: JobRequirements
    weights_json: dict[str, float]
    status: str
    applicants_count: int = 0
    unreadable_count: int = 0
    result_counts: dict[str, int] = Field(default_factory=dict)
    stage_counts: dict[str, int] = Field(default_factory=dict)
    # Set while resumes are being checked.
    active_task_id: str | None = None
    created_at: datetime
    updated_at: datetime


class SkippedFile(BaseModel):
    filename: str
    reason: str


class UploadResponse(BaseModel):
    task_id: str
    resume_count: int
    skipped: list[SkippedFile]


class ResumeResponse(BaseModel):
    """Uploaded candidate resume representation."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    job_id: str
    filename: str
    file_hash: str
    status: str
    storage_backend: str
    signed_url: str | None = None
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime


class EvaluationSummaryResponse(BaseModel):
    """Compact candidate evaluation row for ranking table and drag-and-drop board."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    resume_id: str
    job_id: str
    candidate_filename: str
    total_score: float
    tier: str
    confidence: float
    stage: str
    explanation_type: str
    llm_generated: bool
    created_at: datetime
    candidate_name: str | None = None
    candidate_title: str | None = None
    years_experience: float | None = None
    must_have_coverage: str | None = None
    matched_skills: list[str] = Field(default_factory=list)
    missing_must_haves: list[str] = Field(default_factory=list)
    reason: str | None = None
    warnings: list[str] = Field(default_factory=list)
    next_stages: list[str] = Field(default_factory=list)


class PassageResponse(BaseModel):
    """A passage and its place in the saved resume text."""

    id: str
    section: str
    text: str
    start: int
    end: int


class HistoryEntry(BaseModel):
    """A stage move, or a note when both stages are the same."""

    from_stage: str
    to_stage: str
    notes: str
    created_at: datetime


class EvaluationDetailResponse(BaseModel):
    """Everything the candidate page shows. `screening` is empty for results from old versions."""

    id: str
    job_id: str
    job_title: str
    resume_id: str
    candidate_name: str
    candidate_title: str | None
    candidate_email: str | None
    candidate_phone: str | None
    total_score: float
    tier: str
    stage: str
    next_stages: list[str]
    screening: Screening | None
    summary: list[Statement]
    summary_source: str
    questions: list[Question]
    questions_source: str
    passages: list[PassageResponse]
    history: list[HistoryEntry]
    warnings: list[str]
    raw_text: str
    download_url: str | None
    created_at: datetime
    updated_at: datetime


class NoteRequest(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class WriteResponse(BaseModel):
    """Who wrote the text that is now saved."""

    source: Literal["llm", "template"]


class StageTransitionRequest(BaseModel):
    """Candidate stage workflow transition according to state machine."""

    to_stage: str = Field(
        pattern=r"^(shortlisted|interview_scheduled|interviewed|offer_extended|hired|held|rejected|declined|screened)$"
    )
    notes: str = Field(default="", max_length=2000)


class StageTransitionResponse(BaseModel):
    """Stage transition confirmation response."""

    id: str
    evaluation_id: str
    from_stage: str
    to_stage: str
    notes: str
    audit_log_id: str
    updated_at: datetime


class InterviewFeedbackCreate(BaseModel):
    """Post-interview structured scorecard submission."""

    interviewer_name: str = Field(min_length=2, max_length=255)
    overall_score: int = Field(ge=1, le=5)
    technical_rating: int = Field(default=3, ge=1, le=5)
    communication_rating: int = Field(default=3, ge=1, le=5)
    recommendation: Literal["hire", "no_hire", "strong_hire", "mixed"]
    strengths: str = Field(default="", max_length=3000)
    concerns: str = Field(default="", max_length=3000)
    notes: str = Field(default="", max_length=10000)


class InterviewFeedbackResponse(BaseModel):
    """Structured interview scorecard response."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    evaluation_id: str
    interviewer_name: str
    overall_score: int
    technical_rating: int
    communication_rating: int
    recommendation: str
    strengths: str
    concerns: str
    notes: str
    created_at: datetime


class EmailResponse(BaseModel):
    """An email to a candidate."""

    id: str
    evaluation_id: str
    job_id: str
    job_title: str
    candidate_name: str
    email_type: str
    recipient_email: str
    subject: str
    body: str
    status: str
    sent_at: datetime | None
    error_message: str | None
    created_at: datetime


class EmailCreateRequest(BaseModel):
    evaluation_id: str
    email_type: Literal["interview_invitation", "hold_update", "rejection"]


class EmailUpdateRequest(BaseModel):
    """A changed email has to be approved again."""

    recipient_email: str = Field(pattern=EMAIL_PATTERN, max_length=255)
    # One line, because a line break would let text become extra mail headers.
    subject: str = Field(min_length=1, max_length=255, pattern=r"^[^\r\n]+$")
    body: str = Field(min_length=1, max_length=20000)


class EmailSettingsResponse(BaseModel):
    """Whether this server can send, and from which address."""

    can_send: bool
    from_address: str
    daily_limit: int
    sent_today: int


class WhatIfRequest(BaseModel):
    """Other weights per kind of requirement, or other answers per requirement name."""

    group_weights: dict[Kind, Annotated[float, Field(ge=0, le=1)]] = Field(default_factory=dict)
    statuses: dict[str, Status] = Field(default_factory=dict)


class WhatIfResponse(BaseModel):
    """The score worked out again. Nothing is saved."""

    original_score: float
    new_score: float
    original_tier: str
    new_tier: str
    requirements: list[RequirementResult]


class AuditLogResponse(BaseModel):
    """Audit log event entry."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    user_id: str | None
    action: str
    target_type: str
    target_id: str
    details: dict[str, Any] = Field(validation_alias="details_json", serialization_alias="details")
    created_at: datetime


class BackgroundTaskResponse(BaseModel):
    """Asynchronous background task progress summary."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    task_type: str
    status: str
    progress: int
    total: int
    error_message: str | None
    result: dict[str, Any] = Field(validation_alias="result_json", serialization_alias="result")
    created_at: datetime
    updated_at: datetime


class UserSettingsResponse(BaseModel):
    """User UI and privacy preferences."""

    user_id: str
    email: str
    role: str
    blind_mode_enabled: bool = False
    dark_mode: bool = False
    export_anonymized: bool = False


class UserSettingsUpdate(BaseModel):
    """User settings update payload."""

    blind_mode_enabled: bool | None = None
    dark_mode: bool | None = None
    export_anonymized: bool | None = None


class CopilotQueryRequest(BaseModel):
    """A question about one candidate."""

    evaluation_id: str = Field(min_length=1, max_length=64)
    question: str = Field(min_length=3, max_length=500)


class CopilotCitation(BaseModel):
    id: str
    section: str
    text: str


class CopilotQueryResponse(BaseModel):
    """Checked statements, and the passages they came from. No passages means not found."""

    found: bool
    statements: list[Statement]
    citations: list[CopilotCitation]
    source: Literal["llm", "template"]
