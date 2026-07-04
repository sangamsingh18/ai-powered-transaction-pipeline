"""
Anomaly detection service — pure functions, no I/O.
Operates on cleaned row dicts (output of cleaning.clean_rows).
"""
from decimal import Decimal
from statistics import median
from typing import Dict, List, Optional, Set


MIN_TXNS_FOR_MEDIAN = 3  # skip outlier check for accounts with fewer transactions
OUTLIER_MULTIPLIER = Decimal("3")


# ── Per-account median ────────────────────────────────────────

def compute_account_medians(rows: List[dict]) -> Dict[str, Decimal]:
    """
    Compute median transaction amount per account_id.
    Only includes rows with a valid (non-None, positive) amount.
    Accounts with fewer than MIN_TXNS_FOR_MEDIAN transactions are excluded.
    """
    account_amounts: Dict[str, List[Decimal]] = {}
    for row in rows:
        acct = (row.get("account_id") or "").strip()
        amount = row.get("amount")
        if not acct or amount is None:
            continue
        try:
            amount = Decimal(str(amount))
        except Exception:
            continue
        if amount <= 0:
            continue
        account_amounts.setdefault(acct, []).append(amount)

    return {
        acct: Decimal(str(median([float(a) for a in amounts])))
        for acct, amounts in account_amounts.items()
        if len(amounts) >= MIN_TXNS_FOR_MEDIAN
    }


# ── Statistical outlier flagging ──────────────────────────────

def flag_statistical_outliers(
    rows: List[dict],
    medians: Dict[str, Decimal],
) -> List[dict]:
    """
    Flag rows where amount > 3× the account's median.
    Modifies rows in-place and returns them.
    """
    for row in rows:
        acct = (row.get("account_id") or "").strip()
        amount = row.get("amount")
        if not acct or amount is None or acct not in medians:
            continue
        try:
            amount = Decimal(str(amount))
        except Exception:
            continue
        acct_median = medians[acct]
        if acct_median > 0 and amount > OUTLIER_MULTIPLIER * acct_median:
            row["is_anomaly"] = True
            reasons = [r for r in [row.get("anomaly_reason")] if r]
            reasons.append(f"statistical_outlier (amount={amount}, median={acct_median:.2f})")
            row["anomaly_reason"] = "; ".join(reasons)
    return rows


# ── Currency mismatch flagging ────────────────────────────────

def flag_currency_mismatches(
    rows: List[dict],
    domestic_merchants: Set[str],
) -> List[dict]:
    """
    Flag rows where currency=USD but merchant is in the domestic-only list.
    domestic_merchants should be lowercase strings.
    """
    for row in rows:
        currency = (row.get("currency") or "").strip().upper()
        merchant = (row.get("merchant") or "").strip().lower()
        if currency == "USD" and merchant in domestic_merchants:
            row["is_anomaly"] = True
            reasons = [r for r in [row.get("anomaly_reason")] if r]
            reasons.append(f"currency_mismatch (USD charged at domestic merchant '{row.get('merchant')}')")
            row["anomaly_reason"] = "; ".join(reasons)
    return rows


# ── Master anomaly detection ──────────────────────────────────

def detect_anomalies(
    rows: List[dict],
    domestic_merchants: Set[str],
) -> List[dict]:
    """
    Run all anomaly detection rules.
    Initializes is_anomaly=False on all rows before running checks.
    """
    # Initialize flags
    for row in rows:
        row.setdefault("is_anomaly", False)
        row.setdefault("anomaly_reason", None)

    medians = compute_account_medians(rows)
    rows = flag_statistical_outliers(rows, medians)
    rows = flag_currency_mismatches(rows, domestic_merchants)
    return rows
