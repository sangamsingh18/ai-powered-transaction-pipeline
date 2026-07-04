"""
Summary builder — aggregates stats from cleaned+annotated rows
before handing off to the LLM narrative call.
Pure function, no I/O.
"""
from collections import defaultdict
from decimal import Decimal
from typing import Any, Dict, List


def build_stats(rows: List[dict]) -> Dict[str, Any]:
    """
    Compute spend totals, top merchants, anomaly count from cleaned rows.
    Returns a dict ready to pass to LLMClient.generate_summary().
    """
    total_inr = Decimal("0")
    total_usd = Decimal("0")
    merchant_spend: Dict[str, Decimal] = defaultdict(Decimal)
    anomaly_count = 0

    for row in rows:
        amount = row.get("amount")
        currency = (row.get("currency") or "").upper()
        merchant = (row.get("merchant") or "Unknown").strip()

        if amount is None:
            continue
        try:
            amount = Decimal(str(amount))
        except Exception:
            continue

        if currency == "INR":
            total_inr += amount
        elif currency == "USD":
            total_usd += amount

        merchant_spend[merchant] += amount

        if row.get("is_anomaly"):
            anomaly_count += 1

    # Top 5 merchants by total spend
    top_merchants = sorted(
        [{"merchant": m, "total": float(v)} for m, v in merchant_spend.items()],
        key=lambda x: x["total"],
        reverse=True,
    )[:5]

    return {
        "total_spend_inr": float(total_inr),
        "total_spend_usd": float(total_usd),
        "top_merchants": top_merchants,
        "anomaly_count": anomaly_count,
        "transaction_count": len(rows),
    }
