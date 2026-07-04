"""
Integration tests for the Jobs API.
Uses httpx.AsyncClient against the FastAPI app with a test database.
Celery tasks are mocked to avoid requiring Redis/worker in CI.
"""
import io
from unittest.mock import patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.fixture
def csv_file():
    content = (
        "txn_id,date,merchant,amount,currency,status,category,account_id,notes\n"
        "T001,2024-03-15,Swiggy,250.00,INR,success,,ACC001,Lunch\n"
        "T002,2024-03-16,Amazon,1200.00,USD,success,Shopping,ACC001,Laptop\n"
    )
    return ("transactions.csv", io.BytesIO(content.encode()), "text/csv")


@pytest.mark.asyncio
async def test_health():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.asyncio
@patch("app.api.routes.jobs.celery_app.send_task")
async def test_upload_returns_202(mock_task, csv_file, tmp_path, monkeypatch):
    """Upload a valid CSV — expect 202 with job_id."""
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))

    # Patch DB operations to avoid needing a real DB
    from unittest.mock import AsyncMock, MagicMock
    import uuid

    mock_job = MagicMock()
    mock_job.id = uuid.uuid4()
    mock_job.status = "pending"
    mock_job.filename = "transactions.csv"
    mock_job.row_count_raw = 2

    with patch("app.api.routes.jobs.JobRepository") as MockRepo:
        MockRepo.return_value.create = AsyncMock(return_value=mock_job)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            name, file_obj, mime = csv_file
            resp = await client.post(
                "/jobs/upload",
                files={"file": (name, file_obj, mime)},
            )

    assert resp.status_code == 202
    data = resp.json()
    assert "job_id" in data
    assert data["status"] == "pending"
    mock_task.assert_called_once()


@pytest.mark.asyncio
async def test_upload_rejects_non_csv():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/jobs/upload",
            files={"file": ("data.xlsx", b"not a csv", "application/octet-stream")},
        )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_upload_rejects_missing_headers():
    bad_csv = b"date,merchant\n2024-01-01,Swiggy\n"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/jobs/upload",
            files={"file": ("bad.csv", bad_csv, "text/csv")},
        )
    assert resp.status_code == 400
    assert "missing required columns" in resp.json()["error"]["message"].lower()


@pytest.mark.asyncio
async def test_get_status_404_for_missing_job():
    fake_id = "00000000-0000-0000-0000-000000000000"
    with patch("app.api.routes.jobs.JobRepository") as MockRepo:
        from unittest.mock import AsyncMock
        MockRepo.return_value.get_by_id = AsyncMock(return_value=None)
        MockRepo.return_value.get_by_job = AsyncMock(return_value=None)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(f"/jobs/{fake_id}/status")

    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"


@pytest.mark.asyncio
async def test_get_results_409_when_pending():
    import uuid
    from unittest.mock import AsyncMock, MagicMock

    fake_id = str(uuid.uuid4())
    mock_job = MagicMock()
    mock_job.id = fake_id
    mock_job.status = "pending"

    with patch("app.api.routes.results.JobRepository") as MockRepo:
        MockRepo.return_value.get_by_id = AsyncMock(return_value=mock_job)

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(f"/jobs/{fake_id}/results")

    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"
