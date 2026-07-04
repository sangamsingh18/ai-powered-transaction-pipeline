import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job import Job


class JobRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, filename: str, file_path: str, row_count_raw: int) -> Job:
        job = Job(
            id=uuid.uuid4(),
            filename=filename,
            file_path=file_path,
            status="pending",
            row_count_raw=row_count_raw,
        )
        self.db.add(job)
        await self.db.flush()
        await self.db.refresh(job)
        return job

    async def get_by_id(self, job_id: uuid.UUID) -> Optional[Job]:
        result = await self.db.execute(select(Job).where(Job.id == job_id))
        return result.scalar_one_or_none()

    async def list_all(
        self,
        status: Optional[str] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> List[Job]:
        q = select(Job).order_by(Job.created_at.desc()).offset(offset).limit(limit)
        if status:
            q = q.where(Job.status == status)
        result = await self.db.execute(q)
        return list(result.scalars().all())

    async def update_status(
        self,
        job_id: uuid.UUID,
        status: str,
        started_at: Optional[datetime] = None,
    ) -> None:
        values: dict = {"status": status}
        if started_at:
            values["started_at"] = started_at
        await self.db.execute(update(Job).where(Job.id == job_id).values(**values))
        await self.db.flush()

    async def update_completed(
        self,
        job_id: uuid.UUID,
        status: str,
        row_count_clean: Optional[int] = None,
        error_message: Optional[str] = None,
    ) -> None:
        values: dict = {
            "status": status,
            "completed_at": datetime.now(timezone.utc),
        }
        if row_count_clean is not None:
            values["row_count_clean"] = row_count_clean
        if error_message is not None:
            values["error_message"] = error_message
        await self.db.execute(update(Job).where(Job.id == job_id).values(**values))
        await self.db.flush()
