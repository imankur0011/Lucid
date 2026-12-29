"""
LLM Cost, Quota, Circuit-Breaker, and Telemetry Governance Manager for Lucid.

Enforces bounded failure handling across all LangGraph agent nodes, NLP extraction,
and conversational AI:
1. Prevents repeated calls to quota-exhausted providers via a thread-safe circuit breaker.
2. Classifies failure modes (quota exhaustion, rate limit, timeout, invalid key, outage).
3. Tracks input/output token counts, estimated USD cost, and per-user daily call limits
   for full cost observability without leaking secrets.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Internal USD-per-1M-token budget estimation table (NOT official billing invoices).
# Clearly labeled in get_status() as ESTIMATED_MODEL_TARIFF_USD_NOT_INVOICE.
_DEFAULT_INPUT_USD_PER_M = 0.075
_DEFAULT_OUTPUT_USD_PER_M = 0.300
_MODEL_PRICING_PER_M: Dict[str, Tuple[float, float]] = {
    "gemini-4-hydrogen": (0.30, 1.25),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-1.5-flash": (0.075, 0.30),
}


def _estimate_token_rates(model: str) -> Tuple[float, float]:
    """Return estimated `(input_usd_per_1m, output_usd_per_1m)` token tariffs for a model name."""
    m = (model or "").strip().lower()
    for prefix, rates in _MODEL_PRICING_PER_M.items():
        if prefix in m:
            return rates
    return _DEFAULT_INPUT_USD_PER_M, _DEFAULT_OUTPUT_USD_PER_M


class LLMGovernanceManager:
    """Thread-safe quota guard, circuit breaker, and token/cost telemetry tracker."""

    def __init__(
        self,
        cooldown_seconds: int = 180,
        daily_cost_budget_usd: float = 5.0,
        daily_user_request_limit: int = 200,
    ) -> None:
        """Initialize circuit-breaker cooldown, daily budget/user caps, and zeroed usage counters."""
        self._lock = threading.Lock()
        self.cooldown_seconds = cooldown_seconds
        self.daily_cost_budget_usd = daily_cost_budget_usd
        self.daily_user_request_limit = daily_user_request_limit
        self._reset_locked()

    def _reset_locked(self) -> None:
        """Clear circuit-breaker state and daily telemetry counters (caller must hold `self._lock`)."""
        self._usage_date: date = datetime.now(timezone.utc).date()
        self._circuit_open_until: float = 0.0
        self._circuit_reason: Optional[str] = None
        self._last_error_reason: Optional[str] = None
        self._last_error_at: Optional[str] = None
        self._requests_attempted: int = 0
        self._requests_succeeded: int = 0
        self._requests_fallback: int = 0
        self._input_tokens: int = 0
        self._output_tokens: int = 0
        self._estimated_cost_usd: float = 0.0
        self._user_daily_counts: Dict[str, int] = {}

    def sync_from_settings(self, settings_obj: Any) -> None:
        """Synchronizes governance limits from runtime Settings across every LLM entry point."""
        if not settings_obj:
            return
        with self._lock:
            self.cooldown_seconds = int(getattr(settings_obj, "llm_quota_cooldown_seconds", self.cooldown_seconds))
            self.daily_cost_budget_usd = float(getattr(settings_obj, "llm_daily_cost_budget_usd", self.daily_cost_budget_usd))
            self.daily_user_request_limit = int(getattr(settings_obj, "llm_daily_user_limit", self.daily_user_request_limit))

    def _roll_day_if_needed_locked(self) -> None:
        """Reset daily counters and budget/quota breakers when the UTC date advances (caller must hold `self._lock`)."""
        today = datetime.now(timezone.utc).date()
        if today != self._usage_date:
            self._usage_date = today
            self._requests_attempted = 0
            self._requests_succeeded = 0
            self._requests_fallback = 0
            self._input_tokens = 0
            self._output_tokens = 0
            self._estimated_cost_usd = 0.0
            self._user_daily_counts.clear()
            if self._circuit_reason in ("daily_cost_budget_exceeded", "daily_budget_exceeded", "quota_exceeded"):
                self._circuit_open_until = 0.0
                self._circuit_reason = None

    def reset(self) -> None:
        """Resets all circuit breaker and daily usage counters (intended for isolated unit tests)."""
        with self._lock:
            self._reset_locked()

    def is_available(self, user_id: Optional[str] = None) -> Tuple[bool, Optional[str]]:
        """
        Returns (True, None) if a live LLM request is permitted,
        else (False, fallback_reason) so callers switch deterministically immediately.
        """
        with self._lock:
            self._roll_day_if_needed_locked()
            now = time.monotonic()
            if now < self._circuit_open_until:
                return False, self._circuit_reason or "quota_exceeded"
            if self._circuit_open_until > 0.0 and now >= self._circuit_open_until:
                # Half-open recovery once cooldown expires
                self._circuit_open_until = 0.0
                self._circuit_reason = None

            if self._estimated_cost_usd >= self.daily_cost_budget_usd:
                return False, "daily_cost_budget_exceeded"

            if user_id and self._user_daily_counts.get(str(user_id), 0) >= self.daily_user_request_limit:
                return False, "user_daily_llm_limit_exceeded"

            return True, None

    @staticmethod
    def classify_error(exc: Exception) -> str:
        """Maps raw SDK exceptions to deterministic internal failure reasons."""
        if isinstance(exc, TimeoutError):
            return "timeout_exceeded"
        msg = str(exc).lower()
        if any(tok in msg for tok in ("resource_exhausted", "quota exceeded", "free_tier_requests", "daily limit")):
            return "quota_exceeded"
        if "429" in msg or "rate limit" in msg or "too many requests" in msg:
            return "rate_limited"
        if any(tok in msg for tok in ("api_key_invalid", "invalid api key", "unauthorized", "permission denied", "401", "403")):
            return "invalid_api_key"
        if any(tok in msg for tok in ("timeout", "timed out", "deadline exceeded", "deadline_exceeded", "504")):
            return "timeout_exceeded"
        if any(tok in msg for tok in ("connection", "unavailable", "503", "502", "network")):
            return "provider_outage"
        return f"error: {type(exc).__name__}"

    @staticmethod
    def _extract_tokens(response: Any) -> Tuple[int, int]:
        """Extracts (input_tokens, output_tokens) across LangChain response metadata variants."""
        in_tok = 0
        out_tok = 0
        usage = getattr(response, "usage_metadata", None)
        if isinstance(usage, dict):
            in_tok = int(usage.get("input_tokens") or usage.get("prompt_tokens") or 0)
            out_tok = int(usage.get("output_tokens") or usage.get("completion_tokens") or 0)
            return max(0, in_tok), max(0, out_tok)
        rmeta = getattr(response, "response_metadata", None)
        if isinstance(rmeta, dict):
            tok_info = rmeta.get("token_usage") or rmeta.get("usage_metadata") or {}
            if isinstance(tok_info, dict):
                in_tok = int(tok_info.get("prompt_tokens") or tok_info.get("input_tokens") or 0)
                out_tok = int(tok_info.get("completion_tokens") or tok_info.get("output_tokens") or 0)
        return max(0, in_tok), max(0, out_tok)

    def record_attempt(self, user_id: Optional[str] = None) -> None:
        """Increment daily attempted request counters globally and for `user_id` if provided."""
        with self._lock:
            self._roll_day_if_needed_locked()
            self._requests_attempted += 1
            if user_id:
                uid = str(user_id)
                self._user_daily_counts[uid] = self._user_daily_counts.get(uid, 0) + 1

    def record_success(
        self,
        response: Any,
        *,
        node_name: str,
        model: str,
        latency_ms: float = 0.0,
        user_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Record token usage and estimated USD cost for a successful LLM call, closing the circuit breaker."""
        in_tok, out_tok = self._extract_tokens(response)
        in_rate, out_rate = _estimate_token_rates(model)
        cost_usd = ((in_tok / 1_000_000.0) * in_rate) + (
            (out_tok / 1_000_000.0) * out_rate
        )
        with self._lock:
            self._roll_day_if_needed_locked()
            self._requests_succeeded += 1
            self._input_tokens += in_tok
            self._output_tokens += out_tok
            self._estimated_cost_usd = round(self._estimated_cost_usd + cost_usd, 6)
            self._circuit_open_until = 0.0
            self._circuit_reason = None
        return {
            "node": node_name,
            "model": model,
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "total_tokens": in_tok + out_tok,
            "estimated_cost_usd": round(cost_usd, 6),
            "latency_ms": round(latency_ms, 2),
        }

    def record_failure(
        self,
        exc: Exception,
        *,
        node_name: str,
        latency_ms: float = 0.0,
    ) -> str:
        """Classify an LLM exception, open the circuit breaker on quota/auth/rate/outage errors, and return the reason code."""
        reason = self.classify_error(exc)
        msg = str(exc)
        cooldown = 0
        if reason in ("quota_exceeded", "invalid_api_key"):
            cooldown = self.cooldown_seconds
            m = re.search(r"retryDelay[\"']?\s*[:=]\s*[\"']?(\d+)s", msg)
            if m:
                cooldown = max(self.cooldown_seconds, min(int(m.group(1)), 900))
        elif reason in ("rate_limited", "provider_outage"):
            cooldown = min(60, self.cooldown_seconds)

        with self._lock:
            self._roll_day_if_needed_locked()
            self._requests_fallback += 1
            self._last_error_reason = reason
            self._last_error_at = datetime.now(timezone.utc).isoformat()
            if cooldown > 0:
                self._circuit_open_until = time.monotonic() + cooldown
                self._circuit_reason = reason
                logger.warning(
                    "LLM circuit breaker opened (%s) on node=%s for %ss; switching to deterministic fallback.",
                    reason,
                    node_name,
                    cooldown,
                )
        return reason

    def record_fallback(self, reason: str) -> None:
        """Increment the daily fallback counter and record the reason and UTC timestamp."""
        with self._lock:
            self._roll_day_if_needed_locked()
            self._requests_fallback += 1
            self._last_error_reason = reason
            self._last_error_at = datetime.now(timezone.utc).isoformat()

    def get_status(self) -> Dict[str, Any]:
        """Return a thread-safe snapshot of circuit-breaker state, remaining cooldown, and daily token/cost telemetry."""
        with self._lock:
            self._roll_day_if_needed_locked()
            now = time.monotonic()
            rem = max(0, int(round(self._circuit_open_until - now))) if self._circuit_open_until > now else 0
            return {
                "usage_date_utc": self._usage_date.isoformat(),
                "circuit_state": "OPEN" if rem > 0 else "CLOSED",
                "cooldown_remaining_seconds": rem,
                "circuit_reason": self._circuit_reason if rem > 0 else None,
                "requests_attempted_today": self._requests_attempted,
                "requests_succeeded_today": self._requests_succeeded,
                "requests_fallback_today": self._requests_fallback,
                "input_tokens_today": self._input_tokens,
                "output_tokens_today": self._output_tokens,
                "total_tokens_today": self._input_tokens + self._output_tokens,
                "estimated_cost_usd_today": round(self._estimated_cost_usd, 6),
                "daily_cost_budget_usd": self.daily_cost_budget_usd,
                "cost_estimation_basis": "ESTIMATED_MODEL_TARIFF_USD_NOT_INVOICE",
                "last_error_reason": self._last_error_reason,
                "last_error_at": self._last_error_at,
            }


