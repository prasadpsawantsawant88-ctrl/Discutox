"""DDGS metasearch fallback (no server needed).

DDGS queries public search-engine result pages. It is the zero-setup default
when SearXNG is not running; usage is light (a handful of queries per research)
and rate-limit responses are honoured, never retried aggressively.
"""
from __future__ import annotations

import asyncio
import time

from ..evidence.models import Candidate
from .base import SearchError, SearchRequest, build_query

TIME_MAP = {"day": "d", "week": "w", "month": "m", "year": "y"}


class DdgsProvider:
    name = "ddgs"

    def __init__(self, timeout: float = 15.0, min_interval: float = 1.2):
        self.timeout = timeout
        self.min_interval = min_interval
        self._lock = asyncio.Lock()
        self._last = 0.0
        self._blocked_until = 0.0

    async def healthy(self) -> bool:
        try:
            import ddgs  # noqa: F401
            return time.time() >= self._blocked_until
        except ImportError:
            return False

    async def search(self, req: SearchRequest) -> list[Candidate]:
        try:
            from ddgs import DDGS
            from ddgs.exceptions import RatelimitException, TimeoutException
        except ImportError as exc:
            raise SearchError(self.name, "unavailable", "ddgs package not installed") from exc
        if time.time() < self._blocked_until:
            raise SearchError(self.name, "rate_limit", "cooling down after a rate limit")
        async with self._lock:   # gentle pacing: one query at a time, spaced out
            wait = self.min_interval - (time.time() - self._last)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last = time.time()
        region = req.region or "wt-wt"

        def run():
            return DDGS(timeout=int(self.timeout)).text(build_query(req), region=region, safesearch="moderate",
                                                        timelimit=TIME_MAP.get(req.time_range or ""),
                                                        max_results=req.max_results)
        try:
            rows = await asyncio.wait_for(asyncio.to_thread(run), timeout=self.timeout + 5)
        except RatelimitException as exc:
            self._blocked_until = time.time() + 90
            raise SearchError(self.name, "rate_limit", "search engine rate limit") from exc
        except (TimeoutException, asyncio.TimeoutError) as exc:
            raise SearchError(self.name, "timeout", "search timed out") from exc
        except Exception as exc:
            msg = str(exc)
            if "No results" in msg:
                return []
            raise SearchError(self.name, "error", msg[:160]) from exc
        out = []
        for r in rows or []:
            url = r.get("href") or r.get("url")
            if not url:
                continue
            out.append(Candidate(url=url, title=str(r.get("title") or "")[:300], snippet=str(r.get("body") or "")[:1200],
                                 provider=self.name, query=req.query, published=r.get("date")))
        return out
