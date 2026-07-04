"""
Unit tests for GroqProvider — mocks the Groq SDK.
Tests batching, retry behavior, and graceful failure handling.
"""
import json
from unittest.mock import MagicMock, patch

import pytest

from app.services.groq_provider import GroqProvider, BATCH_SIZE


def _make_rows(n: int) -> list:
    return [
        {"txn_id": f"T{i}", "merchant": f"Merchant{i}", "amount": "100", "notes": "", "category": "Uncategorised"}
        for i in range(n)
    ]


class TestClassifyBatch:
    def _mock_response(self, rows: list) -> MagicMock:
        """Create a mock Groq response returning valid JSON classification."""
        payload = [{"txn_id": r["txn_id"], "category": "Food"} for r in rows]
        mock = MagicMock()
        mock.choices = [MagicMock()]
        mock.choices[0].message.content = json.dumps(payload)
        return mock

    @patch("app.services.groq_provider._configure_groq")
    def test_classify_single_batch(self, mock_config):
        rows = _make_rows(3)
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = self._mock_response(rows)
        mock_config.return_value = mock_client

        provider = GroqProvider()
        results = provider.classify_batch(rows)

        assert len(results) == 3
        assert all(r["llm_failed"] is False for r in results)
        assert all(r["category"] == "Food" for r in results)

    @patch("app.services.groq_provider._configure_groq")
    def test_classify_splits_into_batches(self, mock_config):
        """Verify that >BATCH_SIZE rows triggers multiple API calls."""
        n = BATCH_SIZE + 5
        rows = _make_rows(n)

        def side_effect(model, messages, temperature):
            prompt = messages[0]["content"]
            # Parse the batch from the prompt and return matching response
            mock = MagicMock()
            payload = [
                {"txn_id": r["txn_id"], "category": "Travel"}
                for r in rows
                if r["txn_id"] in prompt
            ]
            mock.choices = [MagicMock()]
            mock.choices[0].message.content = json.dumps(payload)
            return mock

        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = side_effect
        mock_config.return_value = mock_client

        provider = GroqProvider()
        results = provider.classify_batch(rows)
        assert len(results) == n

    @patch("app.services.groq_provider._configure_groq")
    def test_classify_graceful_failure_after_retries(self, mock_config):
        """When all retries fail, return llm_failed=True for the batch, don't raise."""
        rows = _make_rows(3)
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = Exception("API error")
        mock_config.return_value = mock_client

        provider = GroqProvider()
        results = provider.classify_batch(rows)

        assert len(results) == 3
        assert all(r["llm_failed"] is True for r in results)
        assert all(r["category"] == "Uncategorised" for r in results)

    @patch("app.services.groq_provider._configure_groq")
    def test_classify_malformed_json_returns_failed(self, mock_config):
        """Malformed JSON from LLM triggers retry → eventually returns llm_failed=True."""
        rows = _make_rows(2)
        mock_client = MagicMock()
        mock_resp = MagicMock()
        mock_resp.choices = [MagicMock()]
        mock_resp.choices[0].message.content = "not valid json {{"
        mock_client.chat.completions.create.return_value = mock_resp
        mock_config.return_value = mock_client

        provider = GroqProvider()
        results = provider.classify_batch(rows)

        assert all(r["llm_failed"] is True for r in results)


class TestGenerateSummary:
    def _mock_summary_response(self):
        mock = MagicMock()
        mock.choices = [MagicMock()]
        mock.choices[0].message.content = json.dumps({
            "narrative": "The account shows healthy spending patterns.",
            "risk_level": "Low",
        })
        return mock

    @patch("app.services.groq_provider._configure_groq")
    def test_generate_summary_success(self, mock_config):
        stats = {
            "total_spend_inr": 5000.0,
            "total_spend_usd": 100.0,
            "top_merchants": [{"merchant": "Swiggy", "total": 1200}],
            "anomaly_count": 1,
            "transaction_count": 20,
        }
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = self._mock_summary_response()
        mock_config.return_value = mock_client

        provider = GroqProvider()
        result = provider.generate_summary(stats)

        assert result["llm_failed"] is False
        assert result["narrative"] is not None
        assert result["risk_level"] == "Low"

    @patch("app.services.groq_provider._configure_groq")
    def test_generate_summary_failure_graceful(self, mock_config):
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = Exception("timeout")
        mock_config.return_value = mock_client

        provider = GroqProvider()
        result = provider.generate_summary({"anomaly_count": 0})

        assert result["llm_failed"] is True
        assert result["narrative"] == "LLM summary unavailable."
        assert result["risk_level"] == "Unknown"