llm_governance = LLMGovernanceManager()


def extract_llm_response_text(resp: Any) -> str:
    """Normalizes plain string or Gemini 3/4 structured content-block outputs into clean text."""
    if resp is None:
        return ""
    content = getattr(resp, "content", resp)
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                if item.get("type") == "thinking":
                    continue
                txt = item.get("text")
                if isinstance(txt, str) and txt:
                    parts.append(txt)
        return "".join(parts).strip()
    text_attr = getattr(resp, "text", None)
    if isinstance(text_attr, str) and text_attr.strip():
        return text_attr.strip()
    return str(content).strip() if content is not None else ""


def get_llm_model_chain(settings_obj: Any) -> list[str]:
    """Returns ordered deduplicated Gemini model chain: primary LLM_MODEL followed by LLM_FALLBACK_MODELS."""
    primary = ((getattr(settings_obj, "llm_model", None) if settings_obj else None) or "gemini-4-hydrogen").strip()
    raw_fb = (getattr(settings_obj, "llm_fallback_models", "") if settings_obj else "") or ""
    chain: list[str] = [primary] if primary else []
    for item in str(raw_fb).split(","):
        m = item.strip()
        if m and m not in chain:
            chain.append(m)
    return chain or ["gemini-4-hydrogen"]


def get_nlp_llm_model_chain(settings_obj: Any) -> list[str]:
    """Returns ordered deduplicated Gemini model chain dedicated to structured NLP extraction."""
    raw = (getattr(settings_obj, "nlp_llm_models", "") if settings_obj else "") or ""
    chain: list[str] = []
    for item in str(raw).split(","):
        m = item.strip()
        if m and m not in chain:
            chain.append(m)
    return chain or get_llm_model_chain(settings_obj)


