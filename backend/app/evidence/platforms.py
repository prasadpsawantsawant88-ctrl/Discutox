"""Domain -> platform mapping and access policy."""
from __future__ import annotations

from functools import lru_cache
from typing import Any
from urllib.parse import urlsplit

from ..core.config import platforms_config


@lru_cache(maxsize=1)
def _domain_index() -> dict[str, str]:
    idx: dict[str, str] = {}
    for key, p in platforms_config()["platforms"].items():
        for d in p.get("domains", []):
            idx[d] = key
    return idx


def platform_info(key: str) -> dict[str, Any]:
    return platforms_config()["platforms"].get(key, {"name": key.title() if key != "web" else "Web", "access": "extract", "kind": "web"})


def platform_for_url(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    idx = _domain_index()
    parts = host.split(".")
    for i in range(len(parts) - 1):
        cand = ".".join(parts[i:])
        if cand in idx:
            key = idx[cand]
            if key == "github" and "/discussions/" not in url:
                return "github_web"
            return key
    return "web"


def platform_name(key: str) -> str:
    if key == "web":
        return "Web"
    if key == "github_web":
        return "GitHub"
    return platform_info(key).get("name", key)


def access_policy(key: str) -> str:
    if key in ("web", "github_web"):
        return "extract"
    return platform_info(key).get("access", "extract")


def site_domain(key: str) -> str | None:
    p = platforms_config()["platforms"].get(key)
    return p["domains"][0] if p and p.get("domains") else None


def selectable_platforms() -> list[str]:
    return list(platforms_config().get("selectable", []))


def discovery_terms(key: str) -> str | None:
    return platforms_config().get("discovery", {}).get(key)


def platform_catalogue_text() -> str:
    lines = []
    for key in selectable_platforms():
        if key in ("forums", "blogs"):
            lines.append(f"- {key}: open-web discovery of niche {key}")
            continue
        p = platform_info(key)
        lines.append(f"- {key}: {p.get('name', key)} ({p.get('kind', '')}, {p.get('access', '')})")
    return "\n".join(lines)
