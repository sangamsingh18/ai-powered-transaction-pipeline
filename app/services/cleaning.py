"""
Data cleaning service — pure functions, no I/O.
All functions operate on dicts with lowercase keys.
"""
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import List, Optional, Tuple


# ── Normalize date ────────────────────────────────────────────

_DATE_FORMATS = [
    "%Y-%m-%d",   # 2024-03-15
    "%d-%m-%Y",   # 15-03-2024
    "%d/%m/%Y",   # 15/03/2024
    "%m/%d/%Y",   # 03/15/2024
    "%d %b %Y",   # 15 Mar 2024
    "%d %B %Y",   # 15 March 2024
    "%b %d, %Y",  # Mar 15, 2024
    "%B %d, %Y",  # March 15, 2024
]


def normalize_date(val: str) -> Optional[date]:
    """Parse date string to ISO date. Returns None if unparseable."""
    if not val or not val.strip():
        return None
    val = val.strip()
    from dateutil import parser as dateutil_parser
    try:
        return dateutil_parser.parse(val, dayfirst=False).date()
    except (ValueError, OverflowError):
        return None


# ── Strip currency symbol ─────────────────────────────────────

_CURRENCY_STRIP_RE = re.compile(r"[^\d.\-]")


def strip_currency_symbol(val: str) -> Optional[Decimal]:
    """Remove $, ₹, commas, spaces from amount string and return Decimal."""
    if not val or not val.strip():
        return None
    cleaned = _CURRENCY_STRIP_RE.sub("", val.strip())
    if not cleaned or cleaned in (".", "-"):
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


# ── Normalize status ──────────────────────────────────────────

def normalize_status(val: str) -> str:
    """Uppercase and strip status field."""
    return val.strip().upper() if val else ""


# ── Normalize currency ────────────────────────────────────────

def normalize_currency(val: str) -> str:
    """Uppercase and strip currency code."""
    return val.strip().upper() if val else ""


# ── Fill blank category ───────────────────────────────────────

def fill_category(val: str) -> str:
    """Replace blank category with 'Uncategorised'."""
    if not val or not val.strip():
        return "Uncategorised"
    return val.strip()


# ── Deduplicate rows ──────────────────────────────────────────

def _dedup_key(row: dict) -> Tuple:
    """Composite key for deduplication."""
    return (
        (row.get("txn_id") or "").strip(),
        str(row.get("_parsed_date") or ""),
        (row.get("merchant") or "").strip().lower(),
        str(row.get("_parsed_amount") or ""),
        (row.get("account_id") or "").strip(),
    )


def dedupe_rows(rows: List[dict]) -> List[dict]:
    """
    Remove exact duplicates keyed on (txn_id, date, merchant, amount, account_id).
    First occurrence is kept.
    """
    seen = set()
    deduped = []
    for row in rows:
        key = _dedup_key(row)
        if key not in seen:
            seen.add(key)
            deduped.append(row)
    return deduped


# ── Master clean function ─────────────────────────────────────

def clean_rows(rows: List[dict]) -> List[dict]:
    """
    Apply all cleaning steps to a list of raw CSV row dicts.
    Returns cleaned rows with parsed fields stored under _parsed_* keys.
    """
    cleaned = []
    for row in rows:
        r = dict(row)

        # Parse date
        parsed_date = normalize_date(r.get("date", ""))
        r["_parsed_date"] = parsed_date
        r["date"] = parsed_date  # will be stored as date column

        # If date is unparseable, mark data quality issue
        if r.get("date") is None and r.get("_source_row"):
            existing = r.get("_data_quality_issue", "")
            r["_data_quality_issue"] = (existing + "; unparseable date").lstrip("; ")

        # Parse amount
        parsed_amount = strip_currency_symbol(r.get("amount", ""))
        r["_parsed_amount"] = parsed_amount
        r["amount"] = parsed_amount

        # Normalize string fields
        r["currency"] = normalize_currency(r.get("currency", ""))
        r["status"] = normalize_status(r.get("status", ""))
        r["category"] = fill_category(r.get("category", ""))
        r["merchant"] = (r.get("merchant") or "").strip()

        cleaned.append(r)

    return dedupe_rows(cleaned)
