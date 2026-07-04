"""
Groq implementation of LLMClient.
- Uses the official groq SDK.
- Batches rows into chunks of BATCH_SIZE for classification.
- Uses tenacity for exponential-backoff retries (3 attempts).
- Never raises after exhausted retries — returns llm_failed=True markers.
- Falls back to llama-3.1-8b-instant if llama-3.3-70b-versatile fails.
"""
import json
import re
from typing import Any, Dict, List

from groq import Groq
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type, before_sleep_log
import logging

from app.config import get_settings
from app.core.logging import get_logger
from app.services.llm_client import LLMClient

logger = get_logger(__name__)
# Add a standard logger for tenacity's before_sleep_log
std_logger = logging.getLogger(__name__)

BATCH_SIZE = 20
DEFAULT_MODEL = "llama-3.3-70b-versatile"
FALLBACK_MODEL = "llama-3.1-8b-instant"


def _configure_groq() -> Groq:
    settings = get_settings()
    if not settings.GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is not set. LLM features will be disabled.")
    return Groq(api_key=settings.GROQ_API_KEY)


def _extract_json(text: str) -> Any:
    """Extract JSON from LLM response — handles markdown code fences, conversational text, and regex fallback."""
    if not text:
        logger.error("llm_parsing_failed_empty_text")
        return {}
    
    text = text.strip()
    logger.info("llm_parsing_started", raw_length=len(text))
    
    # 1. Check for ```json ... ``` blocks
    if "```json" in text:
        parts = text.split("```json")
        if len(parts) > 1:
            json_part = parts[1].split("```")[0].strip()
            try:
                parsed = json.loads(json_part)
                logger.info("llm_parsing_success_fences")
                return parsed
            except Exception as e:
                logger.warning("llm_parsing_fences_failed", error=str(e))
                pass

    # 2. Check for general ``` ... ``` blocks
    if "```" in text:
        parts = text.split("```")
        for part in parts[1::2]:  # every odd index is inside fences
            part = part.strip()
            if part.startswith("{") or part.startswith("["):
                try:
                    parsed = json.loads(part)
                    logger.info("llm_parsing_success_general_fences")
                    return parsed
                except Exception:
                    pass
                
    # 3. Fallback: extract from first { to last } or first [ to last ]
    start_obj = text.find('{')
    start_arr = text.find('[')
    
    if start_arr != -1 and (start_obj == -1 or start_arr < start_obj):
        start = start_arr
        end = text.rfind(']')
    else:
        start = start_obj
        end = text.rfind('}')
        
    if start != -1 and end != -1:
        extracted = text[start:end+1]
        try:
            parsed = json.loads(extracted)
            logger.info("llm_parsing_success_brackets")
            return parsed
        except Exception as e:
            logger.warning("llm_parsing_brackets_failed", error=str(e))
            
    # 4. Regex fallback for extremely malformed JSON
    logger.info("llm_parsing_regex_fallback")
    match = re.search(r'(\{.*\}|\[.*\])', text, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(1))
            logger.info("llm_parsing_success_regex")
            return parsed
        except Exception as e:
            logger.error("llm_parsing_regex_failed", error=str(e))

    logger.error("llm_parsing_completely_failed", raw_text=text[:200])
    return {}


