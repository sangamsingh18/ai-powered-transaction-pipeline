import uuid
from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.repositories.job_repository import JobRepository
from app.repositories.summary_repository import SummaryRepository
from app.repositories.transaction_repository import TransactionRepository
from app.schemas.transaction import (
    AnomalyOut,
    JobResultsResponse,
    NarrativeSummaryOut,
    TransactionOut,
)

router = APIRouter()


@router.get("/{job_id}/results", response_model=JobResultsResponse)
async def get_job_results(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """
    Returns full structured results for a completed job.
    Returns 409 if job is not yet completed.
    Returns 404 if job does not exist.
    """
    job_repo = JobRepository(db)
    txn_repo = TransactionRepository(db)
    summary_repo = SummaryRepository(db)

    job = await job_repo.get_by_id(job_id)
    if not job:
        raise NotFoundError("Job", str(job_id))

    if job.status != "completed":
        raise ConflictError(
            f"Job is not yet completed. Current status: '{job.status}'. "
            "Poll /jobs/{job_id}/status to track progress."
        )

    transactions = await txn_repo.get_by_job(job_id)
    anomalies = [t for t in transactions if t.is_anomaly]
    summary = await summary_repo.get_by_job(job_id)

    # Category breakdown
    category_breakdown = dict(
        Counter(t.llm_category or t.category for t in transactions)
    )

    txn_out = [TransactionOut.model_validate(t) for t in transactions]
    anom_out = [AnomalyOut.model_validate(t) for t in anomalies]

    narrative_out = None
    if summary:
        narrative_out = NarrativeSummaryOut(
            total_spend_inr=float(summary.total_spend_inr) if summary.total_spend_inr else None,
            total_spend_usd=float(summary.total_spend_usd) if summary.total_spend_usd else None,
            top_merchants=summary.top_merchants,
            anomaly_count=summary.anomaly_count,
            narrative=summary.narrative,
            risk_level=summary.risk_level,
            llm_failed=summary.llm_failed,
        )

    return JobResultsResponse(
        job_id=job.id,
        status=job.status,
        row_count_raw=job.row_count_raw,
        row_count_clean=job.row_count_clean,
        transactions=txn_out,
        anomalies=anom_out,
        category_breakdown=category_breakdown,
        narrative_summary=narrative_out,
    )
