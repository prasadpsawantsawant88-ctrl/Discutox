"""Thin async wrapper over the official google-genai SDK.

The router talks to an `LLMBackend`; tests substitute a fake backend so the
fallback logic can be exercised without network access.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Protocol

from .errors import LLMError, classify
from .token_manager import estimate_tokens

log = logging.getLogger(__name__)


@dataclass
class LLMRequest:
    model: str
    prompt: str
    system: str = ""
    json_schema: dict[str, Any] | None = None
    max_output_tokens: int = 800
    temperature: float = 0.3
    grounding: bool = False
    thinking: str = "off"            # off | low | default
    timeout_s: float = 60.0


@dataclass
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    estimated: bool = False
    grounding: dict[str, Any] | None = None
    finish_reason: str | None = None


@dataclass
class StreamChunk:
    text: str = ""
    final: LLMResponse | None = None


class LLMBackend(Protocol):
    async def list_models(self) -> list[Any]: ...
    async def generate(self, req: LLMRequest) -> LLMResponse: ...
    def stream(self, req: LLMRequest) -> AsyncIterator[StreamChunk]: ...


def _thinking_config(types, model: str, mode: str):
    if mode == "default":
        return None
    low = model.lower()
    if low.startswith("gemini-2.5"):
        if "pro" in low:
            return types.ThinkingConfig(thinking_budget=128)     # Pro cannot fully disable thinking
        return types.ThinkingConfig(thinking_budget=0 if mode == "off" else 512)
    if low.startswith("gemini-2.0") or low.startswith("gemini-1"):
        return None
    # Gemini 3+ uses thinking levels
    return types.ThinkingConfig(thinking_level="low")


def _grounding_summary(resp: Any) -> dict[str, Any] | None:
    try:
        cand = resp.candidates[0]
        gm = getattr(cand, "grounding_metadata", None)
        if not gm:
            return None
        chunks = []
        for ch in gm.grounding_chunks or []:
            web = getattr(ch, "web", None)
            if web and getattr(web, "uri", None):
                chunks.append({"uri": web.uri, "title": getattr(web, "title", "") or ""})
        return {"queries": list(gm.web_search_queries or []), "chunks": chunks}
    except Exception:  # pragma: no cover - defensive
        return None


class GeminiBackend:
    def __init__(self, api_key: str, http_client: Any = None):
        from google import genai
        from google.genai import types

        self._types = types
        opts: dict[str, Any] = {}
        if http_client is not None:          # tests inject an httpx mock transport
            opts["httpx_async_client"] = http_client
        try:
            opts["retry_options"] = types.HttpRetryOptions(attempts=1)   # our router owns retries
        except Exception:  # pragma: no cover - older SDKs
            pass
        self._custom_client = http_client is not None
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(**opts) if opts else None)

    async def list_models(self) -> list[Any]:
        try:
            pager = await self._client.aio.models.list()
            out = []
            async for m in pager:
                out.append(m)
            return out
        except Exception as exc:
            raise classify(exc) from exc

    def _config(self, req: LLMRequest, thinking: bool = True):
        t = self._types
        cfg: dict[str, Any] = {
            "max_output_tokens": req.max_output_tokens,
            "temperature": req.temperature,
        }
        if not self._custom_client:
            cfg["http_options"] = t.HttpOptions(timeout=int(req.timeout_s * 1000))
        if req.system:
            cfg["system_instruction"] = req.system
        if req.json_schema is not None:
            cfg["response_mime_type"] = "application/json"
            cfg["response_json_schema"] = req.json_schema
        if req.grounding:
            cfg["tools"] = [t.Tool(google_search=t.GoogleSearch())]
        if thinking:
            tc = _thinking_config(t, req.model, req.thinking)
            if tc is not None:
                cfg["thinking_config"] = tc
        return t.GenerateContentConfig(**cfg)

    async def generate(self, req: LLMRequest) -> LLMResponse:
        for use_thinking in (True, False):
            try:
                resp = await asyncio.wait_for(
                    self._client.aio.models.generate_content(model=req.model, contents=req.prompt,
                                                             config=self._config(req, use_thinking)),
                    timeout=req.timeout_s + 5)
                return self._to_response(resp, req)
            except asyncio.TimeoutError as exc:
                raise LLMError("timeout", f"no response within {req.timeout_s:.0f}s", req.model) from exc
            except Exception as exc:
                err = classify(exc, req.model)
                if use_thinking and err.kind == "bad_request" and "thinking" in err.message.lower():
                    continue        # model rejects our thinking config: retry once without it
                raise err from exc
        raise LLMError("bad_request", "request rejected", req.model)  # pragma: no cover

    def _to_response(self, resp: Any, req: LLMRequest) -> LLMResponse:
        text = ""
        finish = None
        try:
            text = resp.text or ""
        except Exception:
            text = ""
        try:
            finish = str(resp.candidates[0].finish_reason) if resp.candidates else None
        except Exception:
            pass
        if not text and finish and "SAFETY" in finish.upper():
            raise LLMError("safety", "response blocked by safety filters", req.model)
        um = getattr(resp, "usage_metadata", None)
        if um and (um.prompt_token_count or um.candidates_token_count):
            inp = int(um.prompt_token_count or 0)
            out = int(um.candidates_token_count or 0) + int(getattr(um, "thoughts_token_count", 0) or 0)
            est = False
        else:
            inp, out, est = estimate_tokens(req.system + req.prompt), estimate_tokens(text), True
        return LLMResponse(text=text, input_tokens=inp, output_tokens=out, estimated=est,
                           grounding=_grounding_summary(resp) if req.grounding else None, finish_reason=finish)

    async def stream(self, req: LLMRequest) -> AsyncIterator[StreamChunk]:
        parts: list[str] = []
        last = None
        try:
            it = await self._client.aio.models.generate_content_stream(
                model=req.model, contents=req.prompt, config=self._config(req, True))
            async for chunk in it:
                last = chunk
                try:
                    t = chunk.text or ""
                except Exception:
                    t = ""
                if t:
                    parts.append(t)
                    yield StreamChunk(text=t)
        except LLMError:
            raise
        except Exception as exc:
            raise classify(exc, req.model) from exc
        text = "".join(parts)
        um = getattr(last, "usage_metadata", None) if last is not None else None
        if um and (um.prompt_token_count or um.candidates_token_count):
            final = LLMResponse(text, int(um.prompt_token_count or 0),
                                int(um.candidates_token_count or 0) + int(getattr(um, "thoughts_token_count", 0) or 0))
        else:
            final = LLMResponse(text, estimate_tokens(req.system + req.prompt), estimate_tokens(text), estimated=True)
        if not text:
            raise LLMError("server", "empty streamed response", req.model)
        yield StreamChunk(final=final)
