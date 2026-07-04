import os
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.celery_app import celery_app
from app.config import get_settings
from app.core.exceptions import FileTooLargeError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.repositories.job_repository import JobRepository
from app.repositories.summary_repository import SummaryRepository
from app.schemas.job import JobListItem, JobListResponse, JobStatusResponse, JobUploadResponse, SummaryOut
from app.services.csv_ingestion import parse_and_validate_csv

router = APIRouter()
logger = get_logger(__name__)


@router.post("/upload", response_model=JobUploadResponse, status_code=202)
async def upload_csv(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """Upload a CSV file for async processing. Returns job_id immediately."""
    settings = get_settings()

    # ── Validate file extension ───────────────────────────────
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise ValidationError("Only .csv files are accepted.")

    # ── Read and validate size ────────────────────────────────
    file_bytes = await file.read()
    if len(file_bytes) > settings.max_upload_bytes:
        raise FileTooLargeError(settings.MAX_UPLOAD_MB)

    # ── Parse CSV to validate structure and get row count ─────
    raw_rows = parse_and_validate_csv(file_bytes, file.filename)

    # ── Persist file to disk ──────────────────────────────────
    job_id = uuid.uuid4()
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    file_path = os.path.join(settings.UPLOAD_DIR, f"{job_id}.csv")
    with open(file_path, "wb") as f:
        f.write(file_bytes)

    # ── Create Job record ─────────────────────────────────────
    job_repo = JobRepository(db)
    job = await job_repo.create(
        filename=file.filename,
        file_path=file_path,
        row_count_raw=len(raw_rows),
    )

    # ── Enqueue Celery task ───────────────────────────────────
    celery_app.send_task("process_job", args=[str(job.id)])
    logger.info("job_enqueued", job_id=str(job.id), filename=file.filename, rows=len(raw_rows))

    return JobUploadResponse(
        job_id=job.id,
        status=job.status,
        filename=job.filename,
        row_count_raw=job.row_count_raw,
    )


@router.get("", response_model=JobListResponse)
async def list_jobs(
    status: Optional[str] = Query(None, description="Filter by status: pending, processing, completed, failed"),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """List all jobs, optionally filtered by status."""
    valid_statuses = {"pending", "processing", "completed", "failed"}
    if status and status not in valid_statuses:
        raise ValidationError(f"Invalid status. Must be one of: {', '.join(sorted(valid_statuses))}")

    job_repo = JobRepository(db)
    jobs = await job_repo.list_all(status=status, offset=offset, limit=limit)

    items = [
        JobListItem(
            job_id=j.id,
            filename=j.filename,
            status=j.status,
            row_count_raw=j.row_count_raw,
            created_at=j.created_at,
        )
        for j in jobs
    ]
    return JobListResponse(jobs=items, total=len(items), offset=offset, limit=limit)


@router.get("/{job_id}/status", response_model=JobStatusResponse)
async def get_job_status(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get the current status of a job. Includes summary if completed."""
    job_repo = JobRepository(db)
    summary_repo = SummaryRepository(db)

    job = await job_repo.get_by_id(job_id)
    if not job:
        raise NotFoundError("Job", str(job_id))

    summary_out = None
    if job.status == "completed":
        summary = await summary_repo.get_by_job(job_id)
        if summary:
            summary_out = SummaryOut(
                total_spend_inr=float(summary.total_spend_inr) if summary.total_spend_inr else None,
                total_spend_usd=float(summary.total_spend_usd) if summary.total_spend_usd else None,
                top_merchants=summary.top_merchants,
                anomaly_count=summary.anomaly_count,
                narrative=summary.narrative,
                risk_level=summary.risk_level,
                llm_failed=summary.llm_failed,
            )

    return JobStatusResponse(
        job_id=job.id,
        status=job.status,
        filename=job.filename,
        row_count_raw=job.row_count_raw,
        row_count_clean=job.row_count_clean,
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
        error_message=job.error_message,
        summary=summary_out,
    )
