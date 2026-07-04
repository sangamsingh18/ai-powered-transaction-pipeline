from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel


class JobUploadResponse(BaseModel):
    job_id: UUID
    status: str
    filename: str
    row_count_raw: int
    message: str = "Job accepted. Poll /jobs/{job_id}/status for updates."


class SummaryOut(BaseModel):
    total_spend_inr: Optional[float] = None
    total_spend_usd: Optional[float] = None
    top_merchants: Optional[list] = None
    anomaly_count: int = 0
    narrative: Optional[str] = None
    risk_level: Optional[str] = None
    llm_failed: bool = False

    model_config = {"from_attributes": True}


class JobStatusResponse(BaseModel):
    job_id: UUID
    status: str
    filename: str
    row_count_raw: Optional[int] = None
    row_count_clean: Optional[int] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    summary: Optional[SummaryOut] = None

    model_config = {"from_attributes": True}


class JobListItem(BaseModel):
    job_id: UUID
    filename: str
    status: str
    row_count_raw: Optional[int] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class JobListResponse(BaseModel):
    jobs: List[JobListItem]
    total: int
    offset: int
    limit: int
