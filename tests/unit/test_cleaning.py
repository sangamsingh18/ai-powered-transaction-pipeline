"""
Unit tests for cleaning.py — all pure functions, no I/O.
"""
from datetime import date
from decimal import Decimal

import pytest

from app.services.cleaning import (
    clean_rows,
    dedupe_rows,
    fill_category,
    normalize_currency,
    normalize_date,
    normalize_status,
    strip_currency_symbol,
)


class TestNormalizeDate:
    def test_iso_format(self):
        assert normalize_date("2024-03-15") == date(2024, 3, 15)

    def test_slash_dmy(self):
        assert normalize_date("15/03/2024") == date(2024, 3, 15)

    def test_slash_mdy(self):
        assert normalize_date("03/15/2024") == date(2024, 3, 15)

    def test_dash_dmy(self):
        assert normalize_date("15-03-2024") == date(2024, 3, 15)

    def test_month_name(self):
        assert normalize_date("15 Mar 2024") == date(2024, 3, 15)

    def test_empty_string(self):
        assert normalize_date("") is None

    def test_none_like(self):
        assert normalize_date("N/A") is None

    def test_garbage(self):
        assert normalize_date("not-a-date") is None


class TestStripCurrencySymbol:
    def test_dollar_sign(self):
        assert strip_currency_symbol("$1200.50") == Decimal("1200.50")

    def test_rupee_comma(self):
        assert strip_currency_symbol("₹1,200.50") == Decimal("1200.50")

    def test_plain_number(self):
        assert strip_currency_symbol("500") == Decimal("500")

    def test_empty(self):
        assert strip_currency_symbol("") is None

    def test_non_numeric(self):
        assert strip_currency_symbol("abc") is None

    def test_with_spaces(self):
        assert strip_currency_symbol("  $  250.00  ") == Decimal("250.00")


class TestNormalizeStatus:
    def test_lowercase(self):
        assert normalize_status("success") == "SUCCESS"

    def test_mixed_case(self):
        assert normalize_status("Pending") == "PENDING"

    def test_with_spaces(self):
        assert normalize_status("  failed  ") == "FAILED"


class TestFillCategory:
    def test_empty_becomes_uncategorised(self):
        assert fill_category("") == "Uncategorised"

    def test_whitespace_becomes_uncategorised(self):
        assert fill_category("   ") == "Uncategorised"

    def test_valid_category_preserved(self):
        assert fill_category("Travel") == "Travel"

    def test_none_like(self):
        assert fill_category(None) == "Uncategorised"


class TestDedupeRows:
    def _make_row(self, txn_id, merchant, amount, account_id, notes="x"):
        return {
            "txn_id": txn_id,
            "_parsed_date": date(2024, 1, 1),
            "merchant": merchant,
            "_parsed_amount": Decimal(str(amount)),
            "account_id": account_id,
            "notes": notes,
            "date": date(2024, 1, 1),
            "amount": Decimal(str(amount)),
        }

    def test_exact_duplicates_removed(self):
        rows = [
            self._make_row("T1", "Swiggy", 200, "ACC1"),
            self._make_row("T1", "Swiggy", 200, "ACC1"),
        ]
        result = dedupe_rows(rows)
        assert len(result) == 1

    def test_different_notes_still_deduped(self):
        rows = [
            self._make_row("T1", "Swiggy", 200, "ACC1", notes="lunch"),
            self._make_row("T1", "Swiggy", 200, "ACC1", notes="dinner"),
        ]
        result = dedupe_rows(rows)
        assert len(result) == 1

    def test_different_amount_not_deduped(self):
        rows = [
            self._make_row("T1", "Swiggy", 200, "ACC1"),
            self._make_row("T1", "Swiggy", 400, "ACC1"),
        ]
        result = dedupe_rows(rows)
        assert len(result) == 2


class TestCleanRows:
    def test_full_pipeline(self):
        raw = [
            {
                "txn_id": "T001",
                "date": "15/03/2024",
                "merchant": "  swiggy  ",
                "amount": "$250.00",
                "currency": "inr",
                "status": "success",
                "category": "",
                "account_id": "ACC1",
                "notes": "",
                "_source_row": 2,
            }
        ]
        result = clean_rows(raw)
        assert len(result) == 1
        r = result[0]
        assert r["date"] == date(2024, 3, 15)
        assert r["amount"] == Decimal("250.00")
        assert r["currency"] == "INR"
        assert r["status"] == "SUCCESS"
        assert r["category"] == "Uncategorised"
        assert r["merchant"] == "swiggy"

    def test_duplicate_removed_in_pipeline(self):
        raw = [
            {
                "txn_id": "T001", "date": "2024-01-01", "merchant": "Ola",
                "amount": "100", "currency": "INR", "status": "success",
                "category": "Travel", "account_id": "ACC1", "notes": "",
                "_source_row": 2,
            },
            {
                "txn_id": "T001", "date": "2024-01-01", "merchant": "Ola",
                "amount": "100", "currency": "INR", "status": "success",
                "category": "Travel", "account_id": "ACC1", "notes": "dup",
                "_source_row": 3,
            },
        ]
        result = clean_rows(raw)
        assert len(result) == 1
