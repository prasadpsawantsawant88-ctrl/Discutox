"""Dynamic Gemini model registry.

Models are discovered from the API key at runtime. Rules from config/models.yaml
assign each discovered id a category (lite/flash/pro), capabilities and a
free-tier flag. Nothing here hardcodes a single model.
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from ..core.config import models_config

log = logging.getLogger(__name__)

CATEGORY_RANK = {"lite": 0, "flash": 1, "pro": 2}


@dataclass
class ModelInfo:
    id: str
    category: str
    version: float
    display_name: str = ""
    preview: bool = False
    experimental: bool = False
    free_tier: bool = False
    capabilities: list[str] = field(default_factory=list)
    input_token_limit: int = 0
    output_token_limit: int = 0
    local_rpm: int = 5
    source: str = "seed"            # discovered | seed | manual
    available: bool = True          # False after 404 / deprecated
    billing_required: bool = False  # set when Google says the model has no free allowance

    def supports(self, caps: list[str]) -> bool:
        return all(c in self.capabilities for c in caps)

    def sort_key(self) -> tuple:
        # Stable before preview (previews have tighter, changeable limits), then newest version.
        return (self.preview, -self.version, self.id)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _version(text: str) -> float:
    try:
        parts = text.split(".")
        return float(parts[0] + "." + "".join(parts[1:])) if len(parts) > 1 else float(parts[0])
    except ValueError:
        return 0.0


def describe_model(model_id: str, cfg: dict[str, Any] | None = None) -> ModelInfo | None:
    cfg = cfg or models_config()
    mid = model_id.removeprefix("models/")
    low = mid.lower()
    if any(frag in low for frag in cfg.get("exclude_fragments", [])):
        return None
    experimental = "exp" in low.split("-") or "-exp" in low
    preview = "preview" in low
    if experimental and not cfg.get("allow_experimental", False):
        return None
    if preview and not cfg.get("allow_preview", True):
        return None
    for fam in cfg.get("families", []):
        m = re.search(fam["pattern"], low)
        if m:
            return ModelInfo(
                id=mid,
                category=fam["category"],
                version=_version(m.group("ver")),
                preview=preview,
                experimental=experimental,
                free_tier=bool(fam.get("free_tier", False)),
                capabilities=list(fam.get("capabilities", [])),
                local_rpm=int(fam.get("local_rpm", 5)),
            )
    return None


class ModelRegistry:
    def __init__(self, cfg: dict[str, Any] | None = None):
        self.cfg = cfg or models_config()
        self.models: dict[str, ModelInfo] = {}
        self.discovered_at: float | None = None
        self.discovery_error: str | None = None
        self.load_seed()

    def load_seed(self) -> None:
        for mid in self.cfg.get("seed_models", []):
            info = describe_model(mid, self.cfg)
            if info and mid not in self.models:
                info.source = "seed"
                self.models[mid] = info

    def apply_discovery(self, listed: list[Any]) -> int:
        """`listed` items need .name, .supported_actions, .input_token_limit, .output_token_limit, .display_name."""
        found: dict[str, ModelInfo] = {}
        for m in listed:
            actions = getattr(m, "supported_actions", None) or []
            if actions and "generateContent" not in actions:
                continue
            info = describe_model(getattr(m, "name", ""), self.cfg)
            if not info:
                continue
            info.source = "discovered"
            info.display_name = getattr(m, "display_name", "") or info.id
            info.input_token_limit = int(getattr(m, "input_token_limit", 0) or 0)
            info.output_token_limit = int(getattr(m, "output_token_limit", 0) or 0)
            prev = self.models.get(info.id)
            if prev and prev.billing_required:
                info.billing_required = True
            found[info.id] = info
        if found:
            self.models = found
            self.discovered_at = time.time()
            self.discovery_error = None
        return len(found)

    def mark_unavailable(self, model_id: str) -> None:
        if model_id in self.models:
            self.models[model_id].available = False

    def mark_billing_required(self, model_id: str) -> None:
        if model_id in self.models:
            self.models[model_id].billing_required = True

    def get(self, model_id: str) -> ModelInfo | None:
        return self.models.get(model_id)

    def eligible(self, *, zero_cost: bool, disabled: list[str] | None = None) -> list[ModelInfo]:
        disabled = set(disabled or [])
        out = []
        for m in self.models.values():
            if not m.available or m.id in disabled:
                continue
            if zero_cost and (not m.free_tier or m.billing_required):
                continue
            out.append(m)
        return sorted(out, key=lambda m: (CATEGORY_RANK.get(m.category, 9), *m.sort_key()))

    def candidates(self, task: str, *, requires: list[str], zero_cost: bool, disabled: list[str] | None = None,
                   min_input_tokens: int = 0, override: str | None = None, preferred: str | None = None) -> list[ModelInfo]:
        """Ordered list of models to try for a task: cheapest preferred category first."""
        prefs: list[str] = self.cfg.get("task_preferences", {}).get(task) or ["flash", "lite", "pro"]
        pool = [m for m in self.eligible(zero_cost=zero_cost, disabled=disabled) if m.supports(requires)]
        if min_input_tokens:
            pool = [m for m in pool if not m.input_token_limit or m.input_token_limit >= min_input_tokens]
        ordered: list[ModelInfo] = []
        for pinned in (override, preferred):
            if pinned:
                hit = next((m for m in pool if m.id == pinned), None)
                if hit and hit not in ordered:
                    ordered.append(hit)
        for cat in prefs:
            for m in sorted((m for m in pool if m.category == cat), key=ModelInfo.sort_key):
                if m not in ordered:
                    ordered.append(m)
        # Anything left (categories not in prefs) goes last as a final fallback.
        for m in pool:
            if m not in ordered:
                ordered.append(m)
        return ordered

    def snapshot(self) -> list[dict[str, Any]]:
        return [m.to_dict() for m in sorted(self.models.values(), key=lambda m: (CATEGORY_RANK.get(m.category, 9), *m.sort_key()))]
