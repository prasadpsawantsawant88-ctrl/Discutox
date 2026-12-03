"""Gemini Google Search grounding as an optional discovery provider.

Off by default: grounding is billed separately from inference on some tiers and
is never assumed free. When enabled, it only DISCOVERS URLs (from grounding
metadata). Those URLs then go through the same retrieval and citation pipeline;
we never cite the model's grounded prose. Grounding calls count against the
research run's AI request budget.
"""
from __future__ import annotations

from ..ai.model_router import CallContext, CallSpec, ModelRouter
from ..evidence.models import Candidate
from .base import SearchError, SearchRequest

PROMPT = ("Find public online discussions (forums, Q&A threads, reviews, social posts) about: {q}\n"
          "Reply with one short line listing what you searched for.")


class GeminiGroundingProvider:
    name = "gemini_grounding"

    def __init__(self, router: ModelRouter, ctx: CallContext):
        self.router, self.ctx = router, ctx

    async def healthy(self) -> bool:
        return self.router.configured

    async def search(self, req: SearchRequest) -> list[Candidate]:
        spec = CallSpec(task="grounded_search", stage="search", prompt_id="grounded_search", prompt_version=1,
                        system="", prompt=PROMPT.format(q=req.query), max_output_tokens=120, grounding=True)
        try:
            _, _, meta = await self.router.generate_text(spec, self.ctx)
        except Exception as exc:
            raise SearchError(self.name, "error", str(exc)[:160]) from exc
        out = []
        for ch in (meta or {}).get("chunks", [])[: req.max_results]:
            # grounding chunk URIs are Google redirect links; the fetcher resolves them (SSRF-checked)
            out.append(Candidate(url=ch["uri"], title=ch.get("title", ""), snippet="", provider=self.name,
                                 query=req.query, meta={"grounding_redirect": True}))
        return out
