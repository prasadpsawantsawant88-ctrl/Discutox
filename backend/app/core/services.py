"""Application wiring (single place where concrete providers are chosen)."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from ..ai.model_router import CallContext, ModelRouter
from ..connectors.public_apis import CONNECTORS
from ..extraction.fetcher import Fetcher
from ..prompt_engine.registry import PromptRegistry
from ..providers.ddgs_provider import DdgsProvider
from ..providers.gemini_grounding import GeminiGroundingProvider
from ..providers.searxng import SearxngProvider
from ..research.orchestrator import Services
from ..storage.db import Database
from .settings import UserSettings, load_settings


@dataclass
class AppState:
    db: Database
    prompts: PromptRegistry
    router: ModelRouter
    runs: dict[str, tuple[asyncio.Task, asyncio.Event]] = field(default_factory=dict)
    searx_ok: bool | None = None
    _settings_cache: UserSettings | None = None
    _ddgs: DdgsProvider = field(default_factory=DdgsProvider)

    def settings(self) -> UserSettings:
        if self._settings_cache is None:
            self._settings_cache = load_settings(self.db)
        return self._settings_cache

    def invalidate_settings(self) -> None:
        self._settings_cache = None

    async def check_searxng(self) -> bool:
        s = self.settings()
        if "searxng" not in s.search_providers or not s.searxng_url:
            self.searx_ok = False
        else:
            self.searx_ok = await SearxngProvider(s.searxng_url, timeout=3).healthy()
        return bool(self.searx_ok)

    def search_providers(self, ctx: CallContext) -> list[Any]:
        s = self.settings()
        out: list[Any] = []
        for name in s.search_providers:
            if name == "searxng" and s.searxng_url and self.searx_ok:
                out.append(SearxngProvider(s.searxng_url))
            elif name == "ddgs":
                out.append(self._ddgs)
        if s.gemini_grounding and self.router.configured:
            # grounding only discovers URLs; it is billed per request on some tiers, so it is opt-in
            out.append(GeminiGroundingProvider(self.router, ctx))
        return out

    def connectors(self) -> dict[str, Any]:
        return {k: cls() for k, cls in CONNECTORS.items()}

    def fetcher(self) -> Fetcher:
        return Fetcher(respect_robots=self.settings().respect_robots)

    def services(self) -> Services:
        return Services(db=self.db, router=self.router, prompts=self.prompts, settings=self.settings,
                        search_providers=self.search_providers, connectors=self.connectors,
                        fetcher_factory=self.fetcher)


def build_state(db: Database | None = None) -> AppState:
    db = db or Database()
    holder: dict[str, AppState] = {}
    prompts = PromptRegistry()
    router = ModelRouter(db, lambda: holder["s"].settings())
    state = AppState(db=db, prompts=prompts, router=router)
    holder["s"] = state
    return state
