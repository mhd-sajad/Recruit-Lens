"""Job requisition CRUD endpoints with automatic requirements extraction."""

from collections.abc import Sequence
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas import (
    JobCreateRequest,
    JobExtractRequirementsRequest,
    JobExtractRequirementsResponse,
    JobResponse,
    JobUpdateRequest,
    RequirementsEdit,
)
from app.auth.dependencies import Editor, get_current_user
from app.core.jd_requirements import (
    EDUCATION_NAMES,
    JobRequirements,
    extract_job_requirements,
)
from app.core.privacy import erase_resumes
from app.core.screening import asked_for
from app.db.models import AuditLog, BackgroundTask, Evaluation, Job, Resume, User
from app.db.session import get_db
from app.worker.tasks import queue_screening

router = APIRouter(prefix="/jobs", tags=["Jobs"])


def _requirements(job: Job, edit: RequirementsEdit | None) -> dict[str, Any]:
    """The recruiter's own list when there is one, otherwise what the reader finds in the text."""
    if edit is None:
        return extract_job_requirements(job.raw_text, title=job.title).model_dump()
    return JobRequirements(
        title=job.title,
        min_education_name=EDUCATION_NAMES.get(edit.min_education_rank),
        edited_by_recruiter=True,
        **edit.model_dump(),
    ).model_dump()


@router.post("/extract-requirements", response_model=JobExtractRequirementsResponse)
async def extract_requirements_endpoint(
    payload: JobExtractRequirementsRequest,
    current_user: Annotated[User, Depends(get_current_user)],
) -> JobExtractRequirementsResponse:
    """Extract structured skills, experience, and education requirements from raw JD text in real time."""
    extracted_reqs = extract_job_requirements(payload.raw_text)
    must = extracted_reqs.must_have_skills
    nice = extracted_reqs.nice_to_have_skills

    suggested: dict[str, float] = {}
    if must:
        total_must = len(must)
        base_int = 100 // total_must
        remainder = 100 % total_must
        for idx, skill in enumerate(must):
            suggested[skill] = float(base_int + (1 if idx < remainder else 0))
    else:
        suggested = {"Core Requirements": 100.0}

    return JobExtractRequirementsResponse(
        must_have_skills=must,
        nice_to_have_skills=nice,
        min_years_experience=extracted_reqs.min_years_experience,
        min_education_rank=extracted_reqs.min_education_rank,
        min_education_name=extracted_reqs.min_education_name,
        suggested_weights=suggested,
    )


async def _get_job(db: AsyncSession, user: User, job_id: str) -> Job:
    """The user's own job, or 404 (also for one that belongs to somebody else)."""
    job = await db.scalar(select(Job).where(Job.id == job_id, Job.user_id == user.id))
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return job


async def _responses(db: AsyncSession, user: User, jobs: Sequence[Job]) -> list[JobResponse]:
    """Jobs with their numbers."""
    out = {j.id: JobResponse.model_validate(j) for j in jobs}
    resumes = await db.execute(
        select(Resume.job_id, Resume.status, func.count())
        .where(Resume.user_id == user.id, Resume.job_id.in_(out))
        .group_by(Resume.job_id, Resume.status)
    )
    for job_id, state, count in resumes:
        out[job_id].applicants_count += count
        if state == "error":
            out[job_id].unreadable_count = count
    results = await db.execute(
        select(Evaluation.job_id, Evaluation.tier, Evaluation.stage, func.count())
        .where(Evaluation.user_id == user.id, Evaluation.job_id.in_(out))
        .group_by(Evaluation.job_id, Evaluation.tier, Evaluation.stage)
    )
    for job_id, tier, stage, count in results:
        for counts, key in ((out[job_id].result_counts, tier), (out[job_id].stage_counts, stage)):
            counts[key] = counts.get(key, 0) + count
    running = await db.scalars(
        select(BackgroundTask).where(
            BackgroundTask.user_id == user.id, BackgroundTask.status.in_(["pending", "processing"])
        )
    )
    for task in running:
        job = out.get(task.payload_json.get("job_id", ""))
        if job:
            job.active_task_id = task.id
    return list(out.values())


