"""Public API connectors. Each returns Candidates that already carry text (no page fetch needed).

All endpoints are official public APIs with fixed hosts. Current access notes
(verify before relying on them; documented in docs/PLATFORMS.md):
  Hacker News   hn.algolia.com/api/v1          no key, generous limits
  Stack Exchange api.stackexchange.com/2.3     300 req/day per IP without key; STACKEXCHANGE_KEY raises it
  Lemmy         <instance>/api/v3/search       public, instance-specific limits
  Bluesky       public.api.bsky.app            public AppView; search may require auth at times
  GitHub        api.github.com/graphql         requires GITHUB_TOKEN (read-only, public data)
"""
from __future__ import annotations

import html
import re
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from ..core.config import USER_AGENT, env
from ..evidence.models import Candidate
from ..providers.base import SearchError

TAG_RE = re.compile(r"<[^>]+>")
TIME_SECONDS = {"day": 86400, "week": 7 * 86400, "month": 31 * 86400, "year": 366 * 86400}


def html_to_text(s: str | None) -> str:
    if not s:
        return ""
    s = re.sub(r"<(br|/p|/li|/pre)\s*/?>", "\n", s, flags=re.I)
    return html.unescape(TAG_RE.sub("", s)).strip()


def _access(text: str) -> str:
    return "full" if len(text) >= 400 else ("partial" if text else "metadata")


