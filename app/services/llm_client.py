"""
LLM client abstract interface — provider-agnostic.
Swap Gemini for OpenAI/Ollama by creating a new provider class.
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, List


class LLMClient(ABC):
    """
    Abstract interface for LLM providers.
    Implementations must handle their own retry/error logic
    and must NEVER raise after exhausting retries —
    instead return results with llm_failed=True markers.
    """

    @abstractmethod
    def classify_batch(self, rows: List[dict]) -> List[dict]:
        """
        Given a list of transaction dicts (with txn_id, merchant, amount, notes),
        return a list of dicts: [{"txn_id": ..., "category": ..., "llm_failed": bool}]
        Length of output must match length of input.
        """
        ...

    @abstractmethod
    def generate_summary(self, stats: Dict[str, Any]) -> Dict[str, Any]:
        """
        Given aggregated stats dict, return:
        {
            "total_spend_inr": float,
            "total_spend_usd": float,
            "top_merchants": [...],
            "anomaly_count": int,
            "narrative": str,
            "risk_level": "low" | "medium" | "high",
            "llm_failed": bool
        }
        """
        ...
