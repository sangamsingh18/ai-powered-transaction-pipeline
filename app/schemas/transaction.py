import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel


class TransactionOut(BaseModel):
    id: UUID
    txn_id: Optional[str] = None
    date: Optional[datetime.date] = None
    merchant: str
    amount: Optional[Decimal] = None
    currency: Optional[str] = None
    status: Optional[str] = None
    category: str
    account_id: Optional[str] = None
    notes: Optional[str] = None
    is_anomaly: bool
    anomaly_reason: Optional[str] = None
    llm_category: Optional[str] = None
    llm_failed: bool

    model_config = {"from_attributes": True}


class AnomalyOut(BaseModel):
    id: UUID
    txn_id: Optional[str] = None
    date: Optional[datetime.date] = None
    merchant: str
    amount: Optional[Decimal] = None
    currency: Optional[str] = None
    account_id: Optional[str] = None
    anomaly_reason: Optional[str] = None

    model_config = {"from_attributes": True}


class NarrativeSummaryOut(BaseModel):
    total_spend_inr: Optional[float] = None
    total_spend_usd: Optional[float] = None
    top_merchants: Optional[List[Dict[str, Any]]] = None
    anomaly_count: int = 0
    narrative: Optional[str] = None
    risk_level: Optional[str] = None
    llm_failed: bool = False


class JobResultsResponse(BaseModel):
    job_id: UUID
    status: str
    row_count_raw: Optional[int] = None
    row_count_clean: Optional[int] = None
    transactions: List[TransactionOut]
    anomalies: List[AnomalyOut]
    category_breakdown: Dict[str, int]
    narrative_summary: Optional[NarrativeSummaryOut] = None
