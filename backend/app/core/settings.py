"""User-editable settings (stored in SQLite) with validated defaults."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from .config import budgets_config, env


class UserSettings(BaseModel):
    zero_cost_mode: bool = True
    default_depth: Literal["quick", "deep", "comprehensive"] = "quick"
    auto_model_selection: bool = True
    preferred_model: str = ""                         # used first for synthesis when auto is off
    disabled_models: list[str] = Field(default_factory=list)
    task_model_overrides: dict[str, str] = Field(default_factory=dict)   # task -> model id
    daily_request_budget: int = Field(default_factory=lambda: int(budgets_config().get("daily_ai_request_budget", 200)))
    request_timeout_seconds: int = 60
    max_attempts_per_call: int = 4
    search_providers: list[str] = Field(default_factory=lambda: ["searxng", "ddgs"])
    searxng_url: str = Field(default_factory=lambda: env("SEARXNG_URL", "http://127.0.0.1:8888"))
    enable_connectors: list[str] = Field(default_factory=lambda: ["hackernews", "stackexchange", "lemmy", "bluesky", "github"])
    gemini_grounding: bool = False                    # off by default: grounding may not be free
    default_language: str = "en"
    retention_days: int = 0                           # 0 = keep forever
    answer_style: Literal["balanced", "concise", "detailed"] = "balanced"
    respect_robots: bool = True
    debug_prompts: bool = False                       # local-only prompt debugging in the log

    @field_validator("daily_request_budget")
    @classmethod
    def _budget(cls, v: int) -> int:
        return max(1, min(v, 100_000))

    @field_validator("request_timeout_seconds")
    @classmethod
    def _timeout(cls, v: int) -> int:
        return max(10, min(v, 300))

    @field_validator("max_attempts_per_call")
    @classmethod
    def _attempts(cls, v: int) -> int:
        return max(1, min(v, 8))

    @field_validator("searxng_url")
    @classmethod
    def _searx(cls, v: str) -> str:
        v = v.strip().rstrip("/")
        if v and not v.startswith(("http://", "https://")):
            raise ValueError("SearXNG URL must start with http:// or https://")
        return v


def load_settings(db) -> UserSettings:
    stored = db.get_setting("user_settings", {}) or {}
    try:
        return UserSettings(**stored)
    except Exception:
        return UserSettings()


def save_settings(db, patch: dict[str, Any]) -> UserSettings:
    current = load_settings(db).model_dump()
    current.update({k: v for k, v in patch.items() if k in UserSettings.model_fields})
    validated = UserSettings(**current)
    db.set_setting("user_settings", validated.model_dump())
    return validated
