import uuid
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job_summary import JobSummary


class SummaryRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, data: dict) -> JobSummary:
        summary = JobSummary(**data)
        self.db.add(summary)
        await self.db.flush()
        await self.db.refresh(summary)
        return summary

    async def get_by_job(self, job_id: uuid.UUID) -> Optional[JobSummary]:
        result = await self.db.execute(
            select(JobSummary).where(JobSummary.job_id == job_id)
        )
        return result.scalar_one_or_none()
