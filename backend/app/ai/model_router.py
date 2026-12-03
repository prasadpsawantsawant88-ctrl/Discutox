"""Gemini Model Manager: task-aware selection, fallback, retries, budgets, accounting."""
from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Awaitable, Callable, Type

from pydantic import BaseModel, ValidationError

from ..core.config import get_api_key, models_config
from .errors import AllModelsFailed, LLMError
from .gemini_client import GeminiBackend, LLMBackend, LLMRequest, LLMResponse
from .model_health import ModelHealth
from .model_registry import ModelInfo, ModelRegistry
from .token_manager import estimate_tokens

log = logging.getLogger(__name__)

Emit = Callable[[str, dict[str, Any]], Awaitable[None]]


@dataclass
class RunBudget:
    max_requests: int
    used: int = 0

    @property
    def remaining(self) -> int:
        return max(0, self.max_requests - self.used)


@dataclass
class CallContext:
    run_id: str | None
    budget: RunBudget
    emit: Emit | None = None
    cancel: asyncio.Event | None = None
    route_log: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class CallSpec:
    task: str                     # router task name (models.yaml task_preferences)
    stage: str
    prompt_id: str
    prompt_version: int
    system: str
    prompt: str
    max_output_tokens: int
    requires: list[str] = field(default_factory=list)
    temperature: float = 0.3
    thinking: str = "off"
    grounding: bool = False


def _strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\s*", "", t)
        t = re.sub(r"\s*```$", "", t)
    return t


def parse_structured(text: str, schema: Type[BaseModel]) -> BaseModel:
    raw = _strip_fences(text)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            raise
        data = json.loads(m.group(0))
    return schema.model_validate(data)


