"""Resume upload, signed URL generation, and download endpoints."""

import hashlib
import hmac
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas import ResumeResponse
from app.auth.dependencies import Blind, Editor, get_current_user
from app.config import settings
from app.core.privacy import erase_resumes
from app.core.storage import get_storage_backend
from app.db.models import AuditLog, BackgroundTask, Job, Resume, User
from app.db.session import get_db
from app.worker.tasks import process_batch_ingestion

router = APIRouter(prefix="/resumes", tags=["Resumes"])

# Extension: media type, and the bytes every such file starts with.
FILE_TYPES = {
    ".pdf": ("application/pdf", b"%PDF"),
    ".docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        b"PK\x03\x04",
    ),
}


@router.post("/upload/{job_id}", status_code=status.HTTP_202_ACCEPTED)
async def upload_resumes(
    job_id: str,
    background_tasks: BackgroundTasks,
    current_user: Editor,
    db: Annotated[AsyncSession, Depends(get_db)],
    files: list[UploadFile] = File(...),
) -> dict[str, Any]:
    """Save PDF and Word resumes and queue them for screening. Files that cannot be used are listed."""
    # 1. Verify Job exists and belongs to current user (cross-user returns 404)
    job_res = await db.execute(select(Job).where(Job.id == job_id, Job.user_id == current_user.id))
    job = job_res.scalar_one_or_none()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job requisition '{job_id}' not found",
        )

    if len(files) > settings.MAX_BATCH_RESUMES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Batch size exceeds maximum limit of {settings.MAX_BATCH_RESUMES} resumes",
        )

    storage = get_storage_backend()
    resumes_created: list[Resume] = []
    skipped: list[dict[str, str]] = []
    known = set(await db.scalars(select(Resume.file_hash).where(Resume.job_id == job.id)))
    max_bytes = settings.MAX_UPLOAD_FILE_SIZE_MB * 1024 * 1024

    for upload_file in files:
        name = upload_file.filename or "unnamed file"
        extension = Path(name).suffix.lower()
        if extension not in FILE_TYPES:
            skipped.append({"filename": name, "reason": "Only PDF and Word (.docx) files work"})
            continue

        content = await upload_file.read(max_bytes + 1)
        if len(content) > max_bytes:
            limit = settings.MAX_UPLOAD_FILE_SIZE_MB
            skipped.append({"filename": name, "reason": f"Exceeds the maximum size of {limit} MB"})
            continue

        media_type, first_bytes = FILE_TYPES[extension]
        if not content.startswith(first_bytes):
            kind = "PDF" if extension == ".pdf" else "Word"
            skipped.append({"filename": name, "reason": f"Not a valid {kind} document"})
            continue

        file_hash = hashlib.sha256(content).hexdigest()
        if file_hash in known:
            skipped.append({"filename": name, "reason": "This file is already in this job"})
            continue
        known.add(file_hash)
        # The name in storage holds no personal details.
        file_key = f"{job_id}/{file_hash}{extension}"

        # Save to storage abstraction
        saved_key = await storage.save_file(file_key, content, content_type=media_type)

        resume = Resume(
            user_id=current_user.id,
            job_id=job.id,
            filename=name[:255],
            storage_path=saved_key,
            storage_backend=settings.STORAGE_BACKEND,
            file_hash=file_hash,
            status="pending",
        )
        db.add(resume)
        resumes_created.append(resume)

    if not resumes_created:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No resumes were added. "
            + " ".join(f"{s['filename']}: {s['reason']}." for s in skipped),
        )

    # Create background task tracker
    task = BackgroundTask(
        user_id=current_user.id,
        task_type="batch_ingestion",
        status="pending",
        progress=0,
        total=len(resumes_created),
        payload_json={"job_id": job.id, "resume_count": len(resumes_created)},
        result_json={},
    )
    db.add(task)
    await db.flush()

    audit = AuditLog(
        user_id=current_user.id,
        action="upload_resumes_batch",
        target_type="job",
        target_id=job.id,
        details_json={"task_id": task.id, "resume_count": len(resumes_created)},
    )
    db.add(audit)
    await db.commit()

    # Dispatch asynchronous background worker
    background_tasks.add_task(process_batch_ingestion, task.id)

    return {
        "message": f"Successfully queued {len(resumes_created)} resumes for ingestion and scoring",
        "task_id": task.id,
        "job_id": job.id,
        "resume_count": len(resumes_created),
        "skipped": skipped,
    }


@router.get("/job/{job_id}", response_model=list[ResumeResponse])
async def list_resumes_for_job(
    job_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    is_blind: Blind,
) -> list[ResumeResponse]:
    """Retrieve all uploaded resumes for a job requisition with signed download URLs."""
    # Cross-user returns 404
    job_res = await db.execute(select(Job).where(Job.id == job_id, Job.user_id == current_user.id))
    if job_res.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job requisition '{job_id}' not found",
        )

    res_query = (
        select(Resume)
        .where(Resume.job_id == job_id, Resume.user_id == current_user.id)
        .order_by(Resume.created_at.desc())
    )
    result = await db.execute(res_query)
    resumes = result.scalars().all()

    storage = get_storage_backend()
    responses: list[ResumeResponse] = []
    for r in resumes:
        signed_url = None
        # The original file shows the name, so blind review gets no link to it.
        if not is_blind:
            try:
                signed_url = await storage.get_signed_url(r.storage_path, expires_in_seconds=3600)
            except Exception:
                pass

        responses.append(
            ResumeResponse(
                id=r.id,
                job_id=r.job_id,
                filename=f"resume_{r.id[-4:]}" if is_blind else r.filename,
                file_hash=r.file_hash,
                status=r.status,
                storage_backend=r.storage_backend,
                signed_url=signed_url,
                warnings=(r.parse_result_json or {}).get("warnings", []),
                created_at=r.created_at,
            )
        )
    return responses


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resume(
    resume_id: str,
    current_user: Editor,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Erase a candidate by resume, including one that could not be read and has no evaluation."""
    resume = await db.scalar(
        select(Resume).where(Resume.id == resume_id, Resume.user_id == current_user.id)
    )
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found")
    db.add(
        AuditLog(
            user_id=current_user.id,
            action="hard_delete_candidate",
            target_type="resume",
            target_id=resume.id,
            details_json={"job_id": resume.job_id},
        )
    )
    await erase_resumes(db, [resume.id])
    await db.commit()


@router.get("/download/{file_path:path}")
async def download_resume_file(
    file_path: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    exp: int = Query(..., description="Signature expiration unix epoch"),
    sig: str = Query(..., description="HMAC-SHA256 signature"),
) -> Response:
    """Download resume using signed URL with HMAC verification."""
    # Check expiration
    now = int(datetime.now(UTC).timestamp())
    if now > exp:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Signed download URL expired"
        )

    # Verify HMAC
    signing_secret = settings.JWT_SECRET_KEY.encode("utf-8")
    expected_sig = hmac.new(
        signing_secret, f"{file_path}:{exp}".encode(), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Invalid signature for signed URL"
        )

    storage = get_storage_backend()
    try:
        content = await storage.get_file(file_path)
    except FileNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="File not found in storage"
        ) from None

    extension = Path(file_path).suffix.lower()
    media_type, _ = FILE_TYPES.get(extension, ("application/octet-stream", b""))
    name = await db.scalar(select(Resume.filename).where(Resume.storage_path == file_path).limit(1))
    how = "inline" if extension == ".pdf" else "attachment"
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f"{how}; filename*=UTF-8''{quote(name or 'resume')}"},
    )
