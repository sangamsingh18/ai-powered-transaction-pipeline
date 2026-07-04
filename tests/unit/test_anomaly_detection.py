"""
Unit tests for anomaly_detection.py — pure functions, no I/O.
"""
from decimal import Decimal

import pytest

from app.services.anomaly_detection import (
    compute_account_medians,
    detect_anomalies,
    flag_currency_mismatches,
    flag_statistical_outliers,
)


def _row(txn_id, amount, account_id, currency="INR", merchant="TestMerchant", is_anomaly=False):
    return {
        "txn_id": txn_id,
        "amount": Decimal(str(amount)) if amount is not None else None,
        "account_id": account_id,
        "currency": currency,
        "merchant": merchant,
        "is_anomaly": is_anomaly,
        "anomaly_reason": None,
    }


class TestComputeAccountMedians:
    def test_basic_median(self):
        rows = [
            _row("T1", 100, "ACC1"),
            _row("T2", 200, "ACC1"),
            _row("T3", 300, "ACC1"),
        ]
        medians = compute_account_medians(rows)
        assert medians["ACC1"] == Decimal("200")

    def test_fewer_than_min_txns_excluded(self):
        rows = [
            _row("T1", 100, "ACC1"),
            _row("T2", 200, "ACC1"),
        ]
        medians = compute_account_medians(rows)
        assert "ACC1" not in medians

    def test_none_amount_excluded(self):
        rows = [
            _row("T1", None, "ACC1"),
            _row("T2", 200, "ACC1"),
            _row("T3", 300, "ACC1"),
        ]
        medians = compute_account_medians(rows)
        # Only 2 valid rows → excluded
        assert "ACC1" not in medians

    def test_multiple_accounts(self):
        rows = [
            _row("T1", 100, "ACC1"),
            _row("T2", 100, "ACC1"),
            _row("T3", 100, "ACC1"),
            _row("T4", 500, "ACC2"),
            _row("T5", 500, "ACC2"),
            _row("T6", 500, "ACC2"),
        ]
        medians = compute_account_medians(rows)
        assert medians["ACC1"] == Decimal("100")
        assert medians["ACC2"] == Decimal("500")


class TestFlagStatisticalOutliers:
    def test_outlier_flagged(self):
        rows = [
            _row("T1", 100, "ACC1"),
            _row("T2", 100, "ACC1"),
            _row("T3", 100, "ACC1"),
            _row("T4", 5000, "ACC1"),  # 50× median → outlier
        ]
        medians = compute_account_medians(rows)
        flagged = flag_statistical_outliers(rows, medians)
        t4 = next(r for r in flagged if r["txn_id"] == "T4")
        assert t4["is_anomaly"] is True
        assert "statistical_outlier" in t4["anomaly_reason"]

    def test_non_outlier_not_flagged(self):
        rows = [
            _row("T1", 100, "ACC1"),
            _row("T2", 100, "ACC1"),
            _row("T3", 100, "ACC1"),
            _row("T4", 250, "ACC1"),  # 2.5× median → NOT outlier
        ]
        medians = compute_account_medians(rows)
        flagged = flag_statistical_outliers(rows, medians)
        t4 = next(r for r in flagged if r["txn_id"] == "T4")
        assert t4["is_anomaly"] is False

    def test_account_not_in_medians_skipped(self):
        rows = [_row("T1", 5000, "RARE_ACCT")]
        flagged = flag_statistical_outliers(rows, {})
        assert flagged[0]["is_anomaly"] is False


class TestFlagCurrencyMismatches:
    def test_usd_domestic_flagged(self):
        rows = [_row("T1", 100, "ACC1", currency="USD", merchant="Swiggy")]
        domestic = {"swiggy", "zomato", "ola"}
        flagged = flag_currency_mismatches(rows, domestic)
        assert flagged[0]["is_anomaly"] is True
        assert "currency_mismatch" in flagged[0]["anomaly_reason"]

    def test_inr_domestic_not_flagged(self):
        rows = [_row("T1", 100, "ACC1", currency="INR", merchant="Swiggy")]
        domestic = {"swiggy"}
        flagged = flag_currency_mismatches(rows, domestic)
        assert flagged[0]["is_anomaly"] is False

    def test_usd_international_not_flagged(self):
        rows = [_row("T1", 100, "ACC1", currency="USD", merchant="Amazon")]
        domestic = {"swiggy", "zomato"}
        flagged = flag_currency_mismatches(rows, domestic)
        assert flagged[0]["is_anomaly"] is False

    def test_case_insensitive_merchant_match(self):
        rows = [_row("T1", 100, "ACC1", currency="USD", merchant="SWIGGY")]
        domestic = {"swiggy"}
        flagged = flag_currency_mismatches(rows, domestic)
        assert flagged[0]["is_anomaly"] is True


class TestDetectAnomalies:
    def test_combined_detection(self):
        rows = [
            _row("T1", 100, "ACC1"),
            _row("T2", 100, "ACC1"),
            _row("T3", 100, "ACC1"),
            _row("T4", 5000, "ACC1"),       # statistical outlier
            _row("T5", 200, "ACC1", currency="USD", merchant="Swiggy"),  # currency mismatch
        ]
        result = detect_anomalies(rows, domestic_merchants={"swiggy"})
        t4 = next(r for r in result if r["txn_id"] == "T4")
        t5 = next(r for r in result if r["txn_id"] == "T5")
        assert t4["is_anomaly"] is True
        assert t5["is_anomaly"] is True
        # T1-T3 clean
        for txn_id in ["T1", "T2", "T3"]:
            t = next(r for r in result if r["txn_id"] == txn_id)
            assert t["is_anomaly"] is False
