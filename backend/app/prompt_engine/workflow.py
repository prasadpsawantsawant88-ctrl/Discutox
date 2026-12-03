"""Workflow state machine: the model may recommend stages, the app enforces them."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..core.config import workflows_config


class WorkflowError(Exception):
    pass


def workflow_catalogue(allowed: list[str] | None = None) -> list[dict[str, str]]:
    wf = workflows_config()["workflows"]
    return [{"id": k, "description": v["description"]} for k, v in wf.items() if not allowed or k in allowed]


def validate_workflow_id(candidate: str | None, fallback: str, allowed: list[str] | None = None) -> tuple[str, bool]:
    """Return (workflow_id, accepted). Unknown or disallowed ids fall back deterministically."""
    wf = workflows_config()["workflows"]
    if candidate and candidate in wf and (not allowed or candidate in allowed):
        return candidate, True
    return fallback, False


@dataclass
class WorkflowRunner:
    workflow_id: str
    stage: str = "route"
    history: list[str] = field(default_factory=lambda: ["route"])
    counts: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        cfg = workflows_config()
        if self.workflow_id not in cfg["workflows"]:
            raise WorkflowError(f"unknown workflow {self.workflow_id}")
        self.transitions: dict[str, list[str]] = cfg["workflows"][self.workflow_id]["transitions"]
        self.limits: dict[str, Any] = cfg.get("limits", {})

    def allowed_next(self) -> list[str]:
        return list(self.transitions.get(self.stage, []))

    def can(self, nxt: str) -> bool:
        return nxt in self.transitions.get(self.stage, [])

    def advance(self, nxt: str) -> str:
        if not self.can(nxt):
            raise WorkflowError(f"{self.workflow_id}: transition {self.stage} -> {nxt} is not permitted")
        if len(self.history) >= int(self.limits.get("max_stage_executions", 16)):
            raise WorkflowError("stage execution limit reached")
        self.counts[nxt] = self.counts.get(nxt, 0) + 1
        if nxt == "gap_search" and self.counts[nxt] > int(self.limits.get("max_gap_rounds", 2)):
            raise WorkflowError("gap-search round limit reached")
        if nxt == "correct" and self.counts[nxt] > int(self.limits.get("max_correction_passes", 1)):
            raise WorkflowError("correction pass limit reached")
        self.stage = nxt
        self.history.append(nxt)
        return nxt

    def switch(self, workflow_id: str) -> None:
        """Change workflow before any research stage ran (route/classify/plan only)."""
        if any(s not in ("route", "classify", "plan") for s in self.history):
            raise WorkflowError("cannot switch workflow after research started")
        cfg = workflows_config()["workflows"]
        if workflow_id not in cfg:
            raise WorkflowError(f"unknown workflow {workflow_id}")
        self.workflow_id = workflow_id
        self.transitions = cfg[workflow_id]["transitions"]
        if self.stage not in self.transitions and self.stage != "route":
            # plan stage exists in every non-reuse workflow
            if self.stage not in ("classify", "plan"):
                raise WorkflowError("invalid stage after switch")