@router.post(
    "", response_model=JobResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False
)
@router.post("/", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
async def create_job(
    payload: JobCreateRequest,
    current_user: Editor,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> JobResponse:
    """Create a job. What it asks for is read from the text unless the recruiter confirmed it."""
    job = Job(
        user_id=current_user.id,
        title=payload.title,
        department=payload.department,
        raw_text=payload.raw_text,
        weights_json=payload.weights or {},
        status="active",
    )
    job.requirements_json = _requirements(job, payload.requirements)
    db.add(job)
    await db.flush()
    db.add(
        AuditLog(
            user_id=current_user.id,
            action="create_job",
            target_type="job",
            target_id=job.id,
            details_json={"title": job.title, "department": job.department},
        )
    )
    await db.commit()
    return (await _responses(db, current_user, [job]))[0]


@router.get("", response_model=list[JobResponse], include_in_schema=False)
@router.get("/", response_model=list[JobResponse])
async def list_jobs(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: str | None = Query(None, alias="status", description="Filter by job status"),
) -> list[JobResponse]:
    """The user's jobs, newest first."""
    query = select(Job).where(Job.user_id == current_user.id).order_by(Job.created_at.desc())
    if status_filter:
        query = query.where(Job.status == status_filter)
    return await _responses(db, current_user, (await db.scalars(query)).all())


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> JobResponse:
    job = await _get_job(db, current_user, job_id)
    return (await _responses(db, current_user, [job]))[0]


@router.post("/{job_id}/screen", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
async def screen_job(
    job_id: str, current_user: Editor, db: Annotated[AsyncSession, Depends(get_db)]
) -> JobResponse:
    """Check resumes that have no result yet, or whose result is out of date."""
    job = await _get_job(db, current_user, job_id)
    await queue_screening(db, job)
    await db.commit()
    return (await _responses(db, current_user, [job]))[0]


@router.put("/{job_id}", response_model=JobResponse)
async def update_job(
    job_id: str,
    payload: JobUpdateRequest,
    current_user: Editor,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> JobResponse:
    """Update a job. Candidates are checked again when what it asks for has changed."""
    job = await _get_job(db, current_user, job_id)
    before = asked_for(job)
    if payload.title is not None:
        job.title = payload.title
    if payload.department is not None:
        job.department = payload.department
    if payload.raw_text is not None:
        job.raw_text = payload.raw_text
    # New text never replaces a list the recruiter has corrected.
    if payload.requirements is not None or (
        payload.raw_text is not None and not job.requirements_json.get("edited_by_recruiter")
    ):
        job.requirements_json = _requirements(job, payload.requirements)
    elif payload.title is not None:
        job.requirements_json = {**job.requirements_json, "title": job.title}
    if payload.weights is not None:
        job.weights_json = payload.weights
    if payload.status is not None:
        job.status = payload.status

    db.add(
        AuditLog(
            user_id=current_user.id,
            action="update_job",
            target_type="job",
            target_id=job.id,
            details_json={"updated_fields": list(payload.model_dump(exclude_unset=True).keys())},
        )
    )
    has_resumes = await db.scalar(select(Resume.id).where(Resume.job_id == job.id).limit(1))
    if has_resumes and before != asked_for(job):
        await queue_screening(db, job)
    await db.commit()
    await db.refresh(job)
    return (await _responses(db, current_user, [job]))[0]


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_job(
    job_id: str,
    current_user: Editor,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Delete a job with every candidate, file and draft in it. Cross-user access returns 404."""
    job = await _get_job(db, current_user, job_id)

    resume_ids = (await db.execute(select(Resume.id).where(Resume.job_id == job.id))).scalars()
    await erase_resumes(db, resume_ids.all())

    audit = AuditLog(
        user_id=current_user.id,
        action="delete_job",
        target_type="job",
        target_id=job.id,
        details_json={"deleted_title": job.title},
    )
    db.add(audit)
    # Read again: the candidates are gone, and deleting needs the job's remaining links.
    await db.refresh(job, ["resumes", "evaluations"])
    await db.delete(job)
    await db.commit()
