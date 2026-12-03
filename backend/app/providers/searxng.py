"""Self-hosted SearXNG provider (preferred general search).

SearXNG aggregates upstream engines; upstreams can rate-limit or fail, so empty
results are reported as such rather than treated as 'no discussion exists'.
Requires the JSON format to be enabled (infrastructure/searxng/settings.yml does this).
"""
from __future__ import annotations

import httpx

from ..core.config import USER_AGENT
from ..evidence.models import Candidate
from .base import SearchError, SearchRequest, build_query

TIME_MAP = {"day": "day", "week": "week", "month": "month", "year": "year"}


class SearxngProvider:
    name = "searxng"

    def __init__(self, base_url: str, timeout: float = 12.0, client: httpx.AsyncClient | None = None):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client = client

    async def _client_get(self, path: str, params: dict) -> httpx.Response:
        if self._client:
            return await self._client.get(self.base_url + path, params=params)
        async with httpx.AsyncClient(timeout=self.timeout, headers={"User-Agent": USER_AGENT}) as c:
            return await c.get(self.base_url + path, params=params)

    async def healthy(self) -> bool:
        if not self.base_url:
            return False
        try:
            r = await self._client_get("/healthz", {})
            return r.status_code == 200
        except Exception:
            return False

    async def search(self, req: SearchRequest) -> list[Candidate]:
        params = {"q": build_query(req), "format": "json", "categories": "general", "safesearch": 1,
                  "language": req.language or "en"}
        if req.time_range in TIME_MAP:
            params["time_range"] = TIME_MAP[req.time_range]
        try:
            r = await self._client_get("/search", params)
        except httpx.HTTPError as exc:
            raise SearchError(self.name, "unavailable", type(exc).__name__) from exc
        if r.status_code == 403:
            raise SearchError(self.name, "config", "JSON format disabled in SearXNG settings")
        if r.status_code == 429:
            raise SearchError(self.name, "rate_limit", "SearXNG rate limited the request")
        if r.status_code >= 400:
            raise SearchError(self.name, "error", f"HTTP {r.status_code}")
        try:
            data = r.json()
        except ValueError as exc:
            raise SearchError(self.name, "malformed", "non-JSON response") from exc
        out = []
        for item in (data.get("results") or [])[: req.max_results]:
            url = item.get("url")
            if not url or not isinstance(url, str):
                continue
            out.append(Candidate(url=url, title=str(item.get("title") or "")[:300],
                                 snippet=str(item.get("content") or "")[:1200], provider=self.name,
                                 query=req.query, published=item.get("publishedDate") or None,
                                 meta={"engines": item.get("engines", [])}))
        return out