class GroqProvider(LLMClient):
    def __init__(self):
        self._client = None
        self._model = DEFAULT_MODEL

    def _get_client(self) -> Groq:
        if self._client is None:
            self._client = _configure_groq()
        return self._client

    def _switch_to_fallback(self):
        logger.warning(f"Switching to fallback model {FALLBACK_MODEL}")
        self._model = FALLBACK_MODEL

    # ── Classification ────────────────────────────────────────

    def classify_batch(self, rows: List[dict]) -> List[dict]:
        """
        Classify all rows in batches of BATCH_SIZE.
        Returns list of {txn_id, category, llm_failed} per input row.
        """
        results = []
        for i in range(0, len(rows), BATCH_SIZE):
            batch = rows[i : i + BATCH_SIZE]
            batch_results = self._classify_single_batch(batch)
            results.extend(batch_results)
        return results

    def _classify_single_batch(self, batch: List[dict]) -> List[dict]:
        """Classify a single batch. Returns failed results if all retries exhausted."""
        try:
            return self._classify_with_retry(batch)
        except Exception as e:
            logger.error("llm_classify_batch_exhausted", error=str(e), batch_size=len(batch))
            return [
                {"txn_id": r.get("txn_id", ""), "category": "Uncategorised", "llm_failed": True}
                for r in batch
            ]

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type(Exception),
        reraise=True,
        before_sleep=before_sleep_log(std_logger, logging.WARNING)
    )
    def _classify_with_retry(self, batch: List[dict]) -> List[dict]:
        simplified = [
            {
                "txn_id": r.get("txn_id") or f"row_{i}",
                "merchant": r.get("merchant", ""),
                "amount": str(r.get("amount", "")),
                "notes": r.get("notes", ""),
            }
            for i, r in enumerate(batch)
        ]

        prompt = f"""You are a financial transaction categorizer.
Categorize each transaction into exactly one of these categories:
Food, Shopping, Travel, Transport, Utilities, Cash Withdrawal, Entertainment, Other.

Return a JSON object with a single key "transactions" containing an array of objects.
No explanation. No markdown fences.
Each element: {{"txn_id": "<id>", "category": "<category>"}}

Transactions:
{json.dumps(simplified, indent=2)}"""

        client = self._get_client()
        logger.info("llm_request_started", model=self._model, task="classify", prompt_len=len(prompt))
        try:
            response = client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
            )
            raw_response = response.choices[0].message.content
            logger.info("llm_response_received", raw=raw_response)
        except Exception as e:
            logger.error("llm_request_exception", error=str(e))
            if "unavailable" in str(e).lower() or "not found" in str(e).lower():
                if self._model != FALLBACK_MODEL:
                    self._switch_to_fallback()
                    logger.info("llm_retry_fallback_model", new_model=self._model)
                    response = client.chat.completions.create(
                        model=self._model,
                        messages=[{"role": "user", "content": prompt}],
                        temperature=0.0,
                    )
                    raw_response = response.choices[0].message.content
                    logger.info("llm_response_received_fallback", raw=raw_response)
                else:
                    raise e
            else:
                raise e

        print(f"[DEBUG - Groq Raw Response (Classify)]: {raw_response}")
        parsed = _extract_json(raw_response)
        
        # We expect {"transactions": [ ... ]}
        txns = parsed.get("transactions", parsed)

        if not isinstance(txns, list) or len(txns) != len(batch):
            raise ValueError(f"Unexpected LLM response shape: got {len(txns) if isinstance(txns, list) else type(txns)} items for {len(batch)} inputs")

        return [
            {
                "txn_id": item.get("txn_id", ""),
                "category": item.get("category", "Uncategorised"),
                "llm_failed": False,
            }
            for item in txns
        ]

    # ── Summary narrative ─────────────────────────────────────

    def generate_summary(self, stats: Dict[str, Any]) -> Dict[str, Any]:
        """Generate narrative summary with risk level. Returns llm_failed=True on exhausted retries."""
        try:
            return self._generate_summary_with_retry(stats)
        except Exception as e:
            logger.error("llm_generate_summary_exhausted", error=str(e))
            return {
                **stats,
                "narrative": "LLM summary unavailable.",
                "risk_level": "Unknown",
                "llm_failed": True,
            }

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type(Exception),
        reraise=True,
        before_sleep=before_sleep_log(std_logger, logging.WARNING)
    )
    def _generate_summary_with_retry(self, stats: Dict[str, Any]) -> Dict[str, Any]:
        prompt = f"""You are a financial analyst. Given these transaction statistics, write a 2-3 sentence
human-readable narrative summary and assess the overall risk level.

Statistics:
{json.dumps(stats, indent=2)}

Return ONLY valid JSON (no markdown fences):
{{
  "total_spend_inr": {stats.get("total_spend_inr", 0)},
  "total_spend_usd": {stats.get("total_spend_usd", 0)},
  "top_merchants": {json.dumps(stats.get("top_merchants", []))},
  "anomaly_count": {stats.get("anomaly_count", 0)},
  "narrative": "<2-3 sentence summary>",
  "risk_level": "Low | Medium | High"
}}

Risk level guide:
- Low: <5% anomalies, normal spend patterns
- Medium: 5-15% anomalies or unusual but explainable patterns
- High: >15% anomalies, suspected fraud or major data issues"""

        client = self._get_client()
        logger.info("llm_request_started", model=self._model, task="summary", prompt_len=len(prompt))
        try:
            response = client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
            )
            raw_response = response.choices[0].message.content
            logger.info("llm_response_received", raw=raw_response)
        except Exception as e:
            logger.error("llm_request_exception", error=str(e))
            if "unavailable" in str(e).lower() or "not found" in str(e).lower():
                if self._model != FALLBACK_MODEL:
                    self._switch_to_fallback()
                    logger.info("llm_retry_fallback_model", new_model=self._model)
                    response = client.chat.completions.create(
                        model=self._model,
                        messages=[{"role": "user", "content": prompt}],
                        temperature=0.0,
                    )
                    raw_response = response.choices[0].message.content
                    logger.info("llm_response_received_fallback", raw=raw_response)
                else:
                    raise e
            else:
                raise e

        print(f"[DEBUG - Groq Raw Response (Summary)]: {raw_response}")
        parsed = _extract_json(raw_response)

        if not isinstance(parsed, dict) or not parsed.get("narrative"):
            raise ValueError(f"Unexpected LLM summary response: {parsed}")

        return {
            **stats,
            "total_spend_inr": parsed.get("total_spend_inr", stats.get("total_spend_inr")),
            "total_spend_usd": parsed.get("total_spend_usd", stats.get("total_spend_usd")),
            "top_merchants": parsed.get("top_merchants", stats.get("top_merchants")),
            "anomaly_count": parsed.get("anomaly_count", stats.get("anomaly_count")),
            "narrative": parsed.get("narrative"),
            "risk_level": parsed.get("risk_level", "Low"),
            "llm_failed": False,
        }
