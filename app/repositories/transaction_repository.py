import uuid
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.transaction import Transaction


class TransactionRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def bulk_insert(self, rows: List[dict]) -> None:
        """Insert a list of transaction dicts in one flush."""
        txns = [Transaction(**row) for row in rows]
        self.db.add_all(txns)
        await self.db.flush()

    async def get_by_job(self, job_id: uuid.UUID) -> List[Transaction]:
        result = await self.db.execute(
            select(Transaction).where(Transaction.job_id == job_id)
        )
        return list(result.scalars().all())

    async def get_anomalies_by_job(self, job_id: uuid.UUID) -> List[Transaction]:
        result = await self.db.execute(
            select(Transaction).where(
                Transaction.job_id == job_id,
                Transaction.is_anomaly == True,  # noqa: E712
            )
        )
        return list(result.scalars().all())
