"""Permitted page retrieval: SSRF-checked, robots.txt-aware, size/time bounded, Trafilatura extraction."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from ..core.config import USER_AGENT
from ..security.ssrf import UnsafeURL, assert_public_url

log = logging.getLogger(__name__)

MAX_BYTES = 2_500_000
MAX_REDIRECTS = 4


@dataclass
class FetchResult:
    status: str                  # ok | restricted | blocked | error | unsupported
    text: str = ""
    title: str = ""
    published: str | None = None
    final_url: str = ""
    detail: str = ""


class Fetcher:
    def __init__(self, timeout: float = 12.0, respect_robots: bool = True, client: httpx.AsyncClient | None = None):
        self.timeout = timeout
        self.respect_robots = respect_robots
        self._client = client
        self._robots: dict[str, RobotFileParser | None] = {}
        self._robots_lock = asyncio.Lock()

    async def __aenter__(self) -> "Fetcher":
        if self._client is None:
            self._client = httpx.AsyncClient(follow_redirects=False, timeout=self.timeout,
                                             headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"})
            self._owns = True
        return self

    async def __aexit__(self, *exc) -> None:
        if getattr(self, "_owns", False) and self._client:
            await self._client.aclose()

    async def _get(self, url: str, max_bytes: int = MAX_BYTES) -> tuple[httpx.Response, bytes, str]:
        """GET with manual redirect handling so every hop is SSRF-validated."""
        assert self._client is not None
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            await assert_public_url(current)
            async with self._client.stream("GET", current) as resp:
                if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("location"):
                    current = urljoin(current, resp.headers["location"])
                    continue
                chunks, size = [], 0
                async for chunk in resp.aiter_bytes():
                    size += len(chunk)
                    if size > max_bytes:
                        break
                    chunks.append(chunk)
                return resp, b"".join(chunks), current
        raise UnsafeURL("too many redirects")

    async def allowed_by_robots(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        async with self._robots_lock:
            if origin not in self._robots:
                rp: RobotFileParser | None = RobotFileParser()
                try:
                    resp, body, _ = await self._get(origin + "/robots.txt", 300_000)
                    if resp.status_code in (401, 403):
                        rp.disallow_all = True          # type: ignore[union-attr]
                    elif resp.status_code >= 400:
                        rp.allow_all = True             # type: ignore[union-attr]
                    else:
                        rp.parse(body.decode("utf-8", "ignore").splitlines())  # type: ignore[union-attr]
                except Exception:
                    rp = None                           # robots unreachable: treat as allowed (standard practice)
                self._robots[origin] = rp
        rp = self._robots[origin]
        return True if rp is None else rp.can_fetch(USER_AGENT, url)

    async def fetch(self, url: str) -> FetchResult:
        try:
            if not await self.allowed_by_robots(url):
                return FetchResult("restricted", detail="disallowed by robots.txt", final_url=url)
            resp, body, final = await self._get(url)
        except UnsafeURL as exc:
            return FetchResult("blocked", detail=str(exc), final_url=url)
        except (httpx.HTTPError, OSError, asyncio.TimeoutError) as exc:
            return FetchResult("error", detail=type(exc).__name__, final_url=url)
        if resp.status_code in (401, 402, 403, 407, 429, 451):
            return FetchResult("restricted", detail=f"HTTP {resp.status_code}", final_url=final)
        if resp.status_code >= 400:
            return FetchResult("error", detail=f"HTTP {resp.status_code}", final_url=final)
        ctype = resp.headers.get("content-type", "")
        if "html" not in ctype and "xml" not in ctype and "text/plain" not in ctype:
            return FetchResult("unsupported", detail=ctype[:60], final_url=final)
        html = body.decode(resp.encoding or "utf-8", "ignore")
        return await asyncio.to_thread(extract_html, html, final)


def extract_html(html: str, url: str) -> FetchResult:
    import trafilatura

    text = trafilatura.extract(html, url=url, include_comments=True, include_tables=True,
                               favor_recall=True, deduplicate=True) or ""
    title, published = "", None
    try:
        meta = trafilatura.extract_metadata(html, default_url=url)
        if meta:
            title = meta.title or ""
            published = meta.date or None
    except Exception:
        pass
    if not text.strip():
        return FetchResult("error", detail="no extractable text", final_url=url, title=title, published=published)
    return FetchResult("ok", text=text, title=title, published=published, final_url=url)
