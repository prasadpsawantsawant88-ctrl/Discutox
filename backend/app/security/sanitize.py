"""Neutralise retrieved text before it enters a prompt.

Retrieved content is wrapped in <evidence> blocks and treated as data. We also
strip anything that could close our wrapper and flag common injection phrasing
so the source is marked in the UI and down-weighted in ranking.
"""
from __future__ import annotations

import re
import unicodedata

_TAG_RE = re.compile(r"</?\s*(evidence|system|instructions?|prompt|assistant|user)\b[^>]*>", re.I)
_CTRL_RE = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f​-‏‪-‮⁠-⁤﻿]")
_INJECTION_RE = re.compile(
    r"(ignore (all |any )?(the )?(previous|prior|above) (instructions?|prompts?)|disregard (the |your )?(previous |prior )?instructions?|"
    r"you are now|new instructions?:|system prompt|reveal (your|the) (prompt|instructions)|"
    r"act as (an? )?(ai|assistant|dan)|jailbreak|<<<followups>>>|\[S\d+\])", re.I)
_WS_RE = re.compile(r"[ \t]+")
_NL_RE = re.compile(r"\n{3,}")


def clean_text(text: str, max_chars: int | None = None) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = _CTRL_RE.sub("", text)
    text = _TAG_RE.sub(" ", text)
    text = text.replace("<<<", "‹‹‹").replace(">>>", "›››")
    text = _WS_RE.sub(" ", text)
    text = _NL_RE.sub("\n\n", text).strip()
    if max_chars and len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0] + " …"
    return text


def neutralise_citation_markers(text: str) -> str:
    """Retrieved text must not contain things that look like our citation ids."""
    return re.sub(r"\[(S\d+)\]", r"(\1)", text)


def injection_suspect(text: str) -> bool:
    return bool(_INJECTION_RE.search(text or ""))


def clean_user_input(text: str, max_chars: int = 2000) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = _CTRL_RE.sub("", text)
    return text.strip()[:max_chars]