async def _get_json(url: str, params: dict | None = None, *, headers: dict | None = None, timeout: float = 12.0,
                    method: str = "GET", json_body: Any = None, provider: str = "") -> Any:
    h = {"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})}
    try:
        async with httpx.AsyncClient(timeout=timeout, headers=h, follow_redirects=False) as c:
            r = await (c.post(url, json=json_body) if method == "POST" else c.get(url, params=params))
    except httpx.HTTPError as exc:
        raise SearchError(provider, "unavailable", type(exc).__name__) from exc
    if r.status_code in (401, 403):
        raise SearchError(provider, "restricted", f"HTTP {r.status_code} (authentication required)")
    if r.status_code == 429:
        raise SearchError(provider, "rate_limit", "HTTP 429")
    if r.status_code >= 400:
        raise SearchError(provider, "error", f"HTTP {r.status_code}")
    try:
        return r.json()
    except ValueError as exc:
        raise SearchError(provider, "malformed", "non-JSON response") from exc


class HackerNewsConnector:
    name = "hackernews"
    platform = "hackernews"

    async def search(self, query: str, max_results: int = 8, time_range: str | None = None) -> list[Candidate]:
        params: dict[str, Any] = {"query": query, "tags": "(story,comment)", "hitsPerPage": max_results}
        if time_range in TIME_SECONDS:
            params["numericFilters"] = f"created_at_i>{int(time.time() - TIME_SECONDS[time_range])}"
        data = await _get_json("https://hn.algolia.com/api/v1/search", params, provider=self.name)
        out = []
        for h in data.get("hits", []) if isinstance(data, dict) else []:
            oid = h.get("objectID")
            if not oid:
                continue
            text = html_to_text(h.get("comment_text") or h.get("story_text"))
            title = h.get("title") or (f"Comment on: {h.get('story_title')}" if h.get("story_title") else "Hacker News comment")
            out.append(Candidate(
                url=f"https://news.ycombinator.com/item?id={oid}", title=title[:300], snippet=text[:400],
                provider=self.name, query=query, platform=self.platform, published=h.get("created_at"),
                content=text, access=_access(text),
                meta={"community": "Hacker News", "engagement": {k: v for k, v in
                      {"points": h.get("points"), "comments": h.get("num_comments")}.items() if v is not None},
                      "linked_url": h.get("url")}))
        return out


class StackExchangeConnector:
    name = "stackexchange"
    platform = "stackexchange"

    def __init__(self, sites: list[str] | None = None):
        self.sites = sites or ["stackoverflow"]

    async def search(self, query: str, max_results: int = 6, time_range: str | None = None) -> list[Candidate]:
        out: list[Candidate] = []
        for site in self.sites:
            params: dict[str, Any] = {"order": "desc", "sort": "relevance", "q": query, "site": site,
                                      "filter": "withbody", "pagesize": max_results}
            if env("STACKEXCHANGE_KEY"):
                params["key"] = env("STACKEXCHANGE_KEY")
            if time_range in TIME_SECONDS:
                params["fromdate"] = int(time.time() - TIME_SECONDS[time_range])
            data = await _get_json("https://api.stackexchange.com/2.3/search/advanced", params, provider=self.name)
            if isinstance(data, dict) and data.get("error_id"):
                raise SearchError(self.name, "rate_limit" if data.get("error_id") == 502 else "error",
                                  str(data.get("error_message", ""))[:120])
            for it in (data.get("items") or []) if isinstance(data, dict) else []:
                text = html_to_text(it.get("body"))
                created = it.get("creation_date")
                out.append(Candidate(
                    url=it.get("link", ""), title=html.unescape(it.get("title", ""))[:300], snippet=text[:400],
                    provider=self.name, query=query, platform=self.platform,
                    published=datetime.fromtimestamp(created, timezone.utc).isoformat() if created else None,
                    content=text, access=_access(text),
                    meta={"community": site, "engagement": {"score": it.get("score"), "answers": it.get("answer_count")}}))
        return [c for c in out if c.url]


class LemmyConnector:
    name = "lemmy"
    platform = "lemmy"

    def __init__(self, instance: str | None = None):
        self.instance = (instance or env("LEMMY_INSTANCE", "https://lemmy.world")).rstrip("/")

    async def search(self, query: str, max_results: int = 6, time_range: str | None = None) -> list[Candidate]:
        sort = {"day": "TopDay", "week": "TopWeek", "month": "TopMonth", "year": "TopYear"}.get(time_range or "", "TopAll")
        data = await _get_json(f"{self.instance}/api/v3/search",
                               {"q": query, "type_": "Posts", "sort": sort, "limit": max_results}, provider=self.name)
        out = []
        for p in (data.get("posts") or []) if isinstance(data, dict) else []:
            post, counts, comm = p.get("post", {}), p.get("counts", {}), p.get("community", {})
            url = post.get("ap_id")
            if not url:
                continue
            text = (post.get("body") or "").strip()
            out.append(Candidate(
                url=url, title=(post.get("name") or "")[:300], snippet=text[:400], provider=self.name, query=query,
                platform=self.platform, published=post.get("published"), content=text, access=_access(text),
                meta={"community": comm.get("name"), "engagement": {"score": counts.get("score"), "comments": counts.get("comments")}}))
        return out


class BlueskyConnector:
    name = "bluesky"
    platform = "bluesky"

    async def search(self, query: str, max_results: int = 8, time_range: str | None = None) -> list[Candidate]:
        params: dict[str, Any] = {"q": query, "limit": max_results, "sort": "top"}
        if time_range in TIME_SECONDS:
            params["since"] = datetime.fromtimestamp(time.time() - TIME_SECONDS[time_range], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        data = await _get_json("https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts", params, provider=self.name)
        out = []
        for p in (data.get("posts") or []) if isinstance(data, dict) else []:
            uri, handle = p.get("uri", ""), (p.get("author") or {}).get("handle")
            m = re.match(r"at://[^/]+/app\.bsky\.feed\.post/([A-Za-z0-9]+)$", uri)
            if not (m and handle):
                continue
            text = ((p.get("record") or {}).get("text") or "").strip()
            out.append(Candidate(
                url=f"https://bsky.app/profile/{handle}/post/{m.group(1)}", title=text[:90] or "Bluesky post",
                snippet=text[:400], provider=self.name, query=query, platform=self.platform,
                published=(p.get("record") or {}).get("createdAt"), content=text, access="full" if text else "metadata",
                meta={"engagement": {"likes": p.get("likeCount"), "replies": p.get("replyCount")}}))
        return out


class GitHubDiscussionsConnector:
    name = "github"
    platform = "github"
    QUERY = """query($q:String!,$n:Int!){search(type:DISCUSSION,query:$q,first:$n){nodes{... on Discussion{
      title url bodyText createdAt upvoteCount comments{totalCount} repository{nameWithOwner}}}}}"""

    async def search(self, query: str, max_results: int = 6, time_range: str | None = None) -> list[Candidate]:
        token = env("GITHUB_TOKEN")
        if not token:
            raise SearchError(self.name, "restricted", "set GITHUB_TOKEN in .env to enable GitHub Discussions")
        data = await _get_json("https://api.github.com/graphql", method="POST", provider=self.name,
                               headers={"Authorization": f"Bearer {token}"},
                               json_body={"query": self.QUERY, "variables": {"q": query, "n": max_results}})
        nodes = (((data or {}).get("data") or {}).get("search") or {}).get("nodes") or []
        out = []
        for n in nodes:
            if not n or not n.get("url"):
                continue
            text = (n.get("bodyText") or "").strip()
            out.append(Candidate(
                url=n["url"], title=(n.get("title") or "")[:300], snippet=text[:400], provider=self.name, query=query,
                platform=self.platform, published=n.get("createdAt"), content=text, access=_access(text),
                meta={"community": (n.get("repository") or {}).get("nameWithOwner"),
                      "engagement": {"upvotes": n.get("upvoteCount"), "comments": (n.get("comments") or {}).get("totalCount")}}))
        return out


CONNECTORS = {
    "hackernews": HackerNewsConnector,
    "stackexchange": StackExchangeConnector,
    "lemmy": LemmyConnector,
    "bluesky": BlueskyConnector,
    "github": GitHubDiscussionsConnector,
}