class ModelRouter:
    def __init__(self, db, settings_provider: Callable[[], Any], backend: LLMBackend | None = None,
                 registry: ModelRegistry | None = None, health: ModelHealth | None = None,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep):
        self.db = db
        self.settings = settings_provider
        self.cfg = models_config()
        self.registry = registry or ModelRegistry(self.cfg)
        self.health = health or ModelHealth(self.cfg)
        self.backend: LLMBackend | None = backend
        self._sleep = sleep
        if self.backend is None and get_api_key():
            self.backend = GeminiBackend(get_api_key())

    # ------------------------------------------------------------ lifecycle
    def set_api_key(self, key: str | None) -> None:
        self.backend = GeminiBackend(key) if key else None
        self.registry = ModelRegistry(self.cfg)
        self.health = ModelHealth(self.cfg)

    @property
    def configured(self) -> bool:
        return self.backend is not None

    async def discover(self) -> dict[str, Any]:
        if not self.backend:
            return {"ok": False, "error": "No Gemini API key configured."}
        try:
            listed = await self.backend.list_models()
            n = self.registry.apply_discovery(listed)
            if n == 0:
                self.registry.discovery_error = "No compatible Gemini text models were returned for this key."
            return {"ok": n > 0, "count": n, "error": self.registry.discovery_error}
        except LLMError as err:
            self.registry.discovery_error = err.message
            return {"ok": False, "error": err.message, "kind": err.kind}

    # ------------------------------------------------------------- choosing
    def candidates_for(self, spec: CallSpec, min_input_tokens: int = 0) -> list[ModelInfo]:
        s = self.settings()
        override = (s.task_model_overrides or {}).get(spec.task) or None
        preferred = None if s.auto_model_selection else (s.preferred_model or None)
        requires = list(spec.requires) + (["grounding"] if spec.grounding else [])
        return self.registry.candidates(spec.task, requires=requires, zero_cost=s.zero_cost_mode,
                                        disabled=s.disabled_models, min_input_tokens=min_input_tokens,
                                        override=override, preferred=preferred)

    def _check_budget(self, ctx: CallContext) -> None:
        if ctx.cancel is not None and ctx.cancel.is_set():
            raise LLMError("cancelled", "research cancelled")
        if ctx.budget.remaining <= 0:
            raise LLMError("budget", "The AI request budget for this research run is used up.")
        s = self.settings()
        if self.db.requests_today() >= s.daily_request_budget:
            raise LLMError("budget", f"Daily local request budget ({s.daily_request_budget}) reached. Raise it in Settings or try tomorrow.")

    async def _note(self, ctx: CallContext, event: str, data: dict[str, Any]) -> None:
        ctx.route_log.append({"event": event, **data, "ts": round(time.time(), 2)})
        if ctx.emit:
            await ctx.emit(event, data)

    def _record(self, ctx: CallContext, spec: CallSpec, model: str, *, ok: bool, kind: str | None,
                latency_ms: int, resp: LLMResponse | None, est_in: int) -> None:
        self.db.record_usage(
            run_id=ctx.run_id, model=model, stage=spec.stage, prompt_id=spec.prompt_id,
            prompt_version=spec.prompt_version,
            input_tokens=resp.input_tokens if resp else (est_in if kind not in ("auth",) else 0),
            output_tokens=resp.output_tokens if resp else 0,
            estimated=resp.estimated if resp else True, success=ok, error_kind=kind,
            latency_ms=latency_ms, grounding=spec.grounding)

    async def _backoff(self, attempt: int, hint: float | None = None) -> None:
        r = self.cfg.get("retry", {})
        base = float(r.get("base_backoff_seconds", 1.0))
        cap = float(r.get("max_backoff_seconds", 12.0))
        delay = hint if hint is not None else min(cap, base * (2 ** attempt))
        await self._sleep(min(cap, delay) + random.uniform(0, 0.4))

    # ------------------------------------------------------------ core loop
    async def _run(self, spec: CallSpec, ctx: CallContext,
                   attempt_fn: Callable[[LLMRequest], Awaitable[Any]]) -> tuple[Any, ModelInfo]:
        if not self.backend:
            raise LLMError("auth", "No Gemini API key configured. Add one in Settings.")
        s = self.settings()
        rcfg = self.cfg.get("retry", {})
        max_attempts = int(s.max_attempts_per_call or rcfg.get("max_attempts_per_call", 4))
        same_retries = int(rcfg.get("same_model_retries", 1))
        max_wait = float(rcfg.get("max_provider_retry_delay_seconds", 20))
        est_in = estimate_tokens(spec.system + spec.prompt)
        min_input = 0
        errors: list[LLMError] = []
        tried: dict[str, int] = {}
        previous: str | None = None
        force_model: str | None = None
        attempt = 0
        candidates = self.candidates_for(spec)
        if not candidates:
            raise AllModelsFailed(self._no_model_message(spec), [])

        while attempt < max_attempts:
            pool = [m for m in self.candidates_for(spec, min_input) if self.health.is_available(m.id)]
            if not pool:
                break
            # a transient error retries the same model once; otherwise prefer untried models in router order
            model = next((m for m in pool if m.id == force_model), None)
            force_model = None
            if model is None:
                model = next((m for m in pool if tried.get(m.id, 0) == 0), None)
            if model is None:
                model = next((m for m in pool if tried.get(m.id, 0) <= same_retries), None)
            if model is None:
                break
            wait = self.health.rpm_wait(model.id, model.local_rpm)
            if wait > 0:
                if wait <= 8:
                    await self._sleep(wait)
                else:
                    tried[model.id] = 99
                    await self._note(ctx, "model_skipped", {"stage": spec.stage, "model": model.id,
                                                            "reason": f"local pacing ({wait:.0f}s)"})
                    continue
            self._check_budget(ctx)
            if previous and previous != model.id:
                await self._note(ctx, "model_fallback", {"stage": spec.stage, "from": previous, "to": model.id,
                                                         "reason": errors[-1].kind if errors else "unavailable"})
            elif not previous:
                await self._note(ctx, "model_selected", {"stage": spec.stage, "model": model.id,
                                                         "prompt": f"{spec.prompt_id}@v{spec.prompt_version}"})
            previous = model.id
            tried[model.id] = tried.get(model.id, 0) + 1
            attempt += 1
            ctx.budget.used += 1
            self.health.note_call(model.id)
            req = LLMRequest(model=model.id, prompt=spec.prompt, system=spec.system, json_schema=None,
                             max_output_tokens=spec.max_output_tokens, temperature=spec.temperature,
                             grounding=spec.grounding, thinking=spec.thinking,
                             timeout_s=float(s.request_timeout_seconds))
            t0 = time.perf_counter()
            try:
                result, resp = await attempt_fn(req)
            except LLMError as err:
                err.model = err.model or model.id
                latency = int((time.perf_counter() - t0) * 1000)
                self._record(ctx, spec, model.id, ok=False, kind=err.kind, latency_ms=latency,
                             resp=getattr(err, "partial", None), est_in=est_in)
                errors.append(err)
                log.warning("model call failed", extra={"run_id": ctx.run_id, "model": model.id, "stage": spec.stage,
                                                        "error_kind": err.kind, "latency_ms": latency})
                if err.kind == "cancelled":
                    raise
                if err.kind in ("auth", "quota_project", "safety", "bad_request", "budget"):
                    raise
                if err.kind == "rate_limit_project":
                    if err.retry_after is not None and err.retry_after <= max_wait and attempt < max_attempts:
                        await self._note(ctx, "rate_limited", {"stage": spec.stage, "wait_s": round(err.retry_after)})
                        await self._sleep(err.retry_after)
                        tried[model.id] = 0
                        continue
                    raise LLMError("quota_project", "Gemini project rate limit reached. Please wait a minute and retry.",
                                   model.id, err.retry_after, 429)
                self.health.record_failure(model.id, err.kind, err.message, err.retry_after)
                if err.kind == "unavailable":
                    self.registry.mark_unavailable(model.id)
                elif err.kind == "billing":
                    self.registry.mark_billing_required(model.id)
                elif err.kind == "context_length":
                    min_input = int(est_in * 1.25)
                    tried[model.id] = 99
                elif err.kind in ("server", "timeout") and tried[model.id] <= same_retries:
                    await self._backoff(tried[model.id] - 1, err.retry_after if (err.retry_after or 99) <= max_wait else None)
                    force_model = model.id
                elif err.kind == "invalid_output":
                    pass
                else:
                    tried[model.id] = 99       # switch model for rate limits / overload
                continue
            latency = int((time.perf_counter() - t0) * 1000)
            self._record(ctx, spec, model.id, ok=True, kind=None, latency_ms=latency, resp=resp, est_in=est_in)
            self.health.record_success(model.id, latency)
            ctx.route_log.append({"event": "model_used", "stage": spec.stage, "model": model.id,
                                  "prompt": f"{spec.prompt_id}@v{spec.prompt_version}",
                                  "input_tokens": resp.input_tokens, "output_tokens": resp.output_tokens,
                                  "estimated": resp.estimated, "latency_ms": latency})
            return result, model

        if errors and all(e.kind == "context_length" for e in errors):
            raise LLMError("context_length", "Input too large for every eligible model.")
        raise AllModelsFailed(self._failure_message(spec, errors), errors)

    def _no_model_message(self, spec: CallSpec) -> str:
        s = self.settings()
        if s.zero_cost_mode:
            return ("No free-tier Gemini model is available for this task. Check your API key in Settings, "
                    "or wait for cooling-down models to recover.")
        return "No eligible Gemini model is available for this task."

    def _failure_message(self, spec: CallSpec, errors: list[LLMError]) -> str:
        if not errors:
            waits = [self.health.cooldown_remaining(m.id) for m in self.candidates_for(spec)]
            waits = [w for w in waits if w > 0]
            if waits:
                return f"All eligible Gemini models are cooling down after errors. Try again in about {int(min(waits)) + 1}s."
            return self._no_model_message(spec)
        kinds = ", ".join(sorted({e.kind for e in errors}))
        return f"Every eligible Gemini model failed for the '{spec.stage}' step ({kinds})."

    # ------------------------------------------------------------- public API
    async def generate_structured(self, spec: CallSpec, schema: Type[BaseModel], ctx: CallContext) -> tuple[BaseModel, str]:
        json_schema = schema.model_json_schema()

        async def attempt(req: LLMRequest):
            req.json_schema = json_schema
            resp = await self.backend.generate(req)  # type: ignore[union-attr]
            try:
                return parse_structured(resp.text, schema), resp
            except (ValidationError, json.JSONDecodeError, ValueError) as exc:
                err = LLMError("invalid_output", f"schema validation failed: {str(exc)[:160]}", req.model)
                err.partial = resp  # type: ignore[attr-defined]
                raise err from exc

        result, model = await self._run(spec, ctx, attempt)
        return result, model.id

    async def generate_text(self, spec: CallSpec, ctx: CallContext) -> tuple[str, str, dict | None]:
        async def attempt(req: LLMRequest):
            resp = await self.backend.generate(req)  # type: ignore[union-attr]
            if not resp.text.strip():
                err = LLMError("invalid_output", "empty response", req.model)
                err.partial = resp  # type: ignore[attr-defined]
                raise err
            return resp, resp

        resp, model = await self._run(spec, ctx, attempt)
        return resp.text, model.id, resp.grounding

    async def stream_text(self, spec: CallSpec, ctx: CallContext,
                          on_delta: Callable[[str], Awaitable[None]],
                          on_reset: Callable[[str], Awaitable[None]]) -> tuple[str, str]:
        """Stream text; if a model fails mid-stream the partial answer is discarded (on_reset)
        and the fallback model starts over, so answers from two models are never concatenated."""

        async def attempt(req: LLMRequest):
            started = False
            final = None
            try:
                async for chunk in self.backend.stream(req):  # type: ignore[union-attr]
                    if ctx.cancel is not None and ctx.cancel.is_set():
                        raise LLMError("cancelled", "research cancelled", req.model)
                    if chunk.text:
                        started = True
                        await on_delta(chunk.text)
                    if chunk.final:
                        final = chunk.final
            except LLMError as err:
                if started and err.kind != "cancelled":
                    await on_reset(f"{req.model} stopped mid-answer ({err.kind}); regenerating")
                raise
            if final is None:
                if started:
                    await on_reset("stream ended unexpectedly; regenerating")
                raise LLMError("server", "stream ended without completion", req.model)
            return final, final

        final, model = await self._run(spec, ctx, attempt)
        return final.text, model.id

    def status(self) -> dict[str, Any]:
        s = self.settings()
        return {
            "configured": self.configured,
            "discovered_at": self.registry.discovered_at,
            "discovery_error": self.registry.discovery_error,
            "zero_cost_mode": s.zero_cost_mode,
            "models": [
                {**m, "eligible": (m["available"] and (not s.zero_cost_mode or (m["free_tier"] and not m["billing_required"]))
                                   and m["id"] not in s.disabled_models),
                 "health": self.health.snapshot().get(m["id"], {"status": "healthy", "calls": 0}),
                 "requests_today": self.db.requests_today_by_model().get(m["id"], 0)}
                for m in self.registry.snapshot()
            ],
            "task_preferences": self.cfg.get("task_preferences", {}),
        }
