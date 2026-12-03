"""Token estimation and budget fitting.

We estimate locally (about 4 characters per token for English, fewer for other
scripts) instead of spending an API call on count_tokens. Actual counts reported
by Gemini (usage_metadata) are recorded after each call and labelled as measured.
"""
from __future__ import annotations

import re

_NON_ASCII = re.compile(r"[^\x00-\x7f]")


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    non_ascii = len(_NON_ASCII.findall(text))
    ascii_chars = len(text) - non_ascii
    return int(ascii_chars / 4 + non_ascii / 1.6) + 1


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    if estimate_tokens(text) <= max_tokens:
        return text
    ratio = max_tokens / max(estimate_tokens(text), 1)
    cut = int(len(text) * ratio * 0.97)
    clipped = text[:cut]
    # end on a sentence or word boundary
    for sep in (". ", "\n", " "):
        idx = clipped.rfind(sep)
        if idx > cut * 0.7:
            return clipped[: idx + 1].rstrip() + " …"
    return clipped + " …"
