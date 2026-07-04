"""
Celery task: process_job
Orchestration only — all business logic lives in services/.
"""
import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any

from app.celery_app import celery_app
from app.core.logging import get_logger, bind_job_context, clear_job_context

logger = get_logger(__name__)


async def _process_job_async(job_id_str: str) -> None:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from app.config import get_settings
    from app.repositories.job_repository import JobRepository
    from app.repositories.transaction_repository import TransactionRepository
    from app.repositories.summary_repository import SummaryRepository
    from app.services.csv_ingestion import parse_and_validate_csv
    from app.services.cleaning import clean_rows
    from app.services.anomaly_detection import detect_anomalies
    from app.services.summary_builder import build_stats
    from app.services.groq_provider import GroqProvider

    settings = get_settings()
    job_id = uuid.UUID(job_id_str)

    # Create a fresh engine inside the task's event loop
    engine = create_async_engine(
        settings.DATABASE_URL,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        echo=settings.APP_ENV == "development",
    )
    
    AsyncSessionLocal = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    try:
        async with AsyncSessionLocal() as db:
            job_repo = JobRepository(db)
            txn_repo = TransactionRepository(db)
            summary_repo = SummaryRepository(db)

            try:
                # ── 1. Mark processing ────────────────────────────
                await job_repo.update_status(
                    job_id,
                    "processing",
                    started_at=datetime.now(timezone.utc),
                )
                await db.commit()
                logger.info("job_processing_started", job_id=job_id_str)

                # ── 2. Load raw CSV ───────────────────────────────
                job = await job_repo.get_by_id(job_id)
                if not job or not job.file_path:
                    raise ValueError(f"Job {job_id_str} has no file_path.")

                with open(job.file_path, "rb") as f:
                    file_bytes = f.read()

                # ── 3. Parse CSV ──────────────────────────────────
                raw_rows = parse_and_validate_csv(file_bytes, job.filename)
                logger.info("csv_parsed", job_id=job_id_str, row_count=len(raw_rows))

                # ── 4. Clean ──────────────────────────────────────
                cleaned = clean_rows(raw_rows)
                logger.info("data_cleaned", job_id=job_id_str, clean_count=len(cleaned))

                # ── 5. Anomaly detection ──────────────────────────
                domestic = settings.domestic_merchant_set
                annotated = detect_anomalies(cleaned, domestic)
                anomaly_count = sum(1 for r in annotated if r.get("is_anomaly"))
                logger.info("anomalies_detected", job_id=job_id_str, count=anomaly_count)

                # ── 6. LLM Classification ─────────────────────────
                llm = GroqProvider()
                uncategorized = [r for r in annotated if r.get("category") == "Uncategorised"]
                llm_results = {}
                if uncategorized and settings.GROQ_API_KEY:
                    classifications = llm.classify_batch(uncategorized)
                    for orig, result in zip(uncategorized, classifications):
                        # match by txn_id or position
                        key = orig.get("txn_id") or id(orig)
                        llm_results[key] = result
                    logger.info("llm_classified", job_id=job_id_str, count=len(classifications))

                # Apply LLM categories back
                for row in annotated:
                    if row.get("category") == "Uncategorised":
                        key = row.get("txn_id") or id(row)
                        result = llm_results.get(key)
                        if result:
                            row["llm_category"] = result.get("category")
                            row["llm_failed"] = result.get("llm_failed", False)
                            row["llm_raw_response"] = result
                            if not result.get("llm_failed"):
                                row["category"] = result.get("category", "Uncategorised")

                # ── 7. Build stats ────────────────────────────────
                stats = build_stats(annotated)

                # ── 8. LLM Narrative ──────────────────────────────
                summary_data = {
                    "llm_failed": True,
                    "narrative": "LLM summary unavailable.",
                    "risk_level": "Unknown",
                    **stats
                }
                if settings.GROQ_API_KEY:
                    summary_data = llm.generate_summary(stats)
                    logger.info("llm_summary_generated", job_id=job_id_str, risk=summary_data.get("risk_level"))

                # ── 9. Persist transactions ───────────────────────
                txn_rows = []
                for row in annotated:
                    txn_rows.append({
                        "id": uuid.uuid4(),
                        "job_id": job_id,
                        "txn_id": row.get("txn_id") or None,
                        "date": row.get("date"),
                        "merchant": row.get("merchant", ""),
                        "amount": row.get("amount"),
                        "currency": row.get("currency") or None,
                        "status": row.get("status") or None,
                        "category": row.get("category", "Uncategorised"),
                        "account_id": row.get("account_id") or None,
                        "notes": row.get("notes") or None,
                        "is_anomaly": bool(row.get("is_anomaly", False)),
                        "anomaly_reason": row.get("anomaly_reason"),
                        "llm_category": row.get("llm_category"),
                        "llm_raw_response": row.get("llm_raw_response"),
                        "llm_failed": bool(row.get("llm_failed", False)),
                    })
                await txn_repo.bulk_insert(txn_rows)

                # ── 10. Persist summary ───────────────────────────
                await summary_repo.create({
                    "id": uuid.uuid4(),
                    "job_id": job_id,
                    "total_spend_inr": summary_data.get("total_spend_inr"),
                    "total_spend_usd": summary_data.get("total_spend_usd"),
                    "top_merchants": summary_data.get("top_merchants"),
                    "anomaly_count": summary_data.get("anomaly_count", 0),
                    "narrative": summary_data.get("narrative"),
                    "risk_level": summary_data.get("risk_level"),
                    "llm_failed": bool(summary_data.get("llm_failed", False)),
                })

                # ── 11. Mark completed ────────────────────────────
                await job_repo.update_completed(
                    job_id,
                    status="completed",
                    row_count_clean=len(annotated),
                )
                await db.commit()
                logger.info("job_completed", job_id=job_id_str, txns=len(txn_rows))

            except Exception as exc:
                await db.rollback()
                logger.exception("job_failed", job_id=job_id_str, error=str(exc))
                # Re-open session for error update
                async with AsyncSessionLocal() as err_db:
                    err_repo = JobRepository(err_db)
                    await err_repo.update_completed(
                        job_id,
                        status="failed",
                        error_message=str(exc)[:2000],
                    )
                    await err_db.commit()
                raise
    finally:
        await engine.dispose()


@celery_app.task(name="process_job", bind=True, max_retries=0)
def process_job(self, job_id_str: str) -> dict:
    bind_job_context(job_id_str)
    try:
        asyncio.run(_process_job_async(job_id_str))
        return {"job_id": job_id_str, "status": "completed"}
    finally:
        clear_job_context()
