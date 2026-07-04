"""
Pytest configuration and shared fixtures.
"""
import pytest


@pytest.fixture
def sample_csv_bytes() -> bytes:
    """Minimal valid CSV with all required headers."""
    content = (
        "txn_id,date,merchant,amount,currency,status,category,account_id,notes\n"
        "T001,2024-03-15,Swiggy,$250.00,INR,success,,ACC001,Lunch\n"
        "T002,2024-03-16,Amazon,$1200.00,USD,success,Shopping,ACC001,Laptop\n"
        "T003,2024-03-17,Ola,$150.00,USD,success,,ACC001,Cab\n"
        "T004,2024-03-18,Zomato,$180.00,INR,failed,,ACC002,Dinner\n"
        "T005,2024-03-19,IRCTC,$5000.00,INR,success,Travel,ACC002,Train\n"
        # Duplicate of T001
        "T001,2024-03-15,Swiggy,$250.00,INR,success,,ACC001,Duplicate\n"
    )
    return content.encode("utf-8")


@pytest.fixture
def sample_csv_missing_headers() -> bytes:
    content = "date,merchant,amount\n2024-01-01,Swiggy,100\n"
    return content.encode("utf-8")


@pytest.fixture
def sample_csv_empty() -> bytes:
    return b""
