"""
CSV ingestion service — parse and validate uploaded CSV bytes.
Pure function: no DB, no I/O side effects.
"""
import csv
import io
from typing import List

from app.core.exceptions import ValidationError

REQUIRED_HEADERS = {
    "txn_id", "date", "merchant", "amount",
    "currency", "status", "category", "account_id", "notes",
}


def parse_and_validate_csv(file_bytes: bytes, filename: str = "") -> List[dict]:
    """
    Parse CSV bytes and return list of raw row dicts.
    Raises ValidationError on structural problems.
    """
    if not file_bytes:
        raise ValidationError("Uploaded file is empty.")

    try:
        text = file_bytes.decode("utf-8-sig")  # handle BOM
    except UnicodeDecodeError:
        raise ValidationError("File must be UTF-8 encoded.")

    reader = csv.DictReader(io.StringIO(text))

    if reader.fieldnames is None:
        raise ValidationError("CSV has no headers.")

    # Normalize header names (strip whitespace, lowercase for comparison)
    actual_headers = {h.strip().lower() for h in reader.fieldnames if h}
    missing = REQUIRED_HEADERS - actual_headers
    if missing:
        raise ValidationError(
            f"CSV is missing required columns: {', '.join(sorted(missing))}."
        )

    rows = []
    for i, row in enumerate(reader, start=2):  # start=2 because row 1 is header
        # Normalize keys to lowercase/stripped
        normalized = {k.strip().lower(): (v.strip() if v else "") for k, v in row.items() if k}
        normalized["_source_row"] = i
        rows.append(normalized)

    if not rows:
        raise ValidationError("CSV file has headers but no data rows.")

    return rows