def build_chat_gemini_llm(
    settings_obj: Any,
    api_key: str,
    *,
    temperature: float = 0.2,
    model_override: Optional[str] = None,
    thinking_level_override: Optional[str] = None,
):
    """Builds a ChatGoogleGenerativeAI instance honoring configured model, thinking_level (or override), and timeout."""
    from langchain_google_genai import ChatGoogleGenerativeAI

    llm_governance.sync_from_settings(settings_obj)
    model_name = (
        model_override.strip()
        if isinstance(model_override, str) and model_override.strip()
        else ((getattr(settings_obj, "llm_model", "gemini-4-hydrogen") if settings_obj else None) or "gemini-4-hydrogen")
    )
    thinking_level = (
        thinking_level_override
        if thinking_level_override is not None
        else (getattr(settings_obj, "llm_thinking_level", "HIGH") if settings_obj else "HIGH")
    )
    kwargs: Dict[str, Any] = {
        "model": model_name,
        "google_api_key": api_key,
        "temperature": temperature,
        "timeout": float(getattr(settings_obj, "llm_timeout_seconds", 30.0) if settings_obj else 30.0),
        "max_retries": int(getattr(settings_obj, "llm_max_retries", 1) if settings_obj else 1),
    }
    if thinking_level:
        level_upper = str(thinking_level).strip().upper()
        # Normalize legacy/alias thinking levels to valid google-genai ThinkingLevel enum values
        if level_upper == "XHIGH":
            level_upper = "HIGH"
        elif level_upper not in ("THINKING_LEVEL_UNSPECIFIED", "MINIMAL", "LOW", "MEDIUM", "HIGH"):
            logger.warning("Ignoring unsupported llm_thinking_level=%r; defaulting to HIGH.", thinking_level)
            level_upper = "HIGH"
        lower_model = model_name.lower()
        if level_upper and (
            "gemini-4" in lower_model
            or "gemini-3" in lower_model
            or "gemini-helium" in lower_model
        ):
            kwargs["thinking_config"] = {"thinking_level": level_upper}
    return ChatGoogleGenerativeAI(**kwargs)
