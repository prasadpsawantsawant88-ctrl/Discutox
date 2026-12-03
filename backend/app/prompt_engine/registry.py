"""Prompt registry: loads prompts/registry.yaml, validates metadata, renders templates."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..core.config import PROMPTS_DIR, workflows_config
from .schemas import SCHEMAS

VAR_RE = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")


class PromptError(Exception):
    pass


@dataclass
class PromptSpec:
    id: str
    version: int
    file: str
    kind: str
    text: str
    stage: str | None = None
    task: str | None = None
    purpose: str = ""
    inputs: list[str] = field(default_factory=list)
    output_schema: str = "text"
    max_input_tokens: int = 4000
    max_output_tokens: int = 800
    requires: list[str] = field(default_factory=list)
    next_stages: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    status: str = "stable"
    checksum: str = ""

    def section(self, name: str) -> str:
        """Return a '## name' section of a module (category guidance)."""
        m = re.search(rf"^##\s*{re.escape(name)}\s*$(.*?)(?=^##\s|\Z)", self.text, re.M | re.S)
        return m.group(1).strip() if m else ""

    def catalogue_entry(self) -> dict[str, Any]:
        return {"id": self.id, "version": self.version, "kind": self.kind, "stage": self.stage, "task": self.task,
                "purpose": self.purpose, "categories": self.categories, "inputs": self.inputs,
                "output_schema": self.output_schema, "max_input_tokens": self.max_input_tokens,
                "max_output_tokens": self.max_output_tokens, "status": self.status, "checksum": self.checksum}


class PromptRegistry:
    def __init__(self, root: Path | None = None):
        self.root = Path(root or PROMPTS_DIR)
        self.prompts: dict[str, PromptSpec] = {}
        self.core: dict[str, PromptSpec] = {}
        self.load()

    def load(self) -> None:
        data = yaml.safe_load((self.root / "registry.yaml").read_text(encoding="utf-8"))
        stages = set(workflows_config().get("stages", []))
        prompts: dict[str, PromptSpec] = {}
        core: dict[str, PromptSpec] = {}
        for raw in data.get("core", []):
            core[raw["id"]] = self._build(raw)
        for raw in data.get("prompts", []):
            spec = self._build(raw)
            if spec.id in prompts or spec.id in core:
                raise PromptError(f"duplicate prompt id {spec.id}")
            if spec.kind == "task":
                if spec.stage not in stages:
                    raise PromptError(f"{spec.id}: unknown stage {spec.stage}")
                bad = [s for s in spec.next_stages if s not in stages]
                if bad:
                    raise PromptError(f"{spec.id}: unknown next stages {bad}")
                if spec.output_schema != "text" and spec.output_schema not in SCHEMAS:
                    raise PromptError(f"{spec.id}: unknown output schema {spec.output_schema}")
                used = set(VAR_RE.findall(spec.text))
                missing = used - set(spec.inputs)
                if missing:
                    raise PromptError(f"{spec.id}: template uses undeclared inputs {sorted(missing)}")
            prompts[spec.id] = spec
        self.prompts, self.core = prompts, core

    def _build(self, raw: dict[str, Any]) -> PromptSpec:
        path = (self.root / raw["file"]).resolve()
        if self.root.resolve() not in path.parents:
            raise PromptError(f"prompt file outside prompts dir: {raw['file']}")
        text = path.read_text(encoding="utf-8").strip()
        known = {k: raw[k] for k in PromptSpec.__dataclass_fields__ if k in raw and k not in ("text", "checksum")}
        return PromptSpec(text=text, checksum=hashlib.sha256(text.encode()).hexdigest()[:12], **known)

    def get(self, pid: str) -> PromptSpec:
        spec = self.prompts.get(pid)
        if spec is None:
            raise PromptError(f"unregistered prompt id: {pid!r}")
        return spec

    def module_for(self, category: str) -> PromptSpec:
        for spec in self.prompts.values():
            if spec.kind == "module" and category in spec.categories:
                return spec
        return self.get("mod_general")

    def core_text(self, *ids: str) -> str:
        return "\n\n".join(self.core[i].text for i in ids if i in self.core)

    def render(self, pid: str, variables: dict[str, Any], *, stage: str) -> tuple[PromptSpec, str]:
        spec = self.get(pid)
        if spec.kind != "task":
            raise PromptError(f"{pid} is a {spec.kind}, not a task prompt")
        if spec.stage != stage:
            raise PromptError(f"{pid} is registered for stage {spec.stage!r}, not {stage!r}")
        if spec.status != "stable":
            raise PromptError(f"{pid} is {spec.status}; experimental prompts are not auto-selected")
        missing = [k for k in spec.inputs if k not in variables]
        if missing:
            raise PromptError(f"{pid}: missing inputs {missing}")

        def sub(m: re.Match) -> str:
            val = variables.get(m.group(1), "")
            return str(val) if val is not None else ""

        return spec, VAR_RE.sub(sub, spec.text)

    def catalogue(self) -> list[dict[str, Any]]:
        return [p.catalogue_entry() for p in self.prompts.values()] + [c.catalogue_entry() for c in self.core.values()]
