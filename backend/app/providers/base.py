"""Common search-provider interface."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from ..evidence.models import Candidate


class SearchError(Exception):
    def __init__(self, provider: str, kind: str, message: str):
        super().__init__(f"{provider}: {kind}: {message}")
        self.provider, self.kind, self.message = provider, kind, message


@dataclass
class SearchRequest:
    query: str
    max_results: int = 10
    time_range: str | None = None       # day | week | month | year | None
    region: str | None = None           # e.g. "in-en"
    language: str = "en"
    site: str | None = None             # domain restriction (provider builds the operator)
    extra: dict = field(default_factory=dict)


class SearchProvider(Protocol):
    name: str

    async def search(self, req: SearchRequest) -> list[Candidate]: ...
    async def healthy(self) -> bool: ...


def build_query(req: SearchRequest) -> str:
    q = req.query.strip()
    if req.site and f"site:{req.site}" not in q:
        q = f"{q} site:{req.site}"
    return q
