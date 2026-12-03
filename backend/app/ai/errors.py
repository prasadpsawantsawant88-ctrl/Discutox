"""Gemini error classification.

The kind decides what the router does next:
  rate_limit      model-specific limit hit -> cooldown model, try another model
  quota_project   project-wide quota (or unclear scope) exhausted -> STOP, never switch models to dodge it
  overloaded      503 / overloaded -> try another model
  server          5xx -> brief retry, then another model
  timeout         -> retry / another model
  unavailable     404 / deprecated / not supported -> mark model unavailable
  auth            invalid key / permission -> STOP
  billing         billing required for this model -> mark ineligible, try another
  context_length  input too large -> compress or pick larger-context model
  bad_request     other 400 -> do not retry the same request
  invalid_output  response failed schema validation -> retry once or another model
  safety          blocked by safety filters -> do not retry
  budget          local budget exhausted -> STOP
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

FATAL_KINDS = {"auth", "quota_project", "budget", "safety", "bad_request", "cancelled"}
SWITCH_KINDS = {"rate_limit", "overloaded", "server", "timeout", "unavailable", "billing", "invalid_output", "context_length"}


@dataclass
class LLMError(Exception):
    kind: str
    message: str
    model: str = ""
    retry_after: float | None = None
    status: int | None = None

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"{self.kind}: {self.message}"

    @property
    def fatal(self) -> bool:
        return self.kind in FATAL_KINDS


class AllModelsFailed(Exception):
    def __init__(self, message: str, errors: list[LLMError]):
        super().__init__(message)
        self.errors = errors


_RETRY_RE = re.compile(r"retry(?:\s+in|Delay)?['\"]?\s*[:=]?\s*['\"]?(\d+(?:\.\d+)?)\s*s", re.I)


def _retry_after(message: str, details: object) -> float | None:
    blob = message + " " + (json.dumps(details, default=str) if details else "")
    m = _RETRY_RE.search(blob)
    return float(m.group(1)) if m else None


def seconds_until_quota_reset() -> float:
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("America/Los_Angeles"))
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=5, microsecond=0)
    return (midnight - now).total_seconds()


def _quota_scope(message: str, details: object) -> str:
    """Return 'model' when Google says the quota is per-model, else 'project'."""
    blob = (message + " " + (json.dumps(details, default=str) if details else "")).lower()
    if "permodel" in blob or "per_model" in blob or "per model" in blob:
        return "model"
    # Free-tier quota ids look like GenerateRequestsPerMinutePerProjectPerModel-FreeTier.
    # Without a PerModel marker we must assume the limit is shared across models.
    if "quota" in blob or "resource_exhausted" in blob or "resource exhausted" in blob:
        return "project"
    return "model"   # plain 429 "rate limit" without quota wording


def classify(exc: BaseException, model: str = "") -> LLMError:
    if isinstance(exc, LLMError):
        return exc
    code = getattr(exc, "code", None)
    status = str(getattr(exc, "status", "") or "")
    message = str(getattr(exc, "message", None) or exc)
    details = getattr(exc, "details", None)
    low = (message + " " + status).lower()

    if isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower() or "deadline" in low:
        return LLMError("timeout", message[:300], model)
    if isinstance(exc, (ConnectionError, OSError)) and code is None:
        return LLMError("server", f"network error: {message[:200]}", model)

    if code == 429 or "resource_exhausted" in low:
        retry = _retry_after(message, details)
        blob = (message + " " + (json.dumps(details, default=str) if details else "")).lower()
        norm = blob.replace(" ", "").replace("_", "").replace("-", "")
        per_day = "perday" in norm or "daily" in norm
        if "billing" in low and "enable" in low:
            return LLMError("billing", message[:300], model, retry, 429)
        # "limit: 0" on a free-tier quota means the model has no free allowance for this project.
        if re.search(r"limit:\s*0\b", blob):
            return LLMError("billing", "model has no free-tier allowance for this project", model, retry, 429)
        if _quota_scope(message, details) == "model":
            # Each model has its own free-tier bucket, so moving to another model is legitimate.
            cooldown = retry if retry is not None else (seconds_until_quota_reset() if per_day else 60.0)
            if per_day:
                cooldown = max(cooldown, seconds_until_quota_reset())
            return LLMError("rate_limit", message[:300], model, cooldown, 429)
        if per_day:
            return LLMError("quota_project", "Daily Gemini quota for this project is used up. It resets at midnight Pacific time.",
                            model, retry, 429)
        # Project-wide per-minute limit: switching models would not help (and would dodge the limit). Wait instead.
        return LLMError("rate_limit_project", message[:300], model, retry if retry is not None else 30.0, 429)
    if code in (401,) or "api key not valid" in low or "api_key_invalid" in low or "unauthenticated" in low:
        return LLMError("auth", "The Gemini API key was rejected. Check it in Settings.", model, None, code)
    if code == 403:
        if "billing" in low:
            return LLMError("billing", message[:300], model, None, 403)
        return LLMError("auth", "Permission denied for this API key/project.", model, None, 403)
    if code == 404 or "not found" in low and "model" in low or "is not supported" in low or "deprecated" in low:
        return LLMError("unavailable", message[:300], model, None, code)
    if code == 400:
        if "token" in low and ("exceed" in low or "too long" in low or "maximum" in low or "limit" in low):
            return LLMError("context_length", message[:300], model, None, 400)
        if "billing" in low or "free tier" in low:
            return LLMError("billing", message[:300], model, None, 400)
        if "safety" in low or "blocked" in low:
            return LLMError("safety", message[:300], model, None, 400)
        return LLMError("bad_request", message[:300], model, None, 400)
    if code in (503,) or "overloaded" in low or "unavailable" in low:
        return LLMError("overloaded", message[:300], model, _retry_after(message, details), code)
    if isinstance(code, int) and code >= 500:
        return LLMError("server", message[:300], model, _retry_after(message, details), code)
    return LLMError("server", message[:300], model, None, code if isinstance(code, int) else None)
