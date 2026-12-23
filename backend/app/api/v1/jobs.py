"""Job requisition CRUD endpoints with automatic requirements extraction."""

from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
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
from app.worker.tasks import process_batch_ingestion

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


@router.post(
    "", response_model=JobResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False
)
@router.post("/", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
async def create_job(
    payload: JobCreateRequest,
    current_user: Editor,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> JobResponse:
    """Create job requisition, extract structured requirements, and initialize scoring weights."""
    default_weights = {
        "skills": 0.40,
        "experience": 0.30,
        "education": 0.15,
        "semantic": 0.15,
    }
    weights = payload.weights or default_weights

    job = Job(
        user_id=current_user.id,
        title=payload.title,
        department=payload.department,
        raw_text=payload.raw_text,
        weights_json=weights,
        status="active",
    )
    job.requirements_json = _requirements(job, payload.requirements)
    db.add(job)
    await db.flush()

    audit = AuditLog(
        user_id=current_user.id,
        action="create_job",
        target_type="job",
        target_id=job.id,
        details_json={"title": job.title, "department": job.department},
    )
    db.add(audit)
    await db.commit()
    await db.refresh(job)

    cnt_res = await db.execute(
        select(func.count(Evaluation.id)).where(
            Evaluation.job_id == job.id, Evaluation.user_id == current_user.id
        )
    )
    cnt = cnt_res.scalar() or 0
    resp = JobResponse.model_validate(job)
    resp.applicants_count = cnt
    return resp


@router.get("", response_model=list[JobResponse], include_in_schema=False)
@router.get("/", response_model=list[JobResponse])
async def list_jobs(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: str | None = Query(None, alias="status", description="Filter by job status"),
) -> list[JobResponse]:
    """Retrieve all job requisitions owned by authenticated user."""
    query = select(Job).where(Job.user_id == current_user.id)
    if status_filter:
        query = query.where(Job.status == status_filter)
    query = query.order_by(Job.created_at.desc())

    result = await db.execute(query)
    jobs = result.scalars().all()

    # Query candidate evaluation counts per job
    eval_counts_query = (
        select(Evaluation.job_id, func.count(Evaluation.id).label("eval_count"))
        .where(Evaluation.user_id == current_user.id)
        .group_by(Evaluation.job_id)
    )
    eval_res = await db.execute(eval_counts_query)
    eval_map = dict(eval_res.all())

    # Fallback to resume counts if evaluations in progress
    resume_counts_query = (
        select(Resume.job_id, func.count(Resume.id).label("res_count"))
        .where(Resume.user_id == current_user.id)
        .group_by(Resume.job_id)
    )
    res_res = await db.execute(resume_counts_query)
    resume_map = dict(res_res.all())

    responses: list[JobResponse] = []
    for j in jobs:
        cnt = eval_map.get(j.id) or resume_map.get(j.id, 0)
        resp = JobResponse.model_validate(j)
        resp.applicants_count = cnt
        responses.append(resp)
    return responses


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> JobResponse:
    """Fetch single job requisition details. Cross-user access returns 404."""
    result = await db.execute(select(Job).where(Job.id == job_id, Job.user_id == current_user.id))
    job = result.scalar_one_or_none()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job requisition '{job_id}' not found",
        )
    cnt_res = await db.execute(
        select(func.count(Evaluation.id)).where(
            Evaluation.job_id == job.id, Evaluation.user_id == current_user.id
        )
    )
    cnt = cnt_res.scalar() or 0
    if cnt == 0:
        res_cnt = await db.execute(
            select(func.count(Resume.id)).where(
                Resume.job_id == job.id, Resume.user_id == current_user.id
            )
        )
        cnt = res_cnt.scalar() or 0

    resp = JobResponse.model_validate(job)
    resp.applicants_count = cnt
    return resp


@router.put("/{job_id}", response_model=JobResponse)
async def update_job(
    job_id: str,
    payload: JobUpdateRequest,
    current_user: Editor,
    db: Annotated[AsyncSession, Depends(get_db)],
    background_tasks: BackgroundTasks,
) -> JobResponse:
    """Update a job. Candidates are checked again when what it asks for has changed."""
    result = await db.execute(select(Job).where(Job.id == job_id, Job.user_id == current_user.id))
    job = result.scalar_one_or_none()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job requisition '{job_id}' not found",
        )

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

    audit = AuditLog(
        user_id=current_user.id,
        action="update_job",
        target_type="job",
        target_id=job.id,
        details_json={"updated_fields": list(payload.model_dump(exclude_unset=True).keys())},
    )
    db.add(audit)
    await db.commit()
    await db.refresh(job)

    cnt_res = await db.execute(
        select(func.count(Evaluation.id)).where(
            Evaluation.job_id == job.id, Evaluation.user_id == current_user.id
        )
    )
    cnt = cnt_res.scalar() or 0
    if cnt and before != asked_for(job):
        task = BackgroundTask(
            user_id=current_user.id,
            task_type="batch_ingestion",
            status="pending",
            total=cnt,
            payload_json={"job_id": job.id},
            result_json={},
        )
        db.add(task)
        await db.commit()
        background_tasks.add_task(process_batch_ingestion, task.id)
    resp = JobResponse.model_validate(job)
    resp.applicants_count = cnt
    return resp


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_job(
    job_id: str,
    current_user: Editor,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Delete a job with every candidate, file and draft in it. Cross-user access returns 404."""
    result = await db.execute(select(Job).where(Job.id == job_id, Job.user_id == current_user.id))
    job = result.scalar_one_or_none()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job requisition '{job_id}' not found",
        )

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
