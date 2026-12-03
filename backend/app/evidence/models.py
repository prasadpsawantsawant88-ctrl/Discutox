"""Evidence data structures."""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any

ACCESS_LEVELS = ["full", "partial", "snippet", "metadata", "restricted", "unavailable"]
ACCESS_LABELS = {
    "full": "Full content retrieved",
    "partial": "Partial content retrieved",
    "snippet": "Search snippet only",
    "metadata": "Metadata only",
    "restricted": "Access restricted",
    "unavailable": "Provider unavailable",
}


@dataclass
class Candidate:
    """A search hit before retrieval."""
    url: str
    title: str
    snippet: str
    provider: str
    query: str = ""
    platform: str = "web"
    published: str | None = None
    content: str = ""                 # connectors may supply text directly (API results)
    access: str | None = None         # connectors set this; search hits get classified later
    meta: dict[str, Any] = field(default_factory=dict)
    canonical_url: str = ""


@dataclass
class Evidence:
    eid: str
    run_id: str
    url: str
    canonical_url: str
    platform: str
    platform_name: str
    title: str
    snippet: str
    content: str                      # selected passages (what the model sees)
    access: str
    provider: str
    query: str = ""
    published: str | None = None
    retrieved_at: float = field(default_factory=time.time)
    score: float = 0.0
    meta: dict[str, Any] = field(default_factory=dict)

    def to_row(self) -> dict[str, Any]:
        return asdict(self)

    def text_for_matching(self) -> str:
        return f"{self.title}\n{self.snippet}\n{self.content}"

    def public(self, excerpt_chars: int = 320) -> dict[str, Any]:
        excerpt = (self.content or self.snippet or "")[:excerpt_chars]
        return {
            "id": self.eid, "url": self.url, "title": self.title, "platform": self.platform,
            "platform_name": self.platform_name, "published": self.published, "access": self.access,
            "access_label": ACCESS_LABELS.get(self.access, self.access), "provider": self.provider,
            "excerpt": excerpt, "retrieved_at": self.retrieved_at, "score": round(self.score, 3),
            "community": self.meta.get("community"), "engagement": self.meta.get("engagement"),
            "flags": self.meta.get("flags", []),
        }

    @classmethod
    def from_row(cls, row: dict[str, Any], platform_name: str = "") -> "Evidence":
        meta = row.get("meta") or {}
        return cls(eid=row["eid"], run_id=row["run_id"], url=row["url"], canonical_url=row["canonical_url"],
                   platform=row["platform"], platform_name=platform_name or meta.get("platform_name", row["platform"]),
                   title=row["title"], snippet=row["snippet"], content=row["content"], access=row["access"],
                   provider=row["provider"], query=row.get("query") or "", published=row.get("published"),
                   retrieved_at=row["retrieved_at"], score=row.get("score") or 0.0, meta=meta)
